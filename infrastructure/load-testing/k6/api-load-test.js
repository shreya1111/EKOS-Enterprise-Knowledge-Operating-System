/**
 * EKOS - API load test (Phase 6)
 *
 * Exercises the Node API's normal read/write mix under a ramped load, to establish
 * the throughput the platform sustains while staying inside its latency SLO.
 *
 * Run:
 *   k6 run -e BASE_URL=https://staging.ekos.example.com \
 *          -e TEST_EMAIL=loadtest@ekos.local -e TEST_PASSWORD=... \
 *          infrastructure/load-testing/k6/api-load-test.js
 *
 * Docker:
 *   docker run --rm -i --network ekos-net \
 *     -e BASE_URL=http://api:4000 -e TEST_EMAIL=... -e TEST_PASSWORD=... \
 *     -v "$PWD/infrastructure/load-testing/k6:/scripts:ro" \
 *     grafana/k6 run /scripts/api-load-test.js
 *
 * Load shape: ramping-arrival-rate rather than a fixed VU count. Arrival rate
 * models what users actually do - they issue requests at some rate regardless of
 * how slow the system is. A fixed VU count does the opposite: as latency rises,
 * throughput falls, so the system is never pushed past its limit and the test
 * cannot find the breaking point.
 */
import http from 'k6/http';
import { sleep, group } from 'k6';
import {
  API,
  login,
  opts,
  track,
  readDuration,
  writeDuration,
  baseThresholds,
  clientOptions,
  think,
  uid,
} from './lib/common.js';

export const options = clientOptions({
  scenarios: {
    api_traffic: {
      executor: 'ramping-arrival-rate',
      startRate: 5,
      timeUnit: '1s',
      // Pre-allocate enough VUs for the target rate at the expected latency.
      // Under-allocating makes k6 report "insufficient VUs" instead of real
      // latency, which silently caps the test below the requested rate.
      preAllocatedVUs: 50,
      maxVUs: 300,
      stages: [
        { target: 10, duration: '1m' }, // warm up: JIT, pools, caches
        { target: 50, duration: '2m' }, // expected steady-state load
        { target: 100, duration: '3m' }, // peak
        { target: 150, duration: '2m' }, // above peak: find the knee
        { target: 10, duration: '1m' }, // ramp down: check recovery
      ],
      gracefulStop: '30s',
    },
  },
  thresholds: {
    ...baseThresholds,
    // Per-endpoint budgets, so a regression is attributable rather than just
    // "the API got slower".
    'ekos_read_duration{name:GET /api/workflows}': ['p(95)<1500'],
    'ekos_read_duration{name:GET /api/analytics/overview}': ['p(95)<3000'],
    'ekos_write_duration{name:POST /api/workflows}': ['p(95)<2500'],
  },
  // Fail the run early if things are clearly broken, instead of burning 9 minutes
  // producing a red report.
  // (k6 aborts as soon as a threshold with abortOnFail is breached.)
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
});

export function setup() {
  // One login for the whole run. See the note in lib/common.js: logging in per
  // iteration would saturate the deliberately strict auth rate limit and measure
  // the limiter instead of the API.
  const token = login();
  return { token };
}

export default function (data) {
  const { token } = data;
  const o = opts(token);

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

    track(readDuration, 'GET /api/notifications', () =>
      http.get(`${API}/notifications?page=1&pageSize=20`, {
        ...o,
        tags: { name: 'GET /api/notifications' },
      })
    );

    track(readDuration, 'GET /api/approvals', () =>
      http.get(`${API}/approvals?status=PENDING`, {
        ...o,
        tags: { name: 'GET /api/approvals' },
      })
    );
  });

  sleep(think(0.5, 1.5));

  group('analytics', () => {
    // The heaviest read path: multi-table aggregation. Weighted at roughly one in
    // four iterations because dashboards are opened far less often than lists are
    // paged, and running it every iteration would distort the aggregate p95.
    if (__ITER % 4 === 0) {
      track(readDuration, 'GET /api/analytics/overview', () =>
        http.get(`${API}/analytics/overview?range=30d`, {
          ...o,
          tags: { name: 'GET /api/analytics/overview' },
          timeout: '30s',
        })
      );
    }
  });

  sleep(think(0.5, 1.5));

  group('writes', () => {
    // Writes are ~10% of traffic, matching a read-heavy SaaS profile. Making them
    // 50% would exaggerate database contention relative to reality.
    if (__ITER % 10 === 0) {
      const name = uid('loadtest-workflow');
      const res = track(writeDuration, 'POST /api/workflows', () =>
        http.post(
          `${API}/workflows`,
          JSON.stringify({
            name,
            description: 'Created by the k6 API load test',
            definition: {
              nodes: [
                { id: 'trigger-1', type: 'trigger', position: { x: 0, y: 0 }, data: { triggerType: 'MANUAL' } },
                { id: 'action-1', type: 'action', position: { x: 240, y: 0 }, data: { actionType: 'LOG', message: 'k6' } },
              ],
              edges: [{ id: 'e1', source: 'trigger-1', target: 'action-1' }],
            },
          }),
          { ...o, tags: { name: 'POST /api/workflows' } }
        )
      );

      // Clean up immediately. A load test that leaves thousands of rows behind
      // changes the dataset the NEXT run measures against, so results stop being
      // comparable over time.
      if (res.status >= 200 && res.status < 300) {
        try {
          const id = res.json().data?.id || res.json().id;
          if (id) {
            http.del(`${API}/workflows/${id}`, null, {
              ...o,
              tags: { name: 'DELETE /api/workflows/:id' },
            });
          }
        } catch {
          // Response shape changed; cleanup is best-effort and must never fail
          // the test iteration.
        }
      }
    }
  });

  sleep(think(1, 3));
}

export function teardown() {
  // Nothing global to clean up: created entities are removed inline above so a
  // run aborted mid-flight still leaves at most a handful of rows.
}

/**
 * Human-readable summary plus a machine-readable artefact for CI to keep.
 */
export function handleSummary(data) {
  const p95 = data.metrics.http_req_duration?.values?.['p(95)'] ?? 0;
  const failRate = data.metrics.http_req_failed?.values?.rate ?? 0;
  const throttled = data.metrics.ekos_rate_limited?.values?.count ?? 0;
  const total = data.metrics.http_reqs?.values?.count ?? 0;
  const rps = data.metrics.http_reqs?.values?.rate ?? 0;

  const lines = [
    '',
    '=== EKOS API load test summary ===',
    `requests:      ${total} (${rps.toFixed(1)}/s)`,
    `p95 latency:   ${p95.toFixed(0)} ms`,
    `failure rate:  ${(failRate * 100).toFixed(2)} %`,
    `rate limited:  ${throttled} (not counted as failures - the limiter working is correct)`,
    '',
  ];

  return {
    stdout: lines.join('\n'),
    'load-test-results/api-load-test.json': JSON.stringify(data, null, 2),
  };
}
