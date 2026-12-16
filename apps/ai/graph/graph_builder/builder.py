"""Incremental knowledge graph construction.

Pipeline: extract entities -> extract relationships -> resolve duplicates
(exact + fuzzy match against existing graph nodes) -> merge/create nodes ->
merge/create relationships -> (optionally) mark source document processed.

Entity resolution strategy:
  1. Exact match on (organization_id, label, normalized_name) -- cheap indexed lookup.
  2. Fuzzy match: pull existing nodes of the same (organization_id, label) and
     compare `normalized_name` via `difflib.SequenceMatcher` ratio against
     `settings.graph_entity_similarity_threshold`. This catches near-duplicates
     like "Acme Corp" vs "Acme Corporation" that survive normalization due to
     typos/abbreviation differences.
  3. If neither matches, create a new node.

This keeps the resolver dependency-free (stdlib `difflib`) and bounded (only
compares within the same label+organization, not the whole graph).
"""
from typing import List, Dict, Optional
from dataclasses import dataclass, field
import difflib
import time
import uuid

from graph.connection import neo4j_connection
from graph.entities import entity_extractor
from graph.relationships import relationship_extractor
from graph.models import ExtractedEntity, ExtractedRelationship, GraphBuildResponse
from graph.graph_builder.normalization import normalize_name
from utils import logger, settings


@dataclass
class _ResolvedNode:
    id: str
    label: str
    name: str
    normalized_name: str
    was_created: bool


@dataclass
class _BuildStats:
    nodes_created: int = 0
    nodes_merged: int = 0
    relationships_created: int = 0
    relationships_merged: int = 0
    errors: List[str] = field(default_factory=list)


class GraphBuilder:
    """Extracts and incrementally writes enterprise knowledge into Neo4j."""

    async def _find_exact_match(self, organization_id: str, label: str, normalized_name: str) -> Optional[dict]:
        query = (
            f"MATCH (n:{label} {{organization_id: $org_id, normalized_name: $norm_name}}) "
            f"RETURN n.id AS id, n.name AS name, n.normalized_name AS normalized_name LIMIT 1"
        )
        records = await neo4j_connection.run_query(
            query, {"org_id": organization_id, "norm_name": normalized_name}
        )
        return records[0] if records else None

    async def _find_fuzzy_match(self, organization_id: str, label: str, normalized_name: str) -> Optional[dict]:
        """Fetch existing nodes of this label/org and compare via difflib.
        Bounded to a reasonable candidate set size to avoid pathological scans
        on very large single-tenant graphs."""
        query = (
            f"MATCH (n:{label} {{organization_id: $org_id}}) "
            f"RETURN n.id AS id, n.name AS name, n.normalized_name AS normalized_name LIMIT 2000"
        )
        candidates = await neo4j_connection.run_query(query, {"org_id": organization_id})

        best_match = None
        best_ratio = 0.0
        threshold = settings.graph_entity_similarity_threshold

        for candidate in candidates:
            candidate_norm = candidate.get("normalized_name") or ""
            if not candidate_norm:
                continue
            ratio = difflib.SequenceMatcher(None, normalized_name, candidate_norm).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_match = candidate

        if best_match and best_ratio >= threshold:
            return best_match
        return None

    async def _resolve_and_upsert_node(
        self, organization_id: str, entity: ExtractedEntity, source_document_id: Optional[str], stats: _BuildStats
    ) -> _ResolvedNode:
        """Resolve an extracted entity against the existing graph and
        create-or-merge the corresponding node."""
        label = entity.label.value

        existing = await self._find_exact_match(organization_id, label, entity.normalized_name)
        if existing is None:
            existing = await self._find_fuzzy_match(organization_id, label, entity.normalized_name)

        if existing is not None:
            node_id = existing["id"]
            # NOTE: node properties in Neo4j must be primitives or arrays
            # thereof -- an empty map/object literal (`{}`) is rejected with
            # "Property values can only be of primitive types or arrays
            # thereof". There is no generic `attributes` property stored on
            # nodes (entity-specific attributes aren't persisted as a single
            # blob; see ExtractedEntity.attributes, which is currently only
            # used transiently during extraction), so this update only
            # bumps `updated_at`/`mention_count`.
            query = (
                f"MATCH (n:{label} {{id: $id}}) "
                f"SET n.updated_at = datetime(), "
                f"    n.mention_count = coalesce(n.mention_count, 1) + 1 "
                f"RETURN n.id AS id, n.name AS name, n.normalized_name AS normalized_name"
            )
            await neo4j_connection.run_query(query, {"id": node_id})
            stats.nodes_merged += 1
            return _ResolvedNode(
                id=node_id, label=label, name=existing["name"],
                normalized_name=existing["normalized_name"], was_created=False,
            )

        new_id = str(uuid.uuid4())
        query = (
            f"CREATE (n:{label} {{"
            f"id: $id, organization_id: $org_id, name: $name, normalized_name: $norm_name, "
            f"mention_count: 1, source_document_id: $source_document_id, "
            f"created_at: datetime(), updated_at: datetime()"
            f"}}) "
            f"RETURN n.id AS id, n.name AS name, n.normalized_name AS normalized_name"
        )
        await neo4j_connection.run_query(
            query,
            {
                "id": new_id,
                "org_id": organization_id,
                "name": entity.name,
                "norm_name": entity.normalized_name,
                "source_document_id": source_document_id,
            },
        )
        stats.nodes_created += 1
        return _ResolvedNode(
            id=new_id, label=label, name=entity.name, normalized_name=entity.normalized_name, was_created=True,
        )

    async def _upsert_relationship(
        self,
        organization_id: str,
        source_node: _ResolvedNode,
        target_node: _ResolvedNode,
        relationship: ExtractedRelationship,
        source_document_id: Optional[str],
        stats: _BuildStats,
    ) -> None:
        """MERGE a relationship between two already-resolved nodes.
        Relationship type is validated against the enum by the extractor
        before reaching here, so it's safe to interpolate into Cypher."""
        rel_type = relationship.type.value

        query = (
            f"MATCH (a:{source_node.label} {{id: $source_id}}), (b:{target_node.label} {{id: $target_id}}) "
            f"MERGE (a)-[r:{rel_type} {{organization_id: $org_id}}]->(b) "
            f"ON CREATE SET r.id = $rel_id, r.created_at = datetime(), r.confidence = $confidence, "
            f"               r.source_document_id = $source_document_id "
            f"ON MATCH SET r.confidence = CASE WHEN $confidence > r.confidence THEN $confidence ELSE r.confidence END "
            f"RETURN r.id AS id, (r.created_at IS NOT NULL) AS has_created_at"
        )

        records = await neo4j_connection.run_query(
            query,
            {
                "source_id": source_node.id,
                "target_id": target_node.id,
                "org_id": organization_id,
                "rel_id": str(uuid.uuid4()),
                "confidence": relationship.confidence,
                "source_document_id": source_document_id,
            },
        )

        # Distinguishing create vs merge precisely would require comparing
        # timestamps; approximate by tracking based on whether both endpoint
        # nodes were newly created in this same batch (a reasonable heuristic
        # since brand-new nodes cannot have pre-existing relationships).
        if source_node.was_created or target_node.was_created:
            stats.relationships_created += 1
        else:
            stats.relationships_merged += 1

    async def build_from_texts(
        self,
        organization_id: str,
        texts: List[str],
        document_id: Optional[str] = None,
        provider_name: Optional[str] = None,
    ) -> GraphBuildResponse:
        """
        Run the full extract -> resolve -> merge -> write pipeline for a batch
        of source texts (e.g. document chunks), scoped to one organization.
        """
        start = time.perf_counter()
        stats = _BuildStats()
        total_entities_extracted = 0
        total_relationships_extracted = 0

        for text in texts:
            try:
                entities = await entity_extractor.extract(text, provider_name=provider_name)
                total_entities_extracted += len(entities)

                if not entities:
                    continue

                relationships = await relationship_extractor.extract(text, entities, provider_name=provider_name)
                total_relationships_extracted += len(relationships)

                # Resolve + upsert all entities for this text unit first, so
                # relationship writes can reference already-resolved node ids.
                resolved_by_name: Dict[str, _ResolvedNode] = {}
                for entity in entities:
                    try:
                        resolved = await self._resolve_and_upsert_node(organization_id, entity, document_id, stats)
                        resolved_by_name[entity.name] = resolved
                    except Exception as e:
                        msg = f"Failed to upsert entity '{entity.name}': {e}"
                        logger.error("Graph node upsert failed", entity=entity.name, error=str(e))
                        stats.errors.append(msg)

                for relationship in relationships:
                    source_node = resolved_by_name.get(relationship.source_name)
                    target_node = resolved_by_name.get(relationship.target_name)
                    if source_node is None or target_node is None:
                        continue
                    try:
                        await self._upsert_relationship(
                            organization_id, source_node, target_node, relationship, document_id, stats
                        )
                    except Exception as e:
                        msg = f"Failed to upsert relationship '{relationship.source_name}'->'{relationship.target_name}': {e}"
                        logger.error("Graph relationship upsert failed", error=str(e))
                        stats.errors.append(msg)

            except Exception as e:
                msg = f"Failed to process text unit: {e}"
                logger.error("Graph build text unit failed", error=str(e))
                stats.errors.append(msg)

        latency_ms = int((time.perf_counter() - start) * 1000)

        logger.info(
            "Graph build completed",
            organization_id=organization_id,
            document_id=document_id,
            nodes_created=stats.nodes_created,
            nodes_merged=stats.nodes_merged,
            relationships_created=stats.relationships_created,
            relationships_merged=stats.relationships_merged,
            latency_ms=latency_ms,
        )

        return GraphBuildResponse(
            nodes_created=stats.nodes_created,
            nodes_merged=stats.nodes_merged,
            relationships_created=stats.relationships_created,
            relationships_merged=stats.relationships_merged,
            entities_extracted=total_entities_extracted,
            relationships_extracted=total_relationships_extracted,
            latency_ms=latency_ms,
            errors=stats.errors,
        )

    async def update_from_texts(
        self, organization_id: str, document_id: str, texts: List[str], provider_name: Optional[str] = None
    ) -> GraphBuildResponse:
        """
        Incremental update entry point (POST /graph/update). Functionally
        identical to `build_from_texts` -- the resolve/merge logic in
        `_resolve_and_upsert_node`/`_upsert_relationship` already handles the
        create-vs-merge distinction, which is what makes graph construction
        "incremental" rather than a full rebuild.
        """
        return await self.build_from_texts(
            organization_id=organization_id, texts=texts, document_id=document_id, provider_name=provider_name
        )


# Global instance
graph_builder = GraphBuilder()
