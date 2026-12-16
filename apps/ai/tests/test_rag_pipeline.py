"""Unit tests for the RAG generation-side pipeline: reranker (graceful
degradation path), context compression, prompt building, citation engine,
and the LLM provider abstraction/factory.

Model-loading and network-bound paths (actual CrossEncoder inference, actual
LLM API calls) are not exercised here -- those require heavy ML deps or live
credentials and are out of scope for fast unit tests. Instead we test the
deterministic logic: fallback behavior, token budgeting, citation parsing,
and provider selection/validation.
"""
import sys
sys.path.insert(0, '..')

import asyncio
import pytest

from rag.models import SearchResultItem
from rag.prompt.context_compressor import context_compressor
from rag.prompt.prompt_builder import prompt_builder
from rag.citations.citation_engine import citation_engine
from rag.llm.base_provider import LLMMessage, BaseLLMProvider, LLMResponse, LLMStreamChunk, LLMProviderError
from rag.llm.provider_factory import LLMProviderFactory


def _make_result(idx: int, text: str, score: float = 0.9, page: int = None, title: str = "Doc") -> SearchResultItem:
    return SearchResultItem(
        chunk_id=f"chunk-{idx}",
        document_id=f"doc-{idx}",
        document_title=title,
        chunk_text=text,
        final_score=score,
        page_number=page,
    )


class TestContextCompressor:
    """Tests for token-budget-aware context selection/truncation."""

    def test_compress_keeps_all_chunks_within_budget(self):
        results = [_make_result(i, "short text") for i in range(3)]
        selected, tokens_used = context_compressor.compress(results, max_tokens=1000)
        assert len(selected) == 3
        assert tokens_used > 0

    def test_compress_stops_when_budget_exhausted(self):
        long_text = "word " * 2000  # large chunk, several thousand tokens
        results = [_make_result(0, long_text), _make_result(1, "short text")]
        selected, tokens_used = context_compressor.compress(results, max_tokens=50)
        assert len(selected) >= 1
        assert tokens_used <= 50

    def test_compress_truncates_overflowing_chunk(self):
        long_text = "word " * 2000
        results = [_make_result(0, long_text)]
        selected, tokens_used = context_compressor.compress(results, max_tokens=20)
        assert len(selected) == 1
        assert len(selected[0].chunk_text) < len(long_text)

    def test_compress_empty_results(self):
        selected, tokens_used = context_compressor.compress([], max_tokens=1000)
        assert selected == []
        assert tokens_used == 0


class TestPromptBuilder:
    """Tests for context block rendering and message construction."""

    def test_build_context_block_numbers_sources(self):
        results = [_make_result(1, "Alpha content", title="Handbook"), _make_result(2, "Beta content", title="Policy")]
        block = prompt_builder.build_context_block(results)
        assert "[1]" in block
        assert "[2]" in block
        assert "Alpha content" in block
        assert "Beta content" in block

    def test_build_context_block_includes_page_number(self):
        results = [_make_result(1, "Some text", page=5, title="Handbook")]
        block = prompt_builder.build_context_block(results)
        assert "page 5" in block

    def test_build_messages_includes_system_and_user(self):
        results = [_make_result(1, "Relevant context")]
        messages = prompt_builder.build_messages(question="What is the policy?", context_results=results)
        assert messages[0].role == "system"
        assert messages[-1].role == "user"
        assert "What is the policy?" in messages[-1].content

    def test_build_messages_includes_conversation_history(self):
        from rag.models import ChatMessageResponse, ChatMessageRole
        from datetime import datetime

        history = [
            ChatMessageResponse(
                id="m1", session_id="s1", role=ChatMessageRole.USER,
                content="Previous question", created_at=datetime.utcnow(),
            ),
            ChatMessageResponse(
                id="m2", session_id="s1", role=ChatMessageRole.ASSISTANT,
                content="Previous answer", created_at=datetime.utcnow(),
            ),
        ]
        results = [_make_result(1, "Relevant context")]
        messages = prompt_builder.build_messages(
            question="Follow up question", context_results=results, conversation_history=history
        )
        roles = [m.role for m in messages]
        assert "user" in roles and "assistant" in roles
        # system, user(history), assistant(history), user(current) => at least 4
        assert len(messages) >= 4

    def test_build_messages_respects_prompt_token_budget(self):
        # Build a huge amount of history to force trimming.
        from rag.models import ChatMessageResponse, ChatMessageRole
        from datetime import datetime

        history = [
            ChatMessageResponse(
                id=f"m{i}", session_id="s1",
                role=ChatMessageRole.USER if i % 2 == 0 else ChatMessageRole.ASSISTANT,
                content="word " * 500, created_at=datetime.utcnow(),
            )
            for i in range(20)
        ]
        results = [_make_result(1, "Relevant context")]
        messages = prompt_builder.build_messages(
            question="Follow up question",
            context_results=results,
            conversation_history=history,
            max_prompt_tokens=200,
        )
        # System + current user question must always remain
        assert messages[0].role == "system"
        assert messages[-1].role == "user"
        assert len(messages) < len(history) + 2

    def test_build_suggested_questions_prompt_shape(self):
        messages = prompt_builder.build_suggested_questions_prompt("Q?", "A.")
        assert len(messages) == 2
        assert messages[0].role == "system"
        assert messages[1].role == "user"


class TestCitationEngine:
    """Tests for citation construction and reference extraction/filtering."""

    def test_build_citations_numbers_match_context_order(self):
        results = [_make_result(1, "Alpha"), _make_result(2, "Beta")]
        citations = citation_engine.build_citations(results)
        assert citations[0].citation_index == 1
        assert citations[1].citation_index == 2

    def test_extract_referenced_indices(self):
        text = "The policy allows this [1] and also that [2]. See also [1]."
        indices = citation_engine.extract_referenced_indices(text)
        assert indices == {1, 2}

    def test_filter_used_citations_only_returns_referenced(self):
        results = [_make_result(1, "Alpha"), _make_result(2, "Beta"), _make_result(3, "Gamma")]
        citations = citation_engine.build_citations(results)
        answer = "This is supported by [1] only."
        used = citation_engine.filter_used_citations(answer, citations)
        assert len(used) == 1
        assert used[0].citation_index == 1

    def test_filter_used_citations_falls_back_to_all_when_no_markers(self):
        results = [_make_result(1, "Alpha"), _make_result(2, "Beta")]
        citations = citation_engine.build_citations(results)
        answer = "This answer has no citation markers at all."
        used = citation_engine.filter_used_citations(answer, citations)
        assert len(used) == 2

    def test_excerpt_is_truncated_for_long_chunks(self):
        long_text = "x" * 1000
        results = [_make_result(1, long_text)]
        citations = citation_engine.build_citations(results)
        assert len(citations[0].excerpt) <= 330  # cap + ellipsis margin

    def test_highlight_excerpt_wraps_matched_terms(self):
        highlighted = citation_engine.highlight_excerpt("The PTO policy is generous", ["PTO"])
        assert "**PTO**" in highlighted


class _FakeProvider(BaseLLMProvider):
    """Minimal concrete provider for testing the abstract interface contract."""

    provider_name = "fake"

    async def generate(self, messages):
        return LLMResponse(content="fake response", model=self.model, provider=self.provider_name)

    async def stream(self, messages):
        for token in ["fake ", "stream"]:
            yield LLMStreamChunk(delta=token, accumulated_content=token)
        yield LLMStreamChunk(delta="", is_final=True, finish_reason="stop", accumulated_content="fake stream")


class TestLLMProviderAbstraction:
    """Tests for the BaseLLMProvider contract and provider factory selection."""

    def test_concrete_provider_can_be_instantiated(self):
        provider = _FakeProvider(model="fake-model")
        assert provider.model == "fake-model"
        assert provider.provider_name == "fake"

    def test_generate_returns_llm_response(self):
        provider = _FakeProvider(model="fake-model")
        response = asyncio.get_event_loop().run_until_complete(provider.generate([LLMMessage(role="user", content="hi")]))
        assert isinstance(response, LLMResponse)
        assert response.content == "fake response"

    def test_stream_yields_chunks_and_final(self):
        provider = _FakeProvider(model="fake-model")

        async def _collect():
            chunks = []
            async for chunk in provider.stream([LLMMessage(role="user", content="hi")]):
                chunks.append(chunk)
            return chunks

        chunks = asyncio.get_event_loop().run_until_complete(_collect())
        assert chunks[-1].is_final is True
        assert chunks[-1].accumulated_content == "fake stream"

    def test_health_check_default_true(self):
        provider = _FakeProvider(model="fake-model")
        result = asyncio.get_event_loop().run_until_complete(provider.health_check())
        assert result is True

    def test_llm_provider_error_message_includes_provider_name(self):
        err = LLMProviderError("sambanova", "boom")
        assert "sambanova" in str(err)
        assert "boom" in str(err)

    def test_factory_builds_sambanova_provider(self):
        factory = LLMProviderFactory()
        provider = factory.get(provider_name="sambanova")
        assert provider.provider_name == "sambanova"

    def test_factory_sambanova_uses_openai_compatible_transport(self):
        # SambaNova exposes an OpenAI-compatible /chat/completions API, so it
        # is implemented via the generic OpenAICompatibleProvider rather than
        # a bespoke SDK integration.
        from rag.llm.openai_compatible_provider import OpenAICompatibleProvider

        factory = LLMProviderFactory()
        provider = factory.get(provider_name="sambanova")
        assert isinstance(provider, OpenAICompatibleProvider)

    def test_factory_rejects_openai_provider_not_supported(self):
        # Only SambaNova is an active/supported provider in this deployment;
        # other adapters were intentionally removed while the provider
        # abstraction itself (BaseLLMProvider) remains reusable.
        factory = LLMProviderFactory()
        with pytest.raises(ValueError):
            factory.get(provider_name="openai")

    def test_factory_rejects_ollama_provider_not_supported(self):
        factory = LLMProviderFactory()
        with pytest.raises(ValueError):
            factory.get(provider_name="ollama")

    def test_factory_rejects_openrouter_provider_not_supported(self):
        factory = LLMProviderFactory()
        with pytest.raises(ValueError):
            factory.get(provider_name="openrouter")

    def test_factory_caches_instances(self):
        factory = LLMProviderFactory()
        first = factory.get(provider_name="sambanova")
        second = factory.get(provider_name="sambanova")
        assert first is second

    def test_factory_rejects_unknown_provider(self):
        factory = LLMProviderFactory()
        with pytest.raises(ValueError):
            factory.get(provider_name="not-a-real-provider")

    def test_factory_clear_cache(self):
        factory = LLMProviderFactory()
        first = factory.get(provider_name="sambanova")
        factory.clear_cache()
        second = factory.get(provider_name="sambanova")
        assert first is not second


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
