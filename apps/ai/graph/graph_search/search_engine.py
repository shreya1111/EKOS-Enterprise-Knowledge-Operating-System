"""Graph search engine: node/relationship search, shortest path, neighborhood
expansion, subgraph retrieval, entity lookup, and dependency traversal.

Every query is scoped by `organization_id` for tenant isolation -- this is
the graph-layer equivalent of the `require_organization` dependency used
throughout the REST API, since Neo4j Community Edition has no native
multi-database tenancy.

Cypher injection safety: labels/relationship types are only ever
interpolated into query strings after being validated against the
`NodeLabel`/`RelationshipType` enums (either by the caller passing enum
members directly, or via `schema.all_node_labels()`/`all_relationship_types()`
allow-lists) -- never from raw, unvalidated user strings.
"""
from typing import List, Optional
from datetime import datetime
import re
import time

from graph.connection import neo4j_connection
from graph.schema import NodeLabel, RelationshipType, all_node_labels, all_relationship_types
from graph.models import GraphNode, GraphRelationship, GraphPath, Subgraph
from utils import logger, settings

# Stopwords excluded when tokenizing a free-text query into significant
# keywords for node search. Kept small/deterministic (no NLP dependency),
# mirroring the lightweight, dependency-free style of
# `rag.retriever.query_processor`.
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "was", "were",
    "what", "who", "whom", "which", "does", "do", "did", "has", "have", "had", "with", "by",
    "its", "it", "this", "that", "these", "those", "find", "identify", "determine", "specific",
    "project's", "manager", "manages", "manage", "lead", "leads",
}
_WORD_RE = re.compile(r"[a-zA-Z0-9]+")


def _extract_keywords(query: str) -> List[str]:
    """Tokenize a free-text query into significant lowercase keywords
    (length > 2, not a stopword), preserving order and de-duplicating.

    This lets `search_nodes` handle full-sentence task descriptions (e.g.
    an LLM planner's "Find the specific project 'Checkout Redesign' and
    identify its assigned manager") rather than only exact/substring
    matches on the whole string, which would never match a short entity
    name like "Checkout Redesign" embedded in a longer sentence.
    """
    seen = set()
    keywords = []
    for word in _WORD_RE.findall(query.lower()):
        if len(word) <= 2 or word in _STOPWORDS or word in seen:
            continue
        seen.add(word)
        keywords.append(word)
    return keywords


def _to_py_datetime(value):
    """Convert a neo4j.time.DateTime (or any object exposing to_native()) into
    a stdlib datetime, since Pydantic v2 does not accept the driver's native
    temporal type directly."""
    if value is None:
        return None
    to_native = getattr(value, "to_native", None)
    if callable(to_native):
        return to_native()
    return value


def _row_to_node(row: dict, node_key: str = "n", labels_key: str = "labels") -> GraphNode:
    """Convert a Neo4j result row into a GraphNode, extracting well-known
    properties and bucketing everything else into `attributes`."""
    props = dict(row[node_key])
    labels = row.get(labels_key) or []
    label = labels[0] if labels else "Unknown"

    known = {"id", "organization_id", "name", "normalized_name", "created_at", "updated_at"}
    attributes = {k: v for k, v in props.items() if k not in known}

    return GraphNode(
        id=props.get("id"),
        label=label,
        name=props.get("name", ""),
        normalized_name=props.get("normalized_name", ""),
        organization_id=props.get("organization_id", ""),
        attributes=attributes,
        created_at=_to_py_datetime(props.get("created_at")),
        updated_at=_to_py_datetime(props.get("updated_at")),
    )


def _row_to_relationship(row: dict, rel_key: str = "r", type_key: str = "rel_type") -> GraphRelationship:
    props = dict(row[rel_key])
    rel_type = row.get(type_key, "")

    known = {"organization_id", "created_at", "confidence", "source_document_id", "id"}
    attributes = {k: v for k, v in props.items() if k not in known}

    return GraphRelationship(
        id=props.get("id", ""),
        type=rel_type,
        source_id=row.get("source_id", ""),
        target_id=row.get("target_id", ""),
        organization_id=props.get("organization_id", ""),
        confidence=props.get("confidence"),
        source_document_id=props.get("source_document_id"),
        attributes=attributes,
        created_at=_to_py_datetime(props.get("created_at")),
    )


class GraphSearchEngine:
    """Read-only query operations over the enterprise knowledge graph."""

    async def search_nodes(
        self,
        organization_id: str,
        query: str,
        labels: Optional[List[NodeLabel]] = None,
        limit: int = 25,
    ) -> List[GraphNode]:
        """
        Free-text search over node `name`, optionally filtered to a set of
        labels. Uses CONTAINS (case-insensitive via toLower) rather than
        full-text indexes, since Neo4j Community's full-text index feature
        set is limited and this keeps behavior predictable across editions.

        Matches if EITHER:
          (a) the whole query string is a substring of the node name
              (handles short, exact-ish lookups like "Sarah" or "Acme Corp"), OR
          (b) at least one significant keyword extracted from the query is
              a substring of the node name (handles full-sentence task
              descriptions like "Find the project Checkout Redesign and its
              manager", where the entity name "Checkout Redesign" is embedded
              in a longer sentence rather than being the entire query).

        Results are ordered by keyword match count (more overlapping
        keywords first) then mention_count, so multi-keyword matches (closer
        to an exact entity name) outrank single-keyword coincidental matches.
        """
        keywords = _extract_keywords(query) or [query.lower().strip()]

        label_match_clause = "true"
        params = {"org_id": organization_id, "full_query": query.lower(), "keywords": keywords, "limit": limit}

        if labels:
            label_names = [l.value for l in labels]
            label_match_clause = "any(l IN labels(n) WHERE l IN $label_names)"
            params["label_names"] = label_names

        cypher = (
            f"MATCH (n) WHERE n.organization_id = $org_id AND {label_match_clause} "
            f"WITH n, [kw IN $keywords WHERE toLower(n.name) CONTAINS kw] AS matched_keywords, "
            f"     (toLower(n.name) CONTAINS $full_query) AS full_match "
            f"WHERE full_match OR size(matched_keywords) > 0 "
            f"RETURN n, labels(n) AS labels, size(matched_keywords) AS keyword_matches, full_match "
            f"ORDER BY full_match DESC, keyword_matches DESC, n.mention_count DESC "
            f"LIMIT $limit"
        )

        rows = await neo4j_connection.run_query(cypher, params)
        return [_row_to_node(row) for row in rows]

    async def search_relationships(
        self,
        organization_id: str,
        types: Optional[List[RelationshipType]] = None,
        node_id: Optional[str] = None,
        limit: int = 25,
    ) -> List[GraphRelationship]:
        """Search relationships, optionally filtered by type and/or one endpoint node id."""
        type_filter = ""
        if types:
            type_names = "|".join(t.value for t in types)
            type_filter = f":{type_names}"

        node_clause = ""
        params = {"org_id": organization_id, "limit": limit}
        if node_id:
            node_clause = "WHERE a.id = $node_id OR b.id = $node_id"
            params["node_id"] = node_id

        cypher = (
            f"MATCH (a)-[r{type_filter}]->(b) "
            f"WHERE r.organization_id = $org_id "
            + (f"AND ({node_clause.replace('WHERE ', '')}) " if node_clause else "")
            + "RETURN r, type(r) AS rel_type, a.id AS source_id, b.id AS target_id "
            "LIMIT $limit"
        )
        rows = await neo4j_connection.run_query(cypher, params)
        return [_row_to_relationship(row) for row in rows]

    async def shortest_path(
        self, organization_id: str, source_id: str, target_id: str, max_hops: int = 6
    ) -> Optional[GraphPath]:
        """Find the shortest path between two nodes (undirected, any relationship type),
        scoped to the organization's subgraph."""
        cypher = (
            "MATCH (a {id: $source_id, organization_id: $org_id}), "
            "      (b {id: $target_id, organization_id: $org_id}) "
            f"MATCH p = shortestPath((a)-[*..{max_hops}]-(b)) "
            "RETURN p"
        )
        rows = await neo4j_connection.run_query(cypher, {"source_id": source_id, "target_id": target_id, "org_id": organization_id})

        if not rows:
            return None

        path = rows[0]["p"]
        nodes = [
            GraphNode(
                id=n.get("id"), label=list(n.labels)[0] if n.labels else "Unknown",
                name=n.get("name", ""), normalized_name=n.get("normalized_name", ""),
                organization_id=n.get("organization_id", ""),
                attributes={k: v for k, v in dict(n).items() if k not in {"id", "organization_id", "name", "normalized_name", "created_at", "updated_at"}},
                created_at=_to_py_datetime(n.get("created_at")), updated_at=_to_py_datetime(n.get("updated_at")),
            )
            for n in path.nodes
        ]
        relationships = [
            GraphRelationship(
                id=r.get("id", ""), type=r.type,
                source_id=r.start_node.get("id", ""), target_id=r.end_node.get("id", ""),
                organization_id=r.get("organization_id", ""), confidence=r.get("confidence"),
                source_document_id=r.get("source_document_id"),
                attributes={k: v for k, v in dict(r).items() if k not in {"organization_id", "created_at", "confidence", "source_document_id", "id"}},
                created_at=_to_py_datetime(r.get("created_at")),
            )
            for r in path.relationships
        ]

        return GraphPath(nodes=nodes, relationships=relationships, length=len(relationships))

    async def neighborhood(
        self,
        organization_id: str,
        node_id: str,
        hops: int = 1,
        relationship_types: Optional[List[RelationshipType]] = None,
        limit: int = 50,
    ) -> Subgraph:
        """Expand a node's neighborhood up to N hops, optionally filtered by relationship type."""
        hops = min(hops, settings.graph_max_hops)
        type_filter = ""
        if relationship_types:
            type_names = "|".join(t.value for t in relationship_types)
            type_filter = f":{type_names}"

        cypher = (
            f"MATCH (center {{id: $node_id, organization_id: $org_id}}) "
            f"MATCH path = (center)-[r{type_filter}*1..{hops}]-(other) "
            f"WHERE other.organization_id = $org_id "
            f"UNWIND relationships(path) AS rel "
            f"WITH center, other, rel LIMIT $limit "
            f"RETURN DISTINCT center, other, labels(other) AS other_labels, "
            f"       rel, type(rel) AS rel_type, "
            f"       startNode(rel).id AS source_id, endNode(rel).id AS target_id"
        )

        rows = await neo4j_connection.run_query(
            cypher, {"node_id": node_id, "org_id": organization_id, "limit": limit}
        )

        nodes_by_id: dict = {}
        relationships: list = []

        for row in rows:
            center_props = dict(row["center"])
            if center_props.get("id"):
                nodes_by_id[center_props["id"]] = GraphNode(
                    id=center_props.get("id"), label="Unknown",
                    name=center_props.get("name", ""), normalized_name=center_props.get("normalized_name", ""),
                    organization_id=center_props.get("organization_id", ""),
                    attributes={}, created_at=_to_py_datetime(center_props.get("created_at")),
                    updated_at=_to_py_datetime(center_props.get("updated_at")),
                )

            other_node = _row_to_node(row, node_key="other", labels_key="other_labels")
            nodes_by_id[other_node.id] = other_node

            relationships.append(_row_to_relationship(row, rel_key="rel"))

        return Subgraph(nodes=list(nodes_by_id.values()), relationships=relationships)

    async def subgraph(self, organization_id: str, node_ids: List[str], hops: int = 1) -> Subgraph:
        """Retrieve the induced subgraph around a set of seed nodes."""
        hops = min(hops, settings.graph_max_hops)

        if hops == 0:
            cypher = (
                "MATCH (n) WHERE n.id IN $node_ids AND n.organization_id = $org_id "
                "RETURN n, labels(n) AS labels"
            )
            rows = await neo4j_connection.run_query(cypher, {"node_ids": node_ids, "org_id": organization_id})
            nodes = [_row_to_node(row) for row in rows]
            return Subgraph(nodes=nodes, relationships=[])

        cypher = (
            f"MATCH (seed) WHERE seed.id IN $node_ids AND seed.organization_id = $org_id "
            f"MATCH path = (seed)-[*0..{hops}]-(other) WHERE other.organization_id = $org_id "
            f"WITH collect(DISTINCT other) AS all_nodes "
            f"UNWIND all_nodes AS n "
            f"OPTIONAL MATCH (n)-[r]->(m) WHERE m IN all_nodes AND r.organization_id = $org_id "
            f"RETURN DISTINCT n, labels(n) AS labels, r, type(r) AS rel_type, "
            f"       n.id AS source_id, m.id AS target_id"
        )
        rows = await neo4j_connection.run_query(cypher, {"node_ids": node_ids, "org_id": organization_id})

        nodes_by_id: dict = {}
        relationships: list = []

        for row in rows:
            node = _row_to_node(row)
            nodes_by_id[node.id] = node

            if row.get("r") is not None:
                relationships.append(_row_to_relationship(row))

        return Subgraph(nodes=list(nodes_by_id.values()), relationships=relationships)

    async def get_node(self, organization_id: str, node_id: str) -> Optional[GraphNode]:
        """Fetch a single node by id, scoped to the organization."""
        cypher = "MATCH (n {id: $node_id, organization_id: $org_id}) RETURN n, labels(n) AS labels"
        rows = await neo4j_connection.run_query(cypher, {"node_id": node_id, "org_id": organization_id})
        if not rows:
            return None
        return _row_to_node(rows[0])

    async def entity_lookup(self, organization_id: str, node_id: str) -> Optional[tuple]:
        """Look up a node plus all of its directly connected relationships."""
        node = await self.get_node(organization_id, node_id)
        if node is None:
            return None

        relationships = await self.search_relationships(organization_id, node_id=node_id, limit=settings.graph_search_max_limit)
        return node, relationships

    async def dependency_traversal(
        self, organization_id: str, node_id: str, max_hops: int = 5, reverse: bool = False
    ) -> List[GraphNode]:
        """
        Follow DEPENDS_ON edges from a node.

        reverse=False: what this node depends on (outgoing DEPENDS_ON edges).
        reverse=True: what depends on this node (incoming DEPENDS_ON edges).
        """
        max_hops = min(max_hops, settings.graph_max_hops * 2)
        # reverse=False: (start)-[:DEPENDS_ON*..]->(dep)  -- what start depends on
        # reverse=True:  (start)<-[:DEPENDS_ON*..]-(dep)  -- what depends on start
        left_arrow = "<-" if reverse else "-"
        right_arrow = "-" if reverse else "->"

        cypher = (
            f"MATCH (start {{id: $node_id, organization_id: $org_id}}) "
            f"MATCH path = (start){left_arrow}[:DEPENDS_ON*1..{max_hops}]{right_arrow}(dep) "
            f"WHERE dep.organization_id = $org_id "
            f"RETURN DISTINCT dep, labels(dep) AS labels"
        )
        rows = await neo4j_connection.run_query(cypher, {"node_id": node_id, "org_id": organization_id})
        return [_row_to_node(row, node_key="dep") for row in rows]

    async def graph_stats(self, organization_id: str) -> dict:
        """Summary counts used by the Knowledge Graph Explorer dashboard."""
        node_count_rows = await neo4j_connection.run_query(
            "MATCH (n) WHERE n.organization_id = $org_id RETURN count(n) AS count",
            {"org_id": organization_id},
        )
        rel_count_rows = await neo4j_connection.run_query(
            "MATCH ()-[r]->() WHERE r.organization_id = $org_id RETURN count(r) AS count",
            {"org_id": organization_id},
        )
        label_counts_rows = await neo4j_connection.run_query(
            "MATCH (n) WHERE n.organization_id = $org_id "
            "UNWIND labels(n) AS label RETURN label, count(*) AS count ORDER BY count DESC",
            {"org_id": organization_id},
        )

        return {
            "total_nodes": node_count_rows[0]["count"] if node_count_rows else 0,
            "total_relationships": rel_count_rows[0]["count"] if rel_count_rows else 0,
            "nodes_by_label": {row["label"]: row["count"] for row in label_counts_rows},
        }


# Global instance
graph_search_engine = GraphSearchEngine()
