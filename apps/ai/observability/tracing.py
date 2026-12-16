"""OpenTelemetry tracing bootstrap for the Python AI service (Phase 6).

Disabled unless ``OTEL_ENABLED=true``, and written so a missing OpenTelemetry
install degrades to a no-op rather than breaking startup. That matters because
the tracing SDK is an operational add-on: a botched telemetry dependency must
never take the document/search/chat APIs down with it.

Instrumented layers when enabled:
  * FastAPI/Starlette - inbound HTTP spans
  * httpx / requests   - outbound calls, including the SambaNova LLM API
  * SQLAlchemy         - Postgres queries
  * Redis              - cache and Celery broker traffic
  * Celery             - task spans linked to the enqueueing request

Neo4j has no official instrumentation package; its calls appear inside the
enclosing request span rather than as separate database spans.
"""
from __future__ import annotations

import os
from typing import Any

_initialised = False


def init_tracing(app: Any = None) -> bool:
    """Initialise tracing. Returns True when tracing was actually enabled.

    ``app`` is the FastAPI instance; pass ``None`` from the Celery worker, which
    has no ASGI app to instrument.
    """
    global _initialised

    if os.getenv("OTEL_ENABLED", "false").lower() != "true" or _initialised:
        return False

    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    except ImportError:
        # Telemetry is optional tooling; never fail the service for it.
        print("[otel] OTEL_ENABLED=true but the OpenTelemetry SDK is not installed; tracing disabled")
        return False

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318").rstrip("/")
    traces_endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", f"{endpoint}/v1/traces")

    resource = Resource.create(
        {
            "service.name": os.getenv("OTEL_SERVICE_NAME", "ekos-ai"),
            "service.version": os.getenv("APP_VERSION", "1.0.0"),
            "service.namespace": "ekos",
            "service.instance.id": os.getenv("HOSTNAME", "local"),
            "deployment.environment.name": os.getenv("APP_ENV", "development"),
            "ekos.process.role": os.getenv("PROCESS_ROLE", "ai"),
        }
    )

    provider = TracerProvider(resource=resource)
    # Batching is required here: LLM-heavy requests produce bursts of spans and a
    # simple exporter would add a synchronous network hop per span.
    provider.add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(endpoint=traces_endpoint),
            max_queue_size=int(os.getenv("OTEL_BSP_MAX_QUEUE_SIZE", "2048")),
            schedule_delay_millis=int(os.getenv("OTEL_BSP_SCHEDULE_DELAY", "5000")),
        )
    )
    trace.set_tracer_provider(provider)

    _instrument_libraries(app)

    _initialised = True
    print(f"[otel] tracing enabled, exporting to {traces_endpoint}")
    return True


def _instrument_libraries(app: Any) -> None:
    """Attach available auto-instrumentations, skipping any that are absent."""
    if app is not None:
        try:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

            FastAPIInstrumentor.instrument_app(
                app,
                # Probe and scrape traffic would otherwise be the bulk of all traces.
                excluded_urls="/health,/health/.*,/metrics",
            )
        except ImportError:
            pass

    for module_path, class_name in (
        ("opentelemetry.instrumentation.httpx", "HTTPXClientInstrumentor"),
        ("opentelemetry.instrumentation.requests", "RequestsInstrumentor"),
        ("opentelemetry.instrumentation.sqlalchemy", "SQLAlchemyInstrumentor"),
        ("opentelemetry.instrumentation.redis", "RedisInstrumentor"),
        ("opentelemetry.instrumentation.celery", "CeleryInstrumentor"),
    ):
        try:
            module = __import__(module_path, fromlist=[class_name])
            getattr(module, class_name)().instrument()
        except Exception:  # noqa: BLE001 - optional instrumentation, never fatal
            continue
