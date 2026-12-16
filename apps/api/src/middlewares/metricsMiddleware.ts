/**
 * HTTP metrics middleware (Phase 6).
 *
 * Records latency, throughput, concurrency and payload sizes for every request.
 * Registered before the route table but after body parsing, so `req.route` is
 * available by the time the response finishes.
 */
import type { Request, Response, NextFunction } from 'express';
import {
  httpRequestDuration,
  httpRequestSizeBytes,
  httpRequestsInFlight,
  httpRequestsTotal,
  httpResponseSizeBytes,
} from '@/observability/metrics';

/**
 * Paths that must not appear in the metrics themselves. Scraping /metrics every
 * 15s would otherwise dominate the request counters and make error-rate ratios
 * misleading.
 */
const EXCLUDED_PATHS = new Set(['/metrics', '/health', '/health/live', '/health/ready', '/health/queue']);

/** Path segments that are identifiers rather than route names. */
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const CUID_RE = /^c[a-z0-9]{20,}$/i;
const LONG_HEX_RE = /^[0-9a-f]{16,}$/i;
const NUMERIC_RE = /^\d+$/;

/**
 * Hard cap on the number of distinct sanitised labels retained.
 *
 * Sanitisation bounds cardinality in the normal case, but a determined scanner
 * probing `/api/aaa`, `/api/aab`, ... produces segments that look like route
 * names and survive sanitisation. Once this many distinct labels have been seen,
 * everything new collapses to `other` - the label set stops growing regardless of
 * what arrives.
 */
const MAX_SANITISED_ROUTES = 200;
const seenRoutes = new Set<string>();

/**
 * Collapse identifier-looking segments so `/api/workflows/<uuid>/trigger` becomes
 * `/api/workflows/:id/trigger`.
 */
function sanitisePath(path: string): string {
  const segments = path.split('/').filter(Boolean);
  if (segments.length === 0) return '/';

  // Truncate pathologically deep paths rather than labelling them verbatim.
  const bounded = segments.slice(0, 6);

  const normalised = bounded.map((segment) => {
    if (UUID_RE.test(segment) || CUID_RE.test(segment) || LONG_HEX_RE.test(segment)) return ':id';
    if (NUMERIC_RE.test(segment)) return ':n';
    // Anything unusually long or containing characters a route name would not
    // have is treated as data, not structure.
    if (segment.length > 40 || /[^\w.~-]/.test(segment)) return ':val';
    return segment.toLowerCase();
  });

  return `/${normalised.join('/')}`;
}

/**
 * Resolve a bounded label for the request path.
 *
 * Express exposes the matched pattern on `req.route.path`, but only relative to
 * the router that matched, so `req.baseUrl` has to be prepended to rebuild
 * `/api/workflows/:id`.
 *
 * When nothing matched, the raw path must NOT become the label: an
 * unauthenticated scanner hitting thousands of random URLs would create one time
 * series per URL and exhaust Prometheus's memory. But collapsing every unmatched
 * request to a single bucket loses real signal, because `req.route` is also unset
 * whenever middleware short-circuits BEFORE routing - which is every 401 from the
 * auth middleware, i.e. a large share of production traffic. So unmatched paths
 * are sanitised into a route-shaped template and capped in number instead.
 */
function resolveRouteLabel(req: Request): string {
  const route = (req as Request & { route?: { path?: string } }).route;

  if (route?.path) {
    const base = req.baseUrl || '';
    const path = route.path === '/' ? '' : route.path;
    return `${base}${path}` || '/';
  }

  // Known static, low-cardinality paths are safe to keep verbatim.
  if (EXCLUDED_PATHS.has(req.path)) {
    return req.path;
  }

  const sanitised = sanitisePath(req.path);

  if (seenRoutes.has(sanitised)) return sanitised;
  if (seenRoutes.size < MAX_SANITISED_ROUTES) {
    seenRoutes.add(sanitised);
    return sanitised;
  }
  return 'other';
}

function statusClass(statusCode: number): string {
  return `${Math.floor(statusCode / 100)}xx`;
}

export function metricsMiddleware(req: Request, res: Response, next: NextFunction): void {
  if (EXCLUDED_PATHS.has(req.path)) {
    next();
    return;
  }

  const method = req.method;
  const startedAt = process.hrtime.bigint();

  httpRequestsInFlight.inc({ method });

  const requestBytes = Number(req.get('content-length') || 0);

  // `finish` fires once the last byte is flushed to the socket; `close` covers
  // clients that disconnect mid-response, which would otherwise leak the
  // in-flight gauge upward forever.
  let settled = false;
  const record = () => {
    if (settled) return;
    settled = true;

    httpRequestsInFlight.dec({ method });

    const durationSeconds = Number(process.hrtime.bigint() - startedAt) / 1e9;
    const route = resolveRouteLabel(req);
    const labels = {
      method,
      route,
      status_code: String(res.statusCode),
      status_class: statusClass(res.statusCode),
    };

    httpRequestDuration.observe(labels, durationSeconds);
    httpRequestsTotal.inc(labels);

    if (requestBytes > 0) {
      httpRequestSizeBytes.observe({ method, route }, requestBytes);
    }

    const responseBytes = Number(res.get('content-length') || 0);
    if (responseBytes > 0) {
      httpResponseSizeBytes.observe({ method, route }, responseBytes);
    }
  };

  res.on('finish', record);
  res.on('close', record);

  next();
}
