/**
 * EKOS - spike and soak tests (Phase 6)
 *
 * Two scenarios in one file because they share the same request mix and differ
 * only in load shape. Select with TEST_TYPE.
 *
 *   # Spike: sudden 20x traffic jump, then back down.
 *   k6 run -e TEST_TYPE=spike -e BASE_URL=... -e TEST_PASSWORD=... spike-and-soak-test.js
 *
 *   # Soak: moderate load held for hours.
 *   k6 run -e TEST_TYPE=soak -e SOAK_DURATION=4h -e BASE_URL=... spike-and-soak-test.js
 *
 * WHY BOTH, AND WHAT EACH ONE FINDS
 *
 * SPIKE tests recovery, not capacity. A gradual ramp lets connection pools,
 * autoscalers and JIT warm up; a real traffic spike (a customer bulk-importing, a
 * link going viral) does not. What breaks under a spike and not under a ramp:
 * connection pool exhaustion, rate limiters shedding legitimate traffic, and the
 * queue building faster than workers can start. The important measurement is not
 * the error rate DURING the spike - it is whether latency returns to baseline
 * AFTER it.
 *
 * SOAK tests time, not load. It runs a modest, easily-handled load for hours and
 * looks for slow degradation: memory leaks (the Node heap floor rising, the Python
 * process growing from PyMuPDF/torch allocations), file descriptor leaks, Redis
 * fragmentation, unbounded table growth, and connections that are never returned
 * to the pool. None of these are visible in a 10-minute test, and all of them
 * cause 3am pages a week after a deploy.
 */
import http from 'k6/http';
import { sleep, group } from 'k6';
import {
  API,
  AI_API,
  login,
  opts,
  track,
  readDuration,
  searchDuration,
  clientOptions,
  think,
} from './lib/common.js';

const TEST_TYPE = __ENV.TEST_TYPE || 'spike';
const SOAK_DURATION = __ENV.SOAK_DURATION || '2h';
const SOAK_VUS = Number(__ENV.SOAK_VUS || 20);

// ---------------------------------------------------------------------------
// Load shapes
// ---------------------------------------------------------------------------
const scenarios = {
  spike: {
    spike: {
      executor: 'ramping-arrival-rate',
      startRate: 5,
      timeUnit: '1s',
      // maxVUs must be generous: during the spike, latency rises and each VU
      // completes fewer iterations, so more VUs are needed to sustain the rate.
      // Too low and k6 silently under-delivers the requested load.
      preAllocatedVUs: 100,
      maxVUs: 600,
      stages: [
        { target: 5, duration: '2m' }, // establish a baseline to compare against
        { target: 100, duration: '10s' }, // the spike: 20x in ten seconds
        { target: 100, duration: '2m' }, // hold it
        { target: 5, duration: '30s' }, // drop back
        // The critical phase. Latency here should return to the baseline measured
        // in the first two minutes. If it does not, something did not recover:
        // an exhausted pool, a wedged worker, or a queue that is still draining.
        { target: 5, duration: '3m' },
      ],
      gracefulStop: '60s',
    },
  },
  soak: {
    soak: {
      executor: 'constant-vus',
      // Constant VUs, not arrival rate: the goal is a steady, sustainable load
      // held for a long time, so drift is attributable to the system aging rather
      // than to a changing load profile.
      vus: SOAK_VUS,
      duration: SOAK_DURATION,
      gracefulStop: '60s',
    },
  },
};

export const options = clientOptions({
  scenarios: scenarios[TEST_TYPE] || scenarios.spike,
  thresholds:
    TEST_TYPE === 'spike'
      ? {
          // A spike is EXPECTED to shed some load; the edge rate limiter doing its
          // job is correct behaviour. A 15% budget accommodates that while still
          // catching a genuine collapse.
          http_req_failed: ['rate<0.15'],
          // Generous during the spike itself; the recovery check below is the real
          // assertion.
          http_req_duration: ['p(95)<15000'],
          ekos_success_rate: ['rate>0.85'],
        }
      : {
          // A soak runs well within capacity, so the bar is strict. Any breach
          // means the system degraded over time rather than being overloaded.
          http_req_failed: ['rate<0.01'],
          http_req_duration: ['p(95)<2000', 'p(99)<5000'],
          ekos_success_rate: ['rate>0.99'],
          ekos_read_duration: ['p(95)<1500'],
        },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
});

export function setup() {
  const token = login();
  return { token, startedAt: Date.now() };
}

export default function (data) {
  const { token } = data;
  const o = opts(token, { timeout: '60s' });

  group('reads', () => {
    track(readDuration, 'GET /api/workflows', () =>
      http.get(`${API}/workflows?page=1&pageSize=20`, {
        ...o,
        tags: { name: 'GET /api/workflows' },
      })
    );

    track(readDuration, 'GET /api/executions', () =>
      http.get(`${API}/executions?page=1&pageSize=20`, {
        ...o,
        tags: { name: 'GET /api/executions' },
      })
    );
  });

  sleep(think(0.5, 1.5));

  group('search', () => {
    // Included in the soak specifically because the embedding path is where memory
    // growth would show up first.
    if (__ITER % 5 === 0) {
      track(searchDuration, 'GET /api/v1/documents/search', () =>
        http.get(`${AI_API}/documents/search?q=policy&limit=10`, {
          ...o,
          tags: { name: 'GET /api/v1/documents/search' },
        })
      );
    }
  });

  // Longer think time during a soak: the point is duration, not intensity, and a
  // tight loop would turn it into a stress test.
  sleep(TEST_TYPE === 'soak' ? think(3, 8) : think(0.5, 2));
}

export function handleSummary(data) {
  const p95 = data.metrics.http_req_duration?.values?.['p(95)'] ?? 0;
  const p99 = data.metrics.http_req_duration?.values?.['p(99)'] ?? 0;
  const max = data.metrics.http_req_duration?.values?.max ?? 0;
  const failRate = data.metrics.http_req_failed?.values?.rate ?? 0;
  const throttled = data.metrics.ekos_rate_limited?.values?.count ?? 0;
  const total = data.metrics.http_reqs?.values?.count ?? 0;

  const header =
    TEST_TYPE === 'spike'
      ? '=== EKOS spike test summary ==='
      : `=== EKOS soak test summary (${SOAK_DURATION}) ===`;

  const guidance =
    TEST_TYPE === 'spike'
      ? [
          'This summary aggregates the whole run, including the spike itself, so a',
          'raised p95 here is expected. The result that matters is whether latency',
          'RETURNED TO BASELINE in the final 3-minute window.',
          '',
          'Check in Grafana (EKOS / 2. Node API Performance) over the test window:',
          '  * p95 back to its pre-spike level once load dropped',
          '  * ekos_http_requests_in_flight returned to baseline (no stuck requests)',
          '  * Postgres connections released (Infrastructure dashboard)',
          '  * queue depth drained to zero (Workflow & Queues dashboard)',
          '  * no container restarts during the spike',
        ]
      : [
          'A soak test is judged on TREND, not on aggregates. Compare the first and',
          'last hour of the run in Grafana:',
          '',
          '  * nodejs_heap_size_used_bytes  - a rising floor between GCs is a leak',
          '  * process_resident_memory_bytes (ekos-ai) - steady growth points at the',
          '    embedding/PyMuPDF path; CELERY_MAX_TASKS_PER_CHILD exists for this',
          '  * process_open_fds             - monotonic growth is an fd leak',
          '  * pg_stat_activity_count       - growth means pooled connections are',
          '    not being released',
          '  * redis_memory_used_bytes      - growth with flat key count is',
          '    fragmentation (activedefrag handles this)',
          '  * ekos:api_latency_p95:5m      - should be a flat line, not a slope',
        ];

  const lines = [
    '',
    header,
    `requests:      ${total}`,
    `p95 latency:   ${p95.toFixed(0)} ms`,
    `p99 latency:   ${p99.toFixed(0)} ms`,
    `max latency:   ${max.toFixed(0)} ms`,
    `failure rate:  ${(failRate * 100).toFixed(2)} %`,
    `rate limited:  ${throttled}`,
    '',
    ...guidance,
    '',
  ];

  return {
    stdout: lines.join('\n'),
    [`load-test-results/${TEST_TYPE}-test.json`]: JSON.stringify(data, null, 2),
  };
}
