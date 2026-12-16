"""Pydantic schemas for the Knowledge Graph domain (Phase 4).

Follows the same conventions as `rag/models.py`: plain BaseModel schemas,
enums for closed vocabularies, `Field` constraints on API-facing request
models.
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

from graph.schema import NodeLabel, RelationshipType


# =============================================================================
# Extraction
# =============================================================================

class ExtractedEntity(BaseModel):
    """A single entity extracted from source text, prior to graph merge."""
    name: str
    label: NodeLabel
    normalized_name: str
    attributes: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(0.7, ge=0.0, le=1.0)
    source_span: Optional[str] = None  # short verbatim excerpt supporting the extraction


class ExtractedRelationship(BaseModel):
    """A single relationship extracted between two entities, prior to graph merge."""
    source_name: str
    source_label: NodeLabel
    target_name: str
    target_label: NodeLabel
    type: RelationshipType
    confidence: float = Field(0.6, ge=0.0, le=1.0)
    attributes: Dict[str, Any] = Field(default_factory=dict)


class ExtractionResult(BaseModel):
    """Combined output of the entity + relationship extraction pipeline for one text unit."""
    entities: List[ExtractedEntity] = Field(default_factory=list)
    relationships: List[ExtractedRelationship] = Field(default_factory=list)
    source_document_id: Optional[str] = None


# =============================================================================
# Graph nodes / relationships (as returned by the API)
# =============================================================================

class GraphNode(BaseModel):
    """A node as returned by graph search/read APIs."""
    id: str
    label: str
    name: str
    normalized_name: str
    organization_id: str
    attributes: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class GraphRelationship(BaseModel):
    """A relationship as returned by graph search/read APIs."""
    id: str
    type: str
    source_id: str
    target_id: str
    organization_id: str
    confidence: Optional[float] = None
    source_document_id: Optional[str] = None
    attributes: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


class GraphPath(BaseModel):
    """A path between two nodes: alternating nodes and relationships."""
    nodes: List[GraphNode]
    relationships: List[GraphRelationship]
    length: int


class Subgraph(BaseModel):
    """A bounded set of nodes and relationships (e.g. a neighborhood expansion)."""
    nodes: List[GraphNode]
    relationships: List[GraphRelationship]


# =============================================================================
# Graph Build / Update API
# =============================================================================

class GraphBuildRequest(BaseModel):
    """Build (or incrementally update) the graph from a batch of source texts."""
    document_id: Optional[str] = None
    texts: List[str] = Field(..., min_length=1, max_length=200)


class GraphBuildResponse(BaseModel):
    """Summary of a graph build/update operation."""
    nodes_created: int
    nodes_merged: int
    relationships_created: int
    relationships_merged: int
    entities_extracted: int
    relationships_extracted: int
    latency_ms: int
    errors: List[str] = Field(default_factory=list)


class GraphUpdateRequest(BaseModel):
    """Incrementally update the graph from newly ingested/changed source texts."""
    document_id: str
    texts: List[str] = Field(..., min_length=1, max_length=200)


# =============================================================================
# Graph Search API
# =============================================================================

class NodeSearchRequest(BaseModel):
    """Free-text + optional label-filtered node search."""
    query: str = Field(..., min_length=1, max_length=500)
    labels: Optional[List[NodeLabel]] = None
    limit: int = Field(25, ge=1, le=200)


class NodeSearchResponse(BaseModel):
    nodes: List[GraphNode]
    total: int


class RelationshipSearchRequest(BaseModel):
    """Search relationships, optionally filtered by type and/or endpoint node id."""
    types: Optional[List[RelationshipType]] = None
    node_id: Optional[str] = None
    limit: int = Field(25, ge=1, le=200)


class RelationshipSearchResponse(BaseModel):
    relationships: List[GraphRelationship]
    total: int


class ShortestPathRequest(BaseModel):
    source_id: str
    target_id: str
    max_hops: int = Field(6, ge=1, le=15)


class NeighborhoodRequest(BaseModel):
    node_id: str
    hops: int = Field(1, ge=1, le=4)
    relationship_types: Optional[List[RelationshipType]] = None
    limit: int = Field(50, ge=1, le=500)


class SubgraphRequest(BaseModel):
    node_ids: List[str] = Field(..., min_length=1, max_length=50)
    hops: int = Field(1, ge=0, le=4)


class EntityLookupResponse(BaseModel):
    node: GraphNode
    relationships: List[GraphRelationship]


class DependencyTraversalRequest(BaseModel):
    """Follow DEPENDS_ON edges from a node to surface its dependency chain."""
    node_id: str
    max_hops: int = Field(5, ge=1, le=10)
    reverse: bool = False  # False = what this node depends on; True = what depends on this node
