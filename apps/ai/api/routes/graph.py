"""Knowledge Graph API routes (Phase 4).

Follows the exact conventions of `api/routes/search.py`/`chat.py`: every
route depends on `db`, `current_user`, `organization_id` (via
`require_organization`), rate limiting is an inline awaited call at the top
of the handler body, and errors are mapped to HTTPException with the same
status code conventions (404 for not-found, 429 for rate limit, 500 for
unexpected failures).
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from api.dependencies import get_db, get_current_user, require_organization
from graph.graph_builder import graph_builder
from graph.graph_search import graph_search_engine
from graph.connection import neo4j_connection, GraphConnectionError
from graph.models import (
    GraphBuildRequest, GraphBuildResponse, GraphUpdateRequest,
    NodeSearchRequest, NodeSearchResponse,
    RelationshipSearchRequest, RelationshipSearchResponse,
    ShortestPathRequest, GraphPath,
    NeighborhoodRequest, Subgraph, SubgraphRequest,
    EntityLookupResponse, DependencyTraversalRequest, GraphNode,
)
from rag.cache import rate_limiter
from utils import logger, settings

router = APIRouter(prefix="/graph", tags=["knowledge-graph"])


@router.post("/build", response_model=GraphBuildResponse)
async def build_graph(
    request: GraphBuildRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Build (or incrementally extend) the knowledge graph from a batch of source texts."""
    allowed = await rate_limiter.is_allowed(
        bucket="graph_build", identifier=f"{organization_id}:{current_user['user_id']}",
        limit_per_minute=settings.graph_build_rate_limit_per_minute,
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Graph build rate limit exceeded")

    try:
        return await graph_builder.build_from_texts(
            organization_id=organization_id, texts=request.texts, document_id=request.document_id,
        )
    except GraphConnectionError as e:
        logger.error("Graph build failed: connection error", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")
    except Exception as e:
        logger.error("Graph build failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Graph build failed")


@router.post("/update", response_model=GraphBuildResponse)
async def update_graph(
    request: GraphUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Incrementally update the knowledge graph from newly ingested/changed document text."""
    allowed = await rate_limiter.is_allowed(
        bucket="graph_build", identifier=f"{organization_id}:{current_user['user_id']}",
        limit_per_minute=settings.graph_build_rate_limit_per_minute,
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Graph build rate limit exceeded")

    try:
        return await graph_builder.update_from_texts(
            organization_id=organization_id, document_id=request.document_id, texts=request.texts,
        )
    except GraphConnectionError as e:
        logger.error("Graph update failed: connection error", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")
    except Exception as e:
        logger.error("Graph update failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Graph update failed")


@router.get("/node/{node_id}", response_model=GraphNode)
async def get_node(
    node_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Fetch a single node by id."""
    try:
        node = await graph_search_engine.get_node(organization_id, node_id)
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")

    if node is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")
    return node


@router.get("/node/{node_id}/lookup", response_model=EntityLookupResponse)
async def entity_lookup(
    node_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Look up a node plus all of its directly connected relationships."""
    try:
        result = await graph_search_engine.entity_lookup(organization_id, node_id)
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")

    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found")

    node, relationships = result
    return EntityLookupResponse(node=node, relationships=relationships)


@router.get("/search", response_model=NodeSearchResponse)
async def search_nodes(
    query: str = Query(..., min_length=1, max_length=500),
    limit: int = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Free-text node search across the knowledge graph."""
    allowed = await rate_limiter.is_allowed(
        bucket="graph_search", identifier=f"{organization_id}:{current_user['user_id']}",
        limit_per_minute=settings.graph_search_rate_limit_per_minute,
    )
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Graph search rate limit exceeded")

    effective_limit = min(limit or settings.graph_search_default_limit, settings.graph_search_max_limit)

    try:
        nodes = await graph_search_engine.search_nodes(organization_id, query, limit=effective_limit)
        return NodeSearchResponse(nodes=nodes, total=len(nodes))
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")
    except Exception as e:
        logger.error("Node search failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Node search failed")


@router.get("/relationships", response_model=RelationshipSearchResponse)
async def search_relationships(
    node_id: str = Query(None),
    limit: int = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Search relationships, optionally filtered by one endpoint node id."""
    effective_limit = min(limit or settings.graph_search_default_limit, settings.graph_search_max_limit)

    try:
        relationships = await graph_search_engine.search_relationships(
            organization_id, node_id=node_id, limit=effective_limit
        )
        return RelationshipSearchResponse(relationships=relationships, total=len(relationships))
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")
    except Exception as e:
        logger.error("Relationship search failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Relationship search failed")


@router.get("/path", response_model=GraphPath)
async def shortest_path(
    source_id: str = Query(...),
    target_id: str = Query(...),
    max_hops: int = Query(6, ge=1, le=15),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Find the shortest path between two nodes."""
    try:
        path = await graph_search_engine.shortest_path(organization_id, source_id, target_id, max_hops=max_hops)
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")

    if path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No path found between the given nodes")
    return path


@router.get("/neighbors", response_model=Subgraph)
async def neighborhood(
    node_id: str = Query(...),
    hops: int = Query(1, ge=1, le=4),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Expand a node's neighborhood up to N hops."""
    try:
        return await graph_search_engine.neighborhood(organization_id, node_id, hops=hops, limit=limit)
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")
    except Exception as e:
        logger.error("Neighborhood expansion failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Neighborhood expansion failed")


@router.get("/subgraph", response_model=Subgraph)
async def subgraph(
    node_ids: str = Query(..., description="Comma-separated list of seed node ids"),
    hops: int = Query(1, ge=0, le=4),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Retrieve the induced subgraph around a set of seed nodes."""
    ids = [n.strip() for n in node_ids.split(",") if n.strip()]
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="node_ids must contain at least one id")
    if len(ids) > 50:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="node_ids supports at most 50 ids")

    try:
        return await graph_search_engine.subgraph(organization_id, ids, hops=hops)
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")
    except Exception as e:
        logger.error("Subgraph retrieval failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Subgraph retrieval failed")


@router.get("/dependencies")
async def dependency_traversal(
    node_id: str = Query(...),
    max_hops: int = Query(5, ge=1, le=10),
    reverse: bool = Query(False, description="If true, find what depends on this node instead of what it depends on"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Follow DEPENDS_ON edges from a node to surface its dependency chain."""
    try:
        nodes = await graph_search_engine.dependency_traversal(organization_id, node_id, max_hops=max_hops, reverse=reverse)
        return {"node_id": node_id, "reverse": reverse, "dependencies": nodes, "total": len(nodes)}
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")
    except Exception as e:
        logger.error("Dependency traversal failed", organization_id=organization_id, error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Dependency traversal failed")


@router.get("/stats")
async def graph_stats(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    organization_id: str = Depends(require_organization),
):
    """Summary node/relationship counts, used by the Knowledge Graph Explorer dashboard."""
    try:
        return await graph_search_engine.graph_stats(organization_id)
    except GraphConnectionError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Knowledge graph database is unavailable")
