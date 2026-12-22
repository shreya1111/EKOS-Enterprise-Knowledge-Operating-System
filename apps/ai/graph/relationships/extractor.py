"""LLM-driven relationship extraction between already-extracted entities."""
from typing import List, Optional
import json
import re

from rag.llm import get_llm_provider
from rag.llm.base_provider import LLMMessage, LLMProviderError
from graph.relationships.prompts import RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT, VALID_RELATIONSHIP_TYPES
from graph.models import ExtractedEntity, ExtractedRelationship
from graph.schema import RelationshipType
from utils import logger, settings

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


class RelationshipExtractionError(Exception):
    """Raised when relationship extraction fails after retries."""


class RelationshipExtractor:
    """Extracts relationships between known entities using an LLM."""

    def _entities_prompt_block(self, entities: List[ExtractedEntity]) -> str:
        lines = [f'- "{e.name}" ({e.label.value})' for e in entities]
        return "\n".join(lines)

    def _parse_response(
        self, raw_content: str, entities_by_name: dict
    ) -> List[ExtractedRelationship]:
        content = raw_content.strip()

        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            match = _JSON_BLOCK_RE.search(content)
            if not match:
                raise RelationshipExtractionError("LLM response did not contain a parseable JSON object")
            try:
                payload = json.loads(match.group(0))
            except json.JSONDecodeError as e:
                raise RelationshipExtractionError(f"Failed to parse LLM JSON response: {e}") from e

        raw_relationships = payload.get("relationships", [])
        if not isinstance(raw_relationships, list):
            raise RelationshipExtractionError("'relationships' field must be a list")

        relationships: List[ExtractedRelationship] = []
        for item in raw_relationships:
            try:
                type_str = item.get("type", "")
                if type_str not in VALID_RELATIONSHIP_TYPES:
                    logger.warning("Dropping relationship with invalid type", type=type_str)
                    continue

                source_name = str(item.get("source_name", "")).strip()
                target_name = str(item.get("target_name", "")).strip()

                source_entity = entities_by_name.get(source_name)
                target_entity = entities_by_name.get(target_name)

                if source_entity is None or target_entity is None:
                    logger.warning(
                        "Dropping relationship referencing unknown entity",
                        source_name=source_name,
                        target_name=target_name,
                    )
                    continue

                if source_name == target_name:
                    continue  # no self-relationships

                relationships.append(
                    ExtractedRelationship(
                        source_name=source_name,
                        source_label=source_entity.label,
                        target_name=target_name,
                        target_label=target_entity.label,
                        type=RelationshipType(type_str),
                        confidence=float(item.get("confidence", 0.6)),
                        attributes=item.get("attributes") or {},
                    )
                )
            except (KeyError, ValueError, TypeError) as e:
                logger.warning("Skipping malformed extracted relationship", error=str(e), item=item)
                continue

        return relationships

    async def extract(
        self,
        text: str,
        entities: List[ExtractedEntity],
        provider_name: Optional[str] = None,
    ) -> List[ExtractedRelationship]:
        """Extract relationships between the given entities as evidenced by `text`.
        Requires at least 2 entities; returns [] otherwise. Never raises to the
        caller for LLM failures."""
        if not text or not text.strip() or len(entities) < 2:
            return []

        entities_by_name = {e.name: e for e in entities}
        provider = get_llm_provider(name=provider_name or settings.agent_llm_provider)

        max_chars = settings.graph_max_extraction_chars
        truncated_text = text[:max_chars]

        user_content = (
            f"Text:\n{truncated_text}\n\n"
            f"Entities identified in this text:\n{self._entities_prompt_block(entities)}\n\n"
            f"Extract relationships between these entities."
        )

        messages = [
            LLMMessage(role="system", content=RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT),
            LLMMessage(role="user", content=user_content),
        ]

        try:
            response = await provider.generate(messages)
        except LLMProviderError as e:
            logger.error("Relationship extraction LLM call failed", error=str(e))
            return []

        try:
            return self._parse_response(response.content, entities_by_name)
        except RelationshipExtractionError as e:
            logger.error("Relationship extraction parsing failed", error=str(e), raw_preview=response.content[:200])
            return []


# Global instance
relationship_extractor = RelationshipExtractor()
