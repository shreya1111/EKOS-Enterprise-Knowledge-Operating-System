"""LLM-driven entity extraction.

Provider-independent: uses `rag.llm.get_llm_provider()` (the same factory
Phase 3 uses for chat), so extraction automatically follows whichever LLM
provider is configured (`AGENT_LLM_PROVIDER`, defaulting to `settings.
agent_llm_provider`) without any code change here.
"""
from typing import List, Optional
import json
import re

from rag.llm import get_llm_provider
from rag.llm.base_provider import LLMMessage, LLMProviderError
from graph.entities.prompts import ENTITY_EXTRACTION_SYSTEM_PROMPT, VALID_LABELS
from graph.models import ExtractedEntity
from graph.schema import NodeLabel
from graph.graph_builder.normalization import normalize_name
from utils import logger, settings

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


class EntityExtractionError(Exception):
    """Raised when entity extraction fails after retries."""


class EntityExtractor:
    """Extracts named entities from raw text using an LLM."""

    def _truncate(self, text: str) -> str:
        max_chars = settings.graph_max_extraction_chars
        if len(text) <= max_chars:
            return text
        logger.warning("Truncating text for entity extraction", original_len=len(text), max_chars=max_chars)
        return text[:max_chars]

    def _parse_response(self, raw_content: str) -> List[ExtractedEntity]:
        """Parse the LLM's JSON response defensively (models occasionally wrap
        JSON in markdown fences or add stray text)."""
        content = raw_content.strip()

        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            match = _JSON_BLOCK_RE.search(content)
            if not match:
                raise EntityExtractionError("LLM response did not contain a parseable JSON object")
            try:
                payload = json.loads(match.group(0))
            except json.JSONDecodeError as e:
                raise EntityExtractionError(f"Failed to parse LLM JSON response: {e}") from e

        raw_entities = payload.get("entities", [])
        if not isinstance(raw_entities, list):
            raise EntityExtractionError("'entities' field must be a list")

        entities: List[ExtractedEntity] = []
        for item in raw_entities:
            try:
                label_str = item.get("label", "")
                if label_str not in VALID_LABELS:
                    logger.warning("Dropping entity with invalid label", label=label_str, name=item.get("name"))
                    continue

                name = str(item.get("name", "")).strip()
                if not name:
                    continue

                entities.append(
                    ExtractedEntity(
                        name=name,
                        label=NodeLabel(label_str),
                        normalized_name=normalize_name(name),
                        attributes=item.get("attributes") or {},
                        confidence=float(item.get("confidence", 0.7)),
                        source_span=item.get("source_span"),
                    )
                )
            except (KeyError, ValueError, TypeError) as e:
                logger.warning("Skipping malformed extracted entity", error=str(e), item=item)
                continue

        return entities

    async def extract(self, text: str, provider_name: Optional[str] = None) -> List[ExtractedEntity]:
        """Extract entities from a single text unit. Never raises to the
        caller for LLM failures -- returns an empty list and logs, so a single
        bad chunk doesn't fail an entire graph build batch."""
        if not text or not text.strip():
            return []

        truncated = self._truncate(text)
        provider = get_llm_provider(name=provider_name or settings.agent_llm_provider)

        messages = [
            LLMMessage(role="system", content=ENTITY_EXTRACTION_SYSTEM_PROMPT),
            LLMMessage(role="user", content=truncated),
        ]

        try:
            response = await provider.generate(messages)
        except LLMProviderError as e:
            logger.error("Entity extraction LLM call failed", error=str(e))
            return []

        try:
            return self._parse_response(response.content)
        except EntityExtractionError as e:
            logger.error("Entity extraction parsing failed", error=str(e), raw_preview=response.content[:200])
            return []

    async def extract_batch(self, texts: List[str], provider_name: Optional[str] = None) -> List[ExtractedEntity]:
        """Extract entities across multiple text units, deduplicating by
        (label, normalized_name) while keeping the highest-confidence extraction."""
        all_entities: dict[tuple, ExtractedEntity] = {}

        for text in texts:
            extracted = await self.extract(text, provider_name=provider_name)
            for entity in extracted:
                key = (entity.label.value, entity.normalized_name)
                existing = all_entities.get(key)
                if existing is None or entity.confidence > existing.confidence:
                    all_entities[key] = entity

        return list(all_entities.values())


# Global instance
entity_extractor = EntityExtractor()
