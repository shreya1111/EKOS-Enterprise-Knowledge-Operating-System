"""Liveness / readiness probes for the Python AI service (Phase 6).

Dependency classification, and why it matters for availability:

  ``postgres``  CRITICAL - document metadata, chunks and chat history all live
                here. Without it the service cannot answer anything useful.
  ``redis``     CRITICAL - Celery broker and cache. Ingestion stops without it.
  ``neo4j``     DEGRADED - Phase 4 only. ``api/main.py`` already treats Neo4j as
                non-fatal at startup, so readiness matches that contract instead
                of contradicting it.
  ``chromadb``  DEGRADED - runs embedded/persistent, so it fails as a local disk
                problem rather than a network one.
  ``llm``       DEGRADED and *not probed live* - see ``_llm_status`` below.
"""
from __future__ import annotations

import asyncio
import os
import time
from typing import Any, Dict

from observability.metrics import dependency_check_duration, dependency_up

PROBE_TIMEOUT_SECONDS = float(os.getenv("HEALTH_PROBE_TIMEOUT_SECONDS", "3"))

_started_at = time.time()


def liveness() -> Dict[str, Any]:
    """Process-local liveness answer."""
    return {
        "status": "ok",
        "service": os.getenv("OTEL_SERVICE_NAME", "ekos-ai"),
        "role": os.getenv("PROCESS_ROLE", "ai"),
        "pid": os.getpid(),
        "uptime_seconds": round(time.time() - _started_at, 1),
    }


async def _probe(name: str, coro_factory) -> Dict[str, Any]:
    """Run one dependency probe under a timeout, recording the outcome."""
    started = time.perf_counter()
    try:
        await asyncio.wait_for(coro_factory(), timeout=PROBE_TIMEOUT_SECONDS)
        elapsed = time.perf_counter() - started
        dependency_up.labels(dependency=name).set(1)
        dependency_check_duration.labels(dependency=name).observe(elapsed)
        return {"status": "healthy", "latency_ms": round(elapsed * 1000, 2)}
    except Exception as exc:  # noqa: BLE001 - a probe reports, it never raises
        elapsed = time.perf_counter() - started
        dependency_up.labels(dependency=name).set(0)
        dependency_check_duration.labels(dependency=name).observe(elapsed)
        return {
            "status": "unhealthy",
            "latency_ms": round(elapsed * 1000, 2),
            "error": f"{type(exc).__name__}: {exc}",
        }


async def _check_postgres() -> None:
    from sqlalchemy import text

    from models import engine

    # SQLAlchemy's sync engine would block the event loop, so the connect+SELECT
    # runs on a worker thread. `SELECT 1` proves the pool can hand out a live
    # connection without depending on any application table.
    def _run() -> None:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

    await asyncio.to_thread(_run)


async def _check_redis() -> None:
    import redis

    from utils import settings

    def _run() -> None:
        client = redis.from_url(settings.redis_url, socket_connect_timeout=PROBE_TIMEOUT_SECONDS)
        try:
            client.ping()
        finally:
            client.close()

    await asyncio.to_thread(_run)


async def _check_neo4j() -> None:
    from graph.connection import neo4j_connection

    if not await neo4j_connection.health_check():
        raise RuntimeError("Neo4j health check returned false")


async def _check_chromadb() -> None:
    """Probe the configured Chroma server or the local persistence directory."""
    from utils import settings

    if settings.chroma_host != "localhost" or settings.chroma_port != 8001:
        from ingestion.vectordb.chroma_client import chroma_client
        await asyncio.to_thread(chroma_client.client.heartbeat)
        return
    persist_dir = getattr(settings, "chroma_persist_directory", "./storage/chromadb")

    def _run() -> None:
        os.makedirs(persist_dir, exist_ok=True)
        probe_file = os.path.join(persist_dir, ".health_probe")
        with open(probe_file, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe_file)

    await asyncio.to_thread(_run)


def _llm_status() -> Dict[str, Any]:
    """Report LLM configuration without calling the provider.

    A live completion on every readiness poll would burn tokens, add seconds of
    latency to the probe, and - given SambaNova's rate limits - eventually cause
    a 429 that makes a healthy service look unready. Actual provider health is
    tracked from real traffic via ``ekos_ai_llm_requests_total{outcome="error"}``,
    which is both cheaper and more representative.
    """
    from utils import settings

    provider = getattr(settings, "llm_provider", os.getenv("LLM_PROVIDER", "sambanova"))
    api_key = getattr(settings, "sambanova_api_key", os.getenv("SAMBANOVA_API_KEY", "")) or ""

    configured = bool(api_key.strip()) and not api_key.strip().startswith("CHANGE_ME")
    dependency_up.labels(dependency="llm_config").set(1 if configured else 0)

    return {
        "status": "healthy" if configured else "unhealthy",
        "provider": provider,
        "configured": configured,
        "note": "configuration only, no live request" if configured else "Configure SAMBANOVA_API_KEY and restart the AI service",
    }


async def readiness() -> Dict[str, Any]:
    """Aggregate readiness report.

    Probes run concurrently, so total latency is the slowest probe rather than
    the sum of all of them - readiness is polled every few seconds by both Docker
    and the load balancer.
    """
    postgres, redis_result, neo4j, chromadb = await asyncio.gather(
        _probe("postgres", _check_postgres),
        _probe("redis", _check_redis),
        _probe("neo4j", _check_neo4j),
        _probe("chromadb", _check_chromadb),
    )

    components = {
        "postgres": postgres,
        "redis": redis_result,
        "neo4j": neo4j,
        "chromadb": chromadb,
        "llm": _llm_status(),
    }

    critical_unhealthy = [
        name for name in ("postgres", "redis") if components[name]["status"] != "healthy"
    ]
    degraded = [
        name
        for name in ("neo4j", "chromadb", "llm")
        if components[name]["status"] != "healthy"
    ]

    if critical_unhealthy:
        status = "unhealthy"
    elif degraded:
        status = "degraded"
    else:
        status = "healthy"

    return {
        "status": status,
        "service": os.getenv("OTEL_SERVICE_NAME", "ekos-ai"),
        "role": os.getenv("PROCESS_ROLE", "ai"),
        "uptime_seconds": round(time.time() - _started_at, 1),
        "components": components,
        **({"degraded": degraded} if degraded else {}),
    }
