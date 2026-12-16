"""Phase 6 observability package for the Python AI service.

Purely additive: exposes Prometheus metrics, richer probes and OpenTelemetry
tracing without touching the Phase 2/3/4 pipelines.
"""
from observability.metrics import (
    PrometheusMiddleware,
    metrics_router,
    registry,
    record_llm_call,
    record_pipeline_stage,
    record_vector_operation,
)
from observability.tracing import init_tracing

__all__ = [
    "PrometheusMiddleware",
    "metrics_router",
    "registry",
    "record_llm_call",
    "record_pipeline_stage",
    "record_vector_operation",
    "init_tracing",
]
