"""Graph-backed tools: entity lookup, relationship lookup, graph search,
dependency traversal. Thin wrappers around `graph.graph_search.graph_search_engine`
that adapt its Pydantic models into plain dicts for tool result summaries.
"""
from typing import Optional, List
from agents.tools.base import BaseTool
from agents.tools.registry import tool_registry
from graph.graph_search import graph_search_engine
from graph.schema import RelationshipType


class GraphSearchTool(BaseTool):
    """Free-text search over knowledge graph node names."""
    name = "graph_search"
    description = "Search the enterprise knowledge graph for entities (people, projects, departments, etc.) matching a free-text query."

    async def _execute(self, organization_id: str, query: str, limit: int = 10, **kwargs):
        nodes = await graph_search_engine.search_nodes(organization_id, query, limit=limit)
        return [n.dict() for n in nodes]

    def summarize(self, data) -> str:
        if not data:
            return "No matching entities found in the knowledge graph"
        names = ", ".join(f"{d['name']} ({d['label']})" for d in data[:5])
        return f"Found {len(data)} entities: {names}" + (" ..." if len(data) > 5 else "")


class EntityLookupTool(BaseTool):
    """Look up a specific graph node by id, plus its direct relationships."""
    name = "entity_lookup"
    description = "Look up a specific knowledge graph entity by its node id and return its direct relationships."

    async def _execute(self, organization_id: str, node_id: str, **kwargs):
        result = await graph_search_engine.entity_lookup(organization_id, node_id)
        if result is None:
            return None
        node, relationships = result
        return {"node": node.dict(), "relationships": [r.dict() for r in relationships]}

    def summarize(self, data) -> str:
        if data is None:
            return "Entity not found"
        return f"{data['node']['name']} ({data['node']['label']}) with {len(data['relationships'])} relationship(s)"


class RelationshipLookupTool(BaseTool):
    """Look up relationships, optionally filtered by endpoint node."""
    name = "relationship_lookup"
    description = "Look up relationships in the knowledge graph, optionally filtered by an endpoint entity id."

    async def _execute(self, organization_id: str, node_id: Optional[str] = None, limit: int = 25, **kwargs):
        relationships = await graph_search_engine.search_relationships(organization_id, node_id=node_id, limit=limit)
        return [r.dict() for r in relationships]

    def summarize(self, data) -> str:
        if not data:
            return "No relationships found"
        return f"Found {len(data)} relationship(s)"


class DependencyTraversalTool(BaseTool):
    """Follow DEPENDS_ON edges from a node."""
    name = "dependency_traversal"
    description = "Traverse DEPENDS_ON relationships from an entity to find what it depends on (or what depends on it)."

    async def _execute(self, organization_id: str, node_id: str, max_hops: int = 5, reverse: bool = False, **kwargs):
        nodes = await graph_search_engine.dependency_traversal(organization_id, node_id, max_hops=max_hops, reverse=reverse)
        return [n.dict() for n in nodes]

    def summarize(self, data) -> str:
        if not data:
            return "No dependencies found"
        names = ", ".join(n["name"] for n in data[:5])
        return f"Found {len(data)} dependency node(s): {names}"


class GraphNeighborhoodTool(BaseTool):
    """Expand a node's local neighborhood."""
    name = "graph_neighborhood"
    description = "Expand an entity's neighborhood in the knowledge graph to find directly and indirectly connected entities."

    async def _execute(self, organization_id: str, node_id: str, hops: int = 1, limit: int = 50, **kwargs):
        subgraph = await graph_search_engine.neighborhood(organization_id, node_id, hops=hops, limit=limit)
        return {"nodes": [n.dict() for n in subgraph.nodes], "relationships": [r.dict() for r in subgraph.relationships]}

    def summarize(self, data) -> str:
        return f"Neighborhood: {len(data['nodes'])} entities, {len(data['relationships'])} relationships"


tool_registry.register(GraphSearchTool())
tool_registry.register(EntityLookupTool())
tool_registry.register(RelationshipLookupTool())
tool_registry.register(DependencyTraversalTool())
tool_registry.register(GraphNeighborhoodTool())
