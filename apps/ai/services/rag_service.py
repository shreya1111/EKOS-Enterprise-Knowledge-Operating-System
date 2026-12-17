"""RAG chat service: orchestrates retrieval, prompting, LLM invocation, and citations.

Mirrors the conventions of `services/document_service.py`: a plain class with
methods taking a `Session`, raising `ValueError` for not-found conditions.
"""
from typing import Optional, List, AsyncIterator
import json
import time

from sqlalchemy.orm import Session

from models import ChatSession, MessageRole
from rag.models import (
    MetadataFilters, SearchMode, ChatMessageResponse, ChatResponse,
    StreamEvent, StreamEventType, Citation,
)
from rag.retriever import retriever
from rag.prompt import prompt_builder
from rag.llm import get_llm_provider
from rag.llm.base_provider import ProviderConfigurationError
from rag.llm.base_provider import LLMMessage
from rag.citations import citation_engine
from rag.memory import session_manager
from utils import logger, settings


class RAGService:
    """Coordinates the full RAG pipeline for chat (streaming and non-streaming)."""

    async def _retrieve_context(
        self,
        db: Session,
        organization_id: str,
        message: str,
        filters: Optional[MetadataFilters],
        top_k: int,
        has_history: bool,
    ):
        result = await retriever.retrieve(
            db=db,
            organization_id=organization_id,
            raw_query=message,
            mode=SearchMode.HYBRID,
            final_k=top_k,
            filters=filters,
            rerank=True,
            has_conversation_history=has_history,
        )
        return result

    def _history_as_responses(self, db: Session, session: ChatSession) -> List[ChatMessageResponse]:
        history = session_manager.get_history(db, session)
        return [session_manager.to_message_response(m) for m in history]

    async def chat(
        self,
        db: Session,
        organization_id: str,
        user_id: str,
        message: str,
        session_id: Optional[str] = None,
        filters: Optional[MetadataFilters] = None,
        top_k: int = 10,
        provider_name: Optional[str] = None,
        model: Optional[str] = None,
    ) -> ChatResponse:
        """Full non-streaming chat turn: retrieve -> prompt -> generate -> cite -> persist."""
        provider = get_llm_provider(name=provider_name, model=model)
        provider.require_configured()
        start = time.perf_counter()

        session = session_manager.get_or_create_session(db, organization_id, user_id, session_id)
        history = self._history_as_responses(db, session)

        retrieval = await self._retrieve_context(
            db, organization_id, message, filters, top_k, has_history=bool(history)
        )

        messages = prompt_builder.build_messages(
            question=retrieval.cleaned_query,
            context_results=retrieval.results,
            conversation_history=history,
        )


        try:
            llm_response = await provider.generate(messages)
            answer_text = llm_response.content
        except Exception as e:
            logger.error("RAG chat generation failed", error=str(e), organization_id=organization_id)
            answer_text = (
                "I'm sorry, I couldn't generate a response right now due to a temporary issue "
                "with the language model provider. Please try again in a moment."
            )
            llm_response = None

        all_citations = citation_engine.build_citations(retrieval.results)
        used_citations = citation_engine.filter_used_citations(answer_text, all_citations)

        # Persist user message + assistant message
        session_manager.add_message(db, session, MessageRole.USER, message)

        assistant_message = session_manager.add_message(
            db,
            session,
            MessageRole.ASSISTANT,
            answer_text,
            citations=used_citations,
            retrieved_chunk_ids=[r.chunk_id for r in retrieval.results],
            model_used=llm_response.model if llm_response else model,
            provider_used=llm_response.provider if llm_response else provider_name,
            token_count=llm_response.total_tokens if llm_response else None,
            latency_ms=int((time.perf_counter() - start) * 1000),
        )

        suggested_questions = await self._generate_suggested_questions(
            provider, retrieval.cleaned_query, answer_text
        )

        return ChatResponse(
            session_id=session.id,
            message=session_manager.to_message_response(assistant_message),
            suggested_questions=suggested_questions,
        )

    async def chat_stream(
        self,
        db: Session,
        organization_id: str,
        user_id: str,
        message: str,
        session_id: Optional[str] = None,
        filters: Optional[MetadataFilters] = None,
        top_k: int = 10,
        provider_name: Optional[str] = None,
        model: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """
        Streaming chat turn. Yields Server-Sent-Events formatted strings
        (`data: {...}\\n\\n`) so this can be plugged directly into a
        FastAPI `StreamingResponse(media_type="text/event-stream")`.
        """
        provider = get_llm_provider(name=provider_name, model=model)
        try:
            provider.require_configured()
        except ProviderConfigurationError as exc:
            yield self._sse(StreamEvent(type=StreamEventType.ERROR, data={"message": str(exc)}))
            return
        start = time.perf_counter()

        session = session_manager.get_or_create_session(db, organization_id, user_id, session_id)
        history = self._history_as_responses(db, session)

        yield self._sse(StreamEvent(type=StreamEventType.START, data={"session_id": session.id}))

        try:
            retrieval = await self._retrieve_context(
                db, organization_id, message, filters, top_k, has_history=bool(history)
            )
        except Exception as e:
            logger.error("Retrieval failed during chat stream", error=str(e))
            yield self._sse(StreamEvent(type=StreamEventType.ERROR, data={"message": "Search failed"}))
            yield self._sse(StreamEvent(type=StreamEventType.DONE, data={}))
            return

        messages = prompt_builder.build_messages(
            question=retrieval.cleaned_query,
            context_results=retrieval.results,
            conversation_history=history,
        )


        session_manager.add_message(db, session, MessageRole.USER, message)

        accumulated = ""
        finish_reason = None
        stream_error = False

        try:
            async for chunk in provider.stream(messages):
                if chunk.delta:
                    accumulated = chunk.accumulated_content
                    yield self._sse(StreamEvent(type=StreamEventType.TOKEN, data={"delta": chunk.delta}))

                if chunk.is_final:
                    finish_reason = chunk.finish_reason
        except Exception as e:
            logger.error("LLM streaming failed", error=str(e), organization_id=organization_id)
            stream_error = True
            if not accumulated:
                accumulated = (
                    "I'm sorry, I couldn't generate a response right now due to a temporary issue "
                    "with the language model provider. Please try again in a moment."
                )
            yield self._sse(StreamEvent(type=StreamEventType.ERROR, data={"message": "LLM generation failed"}))

        all_citations = citation_engine.build_citations(retrieval.results)
        used_citations = citation_engine.filter_used_citations(accumulated, all_citations)

        yield self._sse(
            StreamEvent(
                type=StreamEventType.CITATIONS,
                data={"citations": [c.dict() for c in used_citations]},
            )
        )

        latency_ms = int((time.perf_counter() - start) * 1000)

        assistant_message = session_manager.add_message(
            db,
            session,
            MessageRole.ASSISTANT,
            accumulated,
            citations=used_citations,
            retrieved_chunk_ids=[r.chunk_id for r in retrieval.results],
            model_used=provider.model,
            provider_used=provider.provider_name,
            latency_ms=latency_ms,
        )

        if not stream_error:
            suggested_questions = await self._generate_suggested_questions(
                provider, retrieval.cleaned_query, accumulated
            )
            if suggested_questions:
                yield self._sse(
                    StreamEvent(
                        type=StreamEventType.SUGGESTED_QUESTIONS,
                        data={"questions": suggested_questions},
                    )
                )

        yield self._sse(
            StreamEvent(
                type=StreamEventType.DONE,
                data={"message_id": assistant_message.id, "session_id": session.id},
            )
        )

    async def regenerate(
        self,
        db: Session,
        organization_id: str,
        user_id: str,
        session_id: str,
        message_id: str,
        provider_name: Optional[str] = None,
        model: Optional[str] = None,
    ) -> ChatResponse:
        """Regenerate a previous assistant response using the same retrieved context."""
        provider = get_llm_provider(name=provider_name, model=model)
        provider.require_configured()
        session = session_manager.get_session(db, session_id, organization_id, user_id)
        if not session:
            raise ValueError("Session not found")

        original = session_manager.get_message(db, message_id, session_id)
        if not original or original.role != MessageRole.ASSISTANT:
            raise ValueError("Assistant message not found")

        # Find the preceding user message that triggered this response
        history = session_manager.get_full_history(db, session)
        preceding_user_msg = None
        for i, msg in enumerate(history):
            if msg.id == message_id and i > 0:
                preceding_user_msg = history[i - 1]
                break

        if not preceding_user_msg:
            raise ValueError("Could not find original question for this response")

        retrieval = await self._retrieve_context(
            db, organization_id, preceding_user_msg.content, None, settings.search_final_k, has_history=True
        )

        prior_history = [
            session_manager.to_message_response(m) for m in history if m.created_at < preceding_user_msg.created_at
        ]

        messages = prompt_builder.build_messages(
            question=retrieval.cleaned_query,
            context_results=retrieval.results,
            conversation_history=prior_history,
        )

        llm_response = await provider.generate(messages)

        all_citations = citation_engine.build_citations(retrieval.results)
        used_citations = citation_engine.filter_used_citations(llm_response.content, all_citations)

        regenerated = session_manager.add_message(
            db,
            session,
            MessageRole.ASSISTANT,
            llm_response.content,
            citations=used_citations,
            retrieved_chunk_ids=[r.chunk_id for r in retrieval.results],
            model_used=llm_response.model,
            provider_used=llm_response.provider,
            token_count=llm_response.total_tokens,
            latency_ms=llm_response.latency_ms,
            parent_message_id=message_id,
            is_regenerated=True,
        )

        return ChatResponse(
            session_id=session.id,
            message=session_manager.to_message_response(regenerated),
        )

    async def _generate_suggested_questions(self, provider, question: str, answer: str) -> Optional[List[str]]:
        """Best-effort follow-up question suggestions; never fails the main response."""
        try:
            messages = prompt_builder.build_suggested_questions_prompt(question, answer)
            response = await provider.generate(messages)
            questions = json.loads(response.content)
            if isinstance(questions, list):
                return [str(q) for q in questions][:3]
        except Exception as e:
            logger.warning("Failed to generate suggested questions", error=str(e))
        return None

    @staticmethod
    def _sse(event: StreamEvent) -> str:
        """Format a StreamEvent as a Server-Sent-Events data frame."""
        payload = json.dumps({"type": event.type.value, "data": event.data}, default=str)
        return f"data: {payload}\n\n"


# Global instance
rag_service = RAGService()
