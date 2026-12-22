/**
 * EKOS load testing - shared helpers (Phase 6)
 *
 * k6 is used rather than JMeter/Locust because the scripts are plain JavaScript
 * (no XML, no separate DSL), thresholds are declarative and machine-checkable, and
 * the output can be pushed straight into Prometheus so a load test appears on the
 * same dashboards as production traffic.
 */
import http from 'k6/http';
import { check, fail } from 'k6';
import { Trend, Counter, Rate } from 'k6/metrics';

// ---------------------------------------------------------------------------
// Configuration, all overridable from the environment so one script set covers
// local, staging and production-shaped runs.
// ---------------------------------------------------------------------------
export const BASE_URL = (__ENV.BASE_URL || 'http://localhost').replace(/\/$/, '');
export const API = `${BASE_URL}/api`;
export const AI_API = `${BASE_URL}/api/v1`;

export const TEST_EMAIL = __ENV.TEST_EMAIL || 'loadtest@ekos.local';
export const TEST_PASSWORD = __ENV.TEST_PASSWORD || '';
export const TEST_ORG_ID = __ENV.TEST_ORG_ID || '';

/**
 * Certificate verification is skipped only when explicitly requested, because a
 * load test against a bootstrap self-signed certificate is a legitimate scenario
 * and failing every request on TLS would obscure the actual results.
 */
export const INSECURE = __ENV.INSECURE_SKIP_TLS === 'true';

// ---------------------------------------------------------------------------
// Custom metrics
//
// Separate trends per functional area. A single aggregate p95 mixes a 10ms auth
// check with a 30s agent run and tells you nothing actionable.
// ---------------------------------------------------------------------------
export const authDuration = new Trend('ekos_auth_duration', true);
export const readDuration = new Trend('ekos_read_duration', true);
export const writeDuration = new Trend('ekos_write_duration', true);
export const searchDuration = new Trend('ekos_search_duration', true);
export const aiDuration = new Trend('ekos_ai_duration', true);
export const workflowDuration = new Trend('ekos_workflow_duration', true);

export const businessErrors = new Counter('ekos_business_errors');
export const rateLimited = new Counter('ekos_rate_limited');
export const authFailures = new Counter('ekos_auth_failures');
export const successRate = new Rate('ekos_success_rate');

/** Standard request options. */
export function opts(token, extra = {}) {
  return {
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(extra.headers || {}),
    },
    // `tags` become dimensions in the k6 summary and in the Prometheus output, so
    // a slow endpoint is identifiable without re-running the test.
    tags: extra.tags || {},
    timeout: extra.timeout || '60s',
  };
}

/**
 * Authenticate and return an access token.
 *
 * Called from `setup()` once per test run, not per iteration. Logging in on every
 * iteration would make the auth endpoint the bottleneck and would trip the edge's
 * deliberately strict auth rate limit (5r/m), producing 429s that look like
 * application failures.
 */
export function login(email = TEST_EMAIL, password = TEST_PASSWORD) {
  if (!password) {
    fail(
      'TEST_PASSWORD is not set. Create a dedicated load-test user and export ' +
        'TEST_EMAIL/TEST_PASSWORD. Never run load tests with a real user account.'
    );
  }

  const start = Date.now();
  const res = http.post(
    `${API}/auth/login`,
    JSON.stringify({ email, password }),
    opts(null, { tags: { name: 'POST /api/auth/login' } })
  );
  authDuration.add(Date.now() - start);

  const ok = check(res, {
    'login returned 200': (r) => r.status === 200,
    'login returned a token': (r) => {
      try {
        const body = r.json();
        return Boolean(body.data?.accessToken || body.accessToken || body.token);
      } catch {
        return false;
      }
    },
  });

  if (!ok) {
    authFailures.add(1);
    fail(`login failed: HTTP ${res.status} ${String(res.body).slice(0, 200)}`);
  }

  const body = res.json();
  return body.data?.accessToken || body.accessToken || body.token;
}

/**
 * Wrap a request with metric recording and consistent checks.
 *
 * 429 is counted separately and NOT treated as a failure. Rate limiting working
 * as configured is a correct response, and counting it as an error would make a
 * properly protected system look broken under load.
 */
export function track(trend, name, fn) {
  const start = Date.now();
  const res = fn();
  const elapsed = Date.now() - start;

  if (res.status === 429) {
    rateLimited.add(1);
    successRate.add(true, { name });
    return res;
  }

  trend.add(elapsed, { name });

  const ok = check(res, {
    [`${name} succeeded`]: (r) => r.status >= 200 && r.status < 400,
  });

  successRate.add(ok, { name });
  if (!ok) {
    businessErrors.add(1, { name, status: String(res.status) });
  }

  return res;
}

/**
 * Thresholds shared by the load-shaped scenarios.
 *
 * These are the SLOs the test enforces. They intentionally mirror the Prometheus
 * alert thresholds (p95 < 2s for the API, 5% error budget) so a load test failing
 * means production monitoring would also have alerted.
 */
export const baseThresholds = {
  // 'http_req_failed' counts non-2xx/3xx; 429s are legitimate so the budget is
  // not set to zero.
  http_req_failed: ['rate<0.05'],
  http_req_duration: ['p(95)<2000', 'p(99)<10000'],
  ekos_success_rate: ['rate>0.95'],
  ekos_auth_duration: ['p(95)<1000'],
  ekos_read_duration: ['p(95)<1000'],
  ekos_write_duration: ['p(95)<2000'],
  // Search runs hybrid retrieval plus reranking; a 1s target would be a fiction.
  ekos_search_duration: ['p(95)<5000'],
  // AI endpoints call an external LLM. The threshold guards against regression,
  // not against the provider's baseline latency.
  ekos_ai_duration: ['p(95)<30000'],
  ekos_auth_failures: ['count<1'],
};

/** Pseudo-random pause, so virtual users do not march in lockstep. */
export function think(minSeconds = 1, maxSeconds = 3) {
  const ms = (minSeconds + Math.random() * (maxSeconds - minSeconds)) * 1000;
  // k6's sleep takes seconds.
  return ms / 1000;
}

/** Deterministic-ish unique suffix for created entities. */
export function uid(prefix = 'lt') {
  return `${prefix}-${__VU}-${__ITER}-${Date.now().toString(36)}`;
}

/** Standard k6 client options applied via `export const options`. */
export function clientOptions(overrides = {}) {
  return {
    insecureSkipTLSVerify: INSECURE,
    // Reuse connections, matching real browser/SDK behaviour. Disabling it would
    // measure TLS handshake cost instead of application latency.
    noConnectionReuse: false,
    userAgent: 'k6-ekos-loadtest/1.0',
    ...overrides,
  };
}
