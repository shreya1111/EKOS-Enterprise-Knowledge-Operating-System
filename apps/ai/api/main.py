"""FastAPI application entry point."""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import time

from utils import settings, logger
from models import init_db
from graph.connection import init_graph_db, close_graph_db, GraphConnectionError
# Phase 6: observability (additive only - no pipeline behaviour changes)
from observability import PrometheusMiddleware, metrics_router, init_tracing
from observability.probes import liveness, readiness


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("Starting EKOS Document Intelligence API", version=settings.app_version)
    
    # Initialize database
    if settings.environment.lower() != "production":
        init_db()
    logger.info("Database initialized")
    
    # Initialize ChromaDB connection
    # chromadb_client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    # app.state.chromadb = chromadb_client

    # Phase 4: Initialize Neo4j knowledge graph connection + schema. Non-fatal
    # if Neo4j is unreachable at startup -- graph/agent endpoints will return
    # 503 individually rather than taking down the whole API (Phase 1-3
    # document/search/chat functionality must keep working independently).
    try:
        await init_graph_db()
    except GraphConnectionError as e:
        logger.error("Neo4j unavailable at startup; graph/agent endpoints will be degraded", error=str(e))

    yield
    
    # Shutdown
    logger.info("Shutting down EKOS Document Intelligence API")
    await close_graph_db()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Enterprise Document Intelligence Pipeline",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Phase 6: Prometheus HTTP metrics.
#
# Registered after CORS so it wraps it: Starlette applies middleware in reverse
# registration order, meaning this one sees the final response (including CORS
# preflight rejections) and its latency measurement covers the whole stack.
app.add_middleware(PrometheusMiddleware)

# Phase 6: OpenTelemetry. No-op unless OTEL_ENABLED=true.
init_tracing(app)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests."""
    start_time = time.time()
    
    response = await call_next(request)
    
    duration = time.time() - start_time
    logger.info(
        "Request completed",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration=f"{duration:.3f}s"
    )
    
    if settings.environment.lower() == "production" and response.status_code >= 500:
        return JSONResponse(status_code=response.status_code, content={"detail": "Service unavailable"})
    return response


# Health check endpoints
@app.get("/health")
async def health_check():
    """Basic health check."""
    return {"status": "healthy", "service": "ekos-ai", "version": settings.app_version}


@app.get("/health/db")
async def health_check_db():
    """Database health check."""
    from models import engine
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "healthy", "component": "database"}
    except Exception as e:
        logger.error("Database health check failed", error=str(e))
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "component": "database"}
        )


@app.get("/health/redis")
async def health_check_redis():
    """Redis health check."""
    import redis
    try:
        r = redis.from_url(settings.redis_url)
        r.ping()
        return {"status": "healthy", "component": "redis"}
    except Exception as e:
        logger.error("Redis health check failed", error=str(e))
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "component": "redis"}
        )


@app.get("/health/graph")
async def health_check_graph():
    """Neo4j knowledge graph database health check (Phase 4)."""
    from graph.connection import neo4j_connection
    ok = await neo4j_connection.health_check()
    if ok:
        return {"status": "healthy", "component": "neo4j"}
    return JSONResponse(
        status_code=503,
        content={"status": "unhealthy", "component": "neo4j"}
    )


@app.get("/health/live")
async def health_live():
    """Liveness probe (Phase 6).

    Process-local by design: it touches no network dependency. A liveness probe
    that checks Postgres would restart every healthy replica during a database
    failover, escalating a partial outage into a complete one.
    """
    return liveness()


@app.get("/health/ready")
async def health_ready():
    """Readiness probe (Phase 6).

    Returns 503 while a hard dependency (Postgres) is unreachable so the load
    balancer stops sending traffic here. Neo4j and the LLM provider are reported
    but only mark the service `degraded`, matching the startup behaviour in
    `lifespan`: graph/agent endpoints fail individually while document, search
    and chat keep serving.
    """
    report = await readiness()
    if report["status"] == "unhealthy":
        return JSONResponse(status_code=503, content=report)
    return report


# Phase 6: Prometheus scrape endpoint (/metrics), restricted at the edge.
app.include_router(metrics_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "docs": "/docs",
        "health": "/health"
    }


# Import and include routers
#
# NOTE ON ORDERING: `search.router` declares GET /documents/search and
# GET /documents/similar under the shared /api/v1 prefix. `documents.router`
# (mounted at /api/v1/documents) declares a catch-all GET /{document_id}.
# Starlette matches routes in registration order, so `search.router` MUST be
# included before `documents.router`, otherwise "search"/"similar" would be
# incorrectly matched as a document_id path parameter and 404.
from api.routes import documents, chunks, embeddings, health, search, chat, graph, agents
app.include_router(search.router, prefix="/api/v1")
app.include_router(chat.router, prefix="/api/v1")
app.include_router(documents.router, prefix="/api/v1/documents")
app.include_router(chunks.router, prefix="/api/v1")
app.include_router(embeddings.router, prefix="/api/v1")
app.include_router(graph.router, prefix="/api/v1")
app.include_router(agents.router, prefix="/api/v1")
app.include_router(health.router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )
