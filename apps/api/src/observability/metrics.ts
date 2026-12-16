/**
 * Prometheus metrics registry for the Node API (Phase 6).
 *
 * Scope note: this module is deliberately *observational only*. It records what
 * already happens (HTTP requests, queue depth, dependency health) and never
 * changes Phase 1-5 behaviour. Business metrics that require domain knowledge
 * (approval SLAs, workflow success rates) are already computed by
 * `analyticsService` and are exposed here by sampling that same data, not by
 * instrumenting the services themselves.
 *
 * Cardinality discipline: label values are bounded. Route labels come from the
 * matched Express route pattern (`/api/workflows/:id`), never the raw URL, so a
 * scan of `/api/workflows/<uuid>` cannot create unbounded time series.
 */
import {
  Registry,
  collectDefaultMetrics,
  Counter,
  Gauge,
  Histogram,
  type Metric,
} from 'prom-client';

export const registry = new Registry();

const SERVICE_NAME = process.env.OTEL_SERVICE_NAME || 'ekos-api';
const SERVICE_VERSION = process.env.APP_VERSION || '1.0.0';
const INSTANCE_ROLE = process.env.PROCESS_ROLE || 'api';

registry.setDefaultLabels({
  service: SERVICE_NAME,
  role: INSTANCE_ROLE,
  version: SERVICE_VERSION,
});

/**
 * Node/V8 runtime metrics: process_cpu_seconds_total, process_resident_memory_bytes,
 * nodejs_eventloop_lag_seconds, nodejs_heap_size_used_bytes, GC histograms, fd count.
 * These back the CPU/memory/disk panels and the event-loop saturation alert.
 */
collectDefaultMetrics({
  register: registry,
  // Event-loop lag is sampled over this window; 5s keeps overhead negligible
  // while still catching sustained blocking.
  eventLoopMonitoringPrecision: 50,
});

// ---------------------------------------------------------------------------
// Build / deployment info
//
// A gauge fixed at 1 whose labels carry the version. Grafana annotations and
// "what changed?" queries join on this during incident review.
// ---------------------------------------------------------------------------
export const buildInfo = new Gauge({
  name: 'ekos_build_info',
  help: 'Build and runtime metadata for this process (always 1).',
  labelNames: ['version', 'node_version', 'commit', 'environment', 'role'] as const,
  registers: [registry],
});

buildInfo.set(
  {
    version: SERVICE_VERSION,
    node_version: process.versions.node,
    commit: process.env.GIT_COMMIT || 'unknown',
    environment: process.env.NODE_ENV || 'development',
    role: INSTANCE_ROLE,
  },
  1
);

// ---------------------------------------------------------------------------
// HTTP server metrics
// ---------------------------------------------------------------------------

/**
 * Buckets are chosen around this API's actual latency profile rather than the
 * prom-client defaults: auth/CRUD calls land in the 5-100ms range, analytics
 * aggregations in the 100ms-1s range, and report generation or proxied AI calls
 * can reach tens of seconds. Uniform default buckets would put nearly every
 * request in the first bucket and make p95 meaningless.
 */
const HTTP_DURATION_BUCKETS = [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30];

export const httpRequestDuration = new Histogram({
  name: 'ekos_http_request_duration_seconds',
  help: 'HTTP request latency in seconds, by method, matched route and status class.',
  labelNames: ['method', 'route', 'status_code', 'status_class'] as const,
  buckets: HTTP_DURATION_BUCKETS,
  registers: [registry],
});

export const httpRequestsTotal = new Counter({
  name: 'ekos_http_requests_total',
  help: 'Total HTTP requests handled, by method, matched route and status class.',
  labelNames: ['method', 'route', 'status_code', 'status_class'] as const,
  registers: [registry],
});

export const httpRequestsInFlight = new Gauge({
  name: 'ekos_http_requests_in_flight',
  help: 'Number of HTTP requests currently being processed.',
  labelNames: ['method'] as const,
  registers: [registry],
});

export const httpRequestSizeBytes = new Histogram({
  name: 'ekos_http_request_size_bytes',
  help: 'Size of request bodies in bytes.',
  labelNames: ['method', 'route'] as const,
  buckets: [512, 4096, 65536, 524288, 5242880, 10485760, 52428800],
  registers: [registry],
});

export const httpResponseSizeBytes = new Histogram({
  name: 'ekos_http_response_size_bytes',
  help: 'Size of response bodies in bytes.',
  labelNames: ['method', 'route'] as const,
  buckets: [512, 4096, 65536, 524288, 5242880, 52428800],
  registers: [registry],
});

// ---------------------------------------------------------------------------
// Dependency health
//
// One gauge per upstream, 1 = reachable. The alert rules fire on `== 0 for 1m`
// rather than on a single failed probe so a transient blip stays quiet.
// ---------------------------------------------------------------------------
export const dependencyUp = new Gauge({
  name: 'ekos_dependency_up',
  help: 'Reachability of a downstream dependency (1 = up, 0 = down).',
  labelNames: ['dependency'] as const,
  registers: [registry],
});

export const dependencyCheckDuration = new Histogram({
  name: 'ekos_dependency_check_duration_seconds',
  help: 'Latency of dependency health probes.',
  labelNames: ['dependency'] as const,
  buckets: [0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1, 5],
  registers: [registry],
});

// ---------------------------------------------------------------------------
// BullMQ queue metrics (Phase 5 queues: workflow-execution, notification-dispatch,
// report-generation). Populated by the collector in queueMetrics.ts.
// ---------------------------------------------------------------------------
export const queueJobs = new Gauge({
  name: 'ekos_queue_jobs',
  help: 'Jobs in a BullMQ queue by state.',
  labelNames: ['queue', 'state'] as const,
  registers: [registry],
});

export const queueOldestWaitingJobAge = new Gauge({
  name: 'ekos_queue_oldest_waiting_job_age_seconds',
  help: 'Age of the oldest waiting job. The primary queue-latency SLI: depth alone cannot distinguish a fast-draining spike from a stalled worker.',
  labelNames: ['queue'] as const,
  registers: [registry],
});

export const queueWorkersActive = new Gauge({
  name: 'ekos_queue_workers_active',
  help: 'Number of worker processes currently registered against a queue.',
  labelNames: ['queue'] as const,
  registers: [registry],
});

// ---------------------------------------------------------------------------
// AI service client metrics (Phase 6 view of the Phase 3/4 HTTP boundary).
//
// Instrumented at the HTTP client layer so LLM/graph failures are attributable
// without reaching into the Python service.
// ---------------------------------------------------------------------------
export const aiServiceRequestsTotal = new Counter({
  name: 'ekos_ai_service_requests_total',
  help: 'Requests issued to the Python AI service, by operation and outcome.',
  labelNames: ['operation', 'outcome'] as const,
  registers: [registry],
});

export const aiServiceRequestDuration = new Histogram({
  name: 'ekos_ai_service_request_duration_seconds',
  help: 'Latency of calls to the Python AI service.',
  labelNames: ['operation'] as const,
  buckets: [0.05, 0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120],
  registers: [registry],
});

// ---------------------------------------------------------------------------
// Scheduler leadership
//
// Exactly one process across the fleet should hold the cron lease. Alerting on
// `sum(ekos_scheduler_leader) != 1` catches both duplicate firing and a
// scheduler that has silently stopped.
// ---------------------------------------------------------------------------
export const schedulerLeader = new Gauge({
  name: 'ekos_scheduler_leader',
  help: 'Whether this process currently holds the cron scheduler lease (1 = leader).',
  registers: [registry],
});

schedulerLeader.set(0);

/** Serialised exposition text for the /metrics endpoint. */
export async function renderMetrics(): Promise<{ contentType: string; body: string }> {
  return {
    contentType: registry.contentType,
    body: await registry.metrics(),
  };
}

/** Test helper: clears recorded samples without discarding metric definitions. */
export function resetMetrics(): void {
  registry.resetMetrics();
}

/** Escape hatch for feature modules that want to register their own metrics. */
export function registerMetric(metric: Metric): void {
  registry.registerMetric(metric);
}
