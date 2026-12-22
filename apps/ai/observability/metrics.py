"""Prometheus metrics for the Python AI service (Phase 6).

Observation only: nothing here changes the behaviour of the Phase 2 ingestion
pipeline, the Phase 3 RAG pipeline or the Phase 4 graph/agent stack. HTTP
metrics come from an ASGI middleware; the domain helpers
(``record_llm_call`` and friends) are opt-in recorders that call sites may use
without any coupling back into this module.

Cardinality discipline
----------------------
The route label is the *path template* from the Starlette router
(``/api/v1/documents/{document_id}``), never the concrete path. Using the raw
path would create one time series per document id, which is the classic way to
run a Prometheus server out of memory.

Multiprocess note
-----------------
uvicorn runs with ``--workers 2`` in production, so each worker has its own
registry and reports its own numbers. That is intentional and correct: the
scrape target is the container, Prometheus records the union, and PromQL
aggregation (``sum by (job)``) recombines them. Setting
``PROMETHEUS_MULTIPROC_DIR`` would merge them into one exposition, but it
disables gauges and histograms that need per-process state, so it is not used.
"""
from __future__ import annotations

import os
import platform
import time
from typing import Callable

from fastapi import APIRouter, Response
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.routing import Match

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "ekos-ai")
SERVICE_VERSION = os.getenv("APP_VERSION", "1.0.0")
PROCESS_ROLE = os.getenv("PROCESS_ROLE", "ai")

registry = CollectorRegistry()

# ---------------------------------------------------------------------------
# Build info
# ---------------------------------------------------------------------------
build_info = Gauge(
    "ekos_ai_build_info",
    "Build and runtime metadata for this process (always 1).",
    ["version", "python_version", "environment", "role"],
    registry=registry,
)

# ---------------------------------------------------------------------------
# HTTP metrics
#
# Buckets span three orders of magnitude on purpose: a chunk lookup is single
# digit milliseconds, a hybrid search a few hundred, and an agent run can take
# minutes. Default buckets top out at 10s and would collapse every agent request
# into +Inf, making p95 unusable for exactly the endpoints that matter most.
# ---------------------------------------------------------------------------
HTTP_BUCKETS = (0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0)

http_request_duration = Histogram(
    "ekos_ai_http_request_duration_seconds",
    "HTTP request latency in seconds.",
    ["method", "route", "status_class"],
    buckets=HTTP_BUCKETS,
    registry=registry,
)

http_requests_total = Counter(
    "ekos_ai_http_requests_total",
    "Total HTTP requests handled.",
    ["method", "route", "status_code", "status_class"],
    registry=registry,
)

http_requests_in_flight = Gauge(
    "ekos_ai_http_requests_in_flight",
    "Requests currently being processed.",
    ["method"],
    registry=registry,
)

http_exceptions_total = Counter(
    "ekos_ai_http_exceptions_total",
    "Unhandled exceptions raised while handling a request.",
    ["method", "route", "exception"],
    registry=registry,
)

# ---------------------------------------------------------------------------
# LLM metrics (Phase 3 RAG + Phase 4 agents)
#
# The single most useful production signal for this service: LLM providers fail
# and rate limit far more often than anything running inside the cluster, and a
# 429 storm from SambaNova looks like an application outage unless it is
# measured separately.
# ---------------------------------------------------------------------------
llm_requests_total = Counter(
    "ekos_ai_llm_requests_total",
    "LLM API calls by provider, model and outcome.",
    ["provider", "model", "outcome"],
    registry=registry,
)

llm_request_duration = Histogram(
    "ekos_ai_llm_request_duration_seconds",
    "LLM API call latency.",
    ["provider", "model"],
    buckets=(0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 40.0, 60.0, 120.0, 300.0),
    registry=registry,
)

llm_tokens_total = Counter(
    "ekos_ai_llm_tokens_total",
    "Tokens consumed, split by direction. Drives cost dashboards and budget alerts.",
    ["provider", "model", "direction"],
    registry=registry,
)

# ---------------------------------------------------------------------------
# Pipeline / vector store / graph metrics
# ---------------------------------------------------------------------------
pipeline_stage_duration = Histogram(
    "ekos_ai_pipeline_stage_duration_seconds",
    "Duration of a named pipeline stage (retrieval, rerank, compression, generation, ...).",
    ["pipeline", "stage", "outcome"],
    buckets=(0.005, 0.025, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
    registry=registry,
)

vector_operations_total = Counter(
    "ekos_ai_vector_operations_total",
    "ChromaDB operations by kind and outcome.",
    ["operation", "outcome"],
    registry=registry,
)

vector_operation_duration = Histogram(
    "ekos_ai_vector_operation_duration_seconds",
    "ChromaDB operation latency.",
    ["operation"],
    buckets=(0.005, 0.025, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    registry=registry,
)

dependency_up = Gauge(
    "ekos_ai_dependency_up",
    "Reachability of a downstream dependency (1 = up, 0 = down).",
    ["dependency"],
    registry=registry,
)

dependency_check_duration = Histogram(
    "ekos_ai_dependency_check_duration_seconds",
    "Latency of dependency health probes.",
    ["dependency"],
    buckets=(0.001, 0.005, 0.025, 0.1, 0.5, 1.0, 5.0),
    registry=registry,
)

celery_tasks_total = Counter(
    "ekos_ai_celery_tasks_total",
    "Celery task completions by task name and outcome.",
    ["task", "outcome"],
    registry=registry,
)


def _status_class(status_code: int) -> str:
    return f"{status_code // 100}xx"


def _route_template(request: Request) -> str:
    """Resolve the low-cardinality route label.

    Starlette does not expose the matched route on the request until the
    endpoint runs, so the router is asked directly. Unmatched paths collapse to
    ``unmatched`` rather than being labelled with the raw URL - otherwise a
    scanner probing random paths would mint a new time series per request.
    """
    for route in request.app.routes:
        match, _ = route.matches(request.scope)
        if match == Match.FULL:
            return getattr(route, "path", request.url.path)
    return "unmatched"


# Probes and scrapes are excluded so they cannot dominate the request counters
# and skew error-rate ratios.
_EXCLUDED_PATHS = {
    "/metrics",
    "/health",
    "/health/live",
    "/health/ready",
    "/health/db",
    "/health/redis",
    "/health/graph",
}


class PrometheusMiddleware(BaseHTTPMiddleware):
    """ASGI middleware recording latency, throughput and error counts."""

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path
        if path in _EXCLUDED_PATHS:
            return await call_next(request)

        method = request.method
        http_requests_in_flight.labels(method=method).inc()
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001 - re-raised immediately below
            route = _route_template(request)
            http_exceptions_total.labels(
                method=method, route=route, exception=type(exc).__name__
            ).inc()
            # A raised exception still becomes a 500 downstream, so it must be
            # counted in the same series the SLO is computed from.
            http_requests_total.labels(
                method=method, route=route, status_code="500", status_class="5xx"
            ).inc()
            http_request_duration.labels(
                method=method, route=route, status_class="5xx"
            ).observe(time.perf_counter() - started)
            raise
        finally:
            http_requests_in_flight.labels(method=method).dec()

        route = _route_template(request)
        status_class = _status_class(response.status_code)
        http_request_duration.labels(
            method=method, route=route, status_class=status_class
        ).observe(time.perf_counter() - started)
        http_requests_total.labels(
            method=method,
            route=route,
            status_code=str(response.status_code),
            status_class=status_class,
        ).inc()
        return response


# ---------------------------------------------------------------------------
# Opt-in recorders for domain call sites
# ---------------------------------------------------------------------------
def record_llm_call(
    provider: str,
    model: str,
    duration_seconds: float,
    outcome: str = "success",
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> None:
    """Record one LLM API call. Safe to call from any thread or task."""
    llm_requests_total.labels(provider=provider, model=model, outcome=outcome).inc()
    llm_request_duration.labels(provider=provider, model=model).observe(duration_seconds)
    if prompt_tokens:
        llm_tokens_total.labels(provider=provider, model=model, direction="prompt").inc(prompt_tokens)
    if completion_tokens:
        llm_tokens_total.labels(provider=provider, model=model, direction="completion").inc(completion_tokens)


def record_pipeline_stage(pipeline: str, stage: str, duration_seconds: float, outcome: str = "success") -> None:
    """Record the duration of a named pipeline stage."""
    pipeline_stage_duration.labels(pipeline=pipeline, stage=stage, outcome=outcome).observe(duration_seconds)


def record_vector_operation(operation: str, duration_seconds: float, outcome: str = "success") -> None:
    """Record a ChromaDB operation."""
    vector_operations_total.labels(operation=operation, outcome=outcome).inc()
    vector_operation_duration.labels(operation=operation).observe(duration_seconds)


def record_celery_task(task: str, outcome: str) -> None:
    """Record a Celery task completion."""
    celery_tasks_total.labels(task=task, outcome=outcome).inc()


# ---------------------------------------------------------------------------
# Scrape endpoint
# ---------------------------------------------------------------------------
metrics_router = APIRouter(tags=["observability"])


@metrics_router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    """Prometheus exposition endpoint.

    Access control is enforced at the edge
    (infrastructure/nginx/templates/snippets/internal-only.conf) rather than
    here, so scraping works over the container network without embedding
    credentials in the Prometheus config.
    """
    return Response(content=generate_latest(registry), media_type=CONTENT_TYPE_LATEST)


build_info.labels(
    version=SERVICE_VERSION,
    python_version=platform.python_version(),
    environment=os.getenv("APP_ENV", os.getenv("ENVIRONMENT", "development")),
    role=PROCESS_ROLE,
).set(1)
