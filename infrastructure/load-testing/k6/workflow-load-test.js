/**
 * EKOS - workflow engine load test (Phase 6)
 *
 * Measures the queue, not the HTTP endpoint.
 *
 * Run:
 *   k6 run -e BASE_URL=https://staging.ekos.example.com \
 *          -e TEST_EMAIL=... -e TEST_PASSWORD=... -e WORKFLOW_ID=<published-id> \
 *          infrastructure/load-testing/k6/workflow-load-test.js
 *
 * WHAT MAKES THIS TEST DIFFERENT
 *
 * Triggering a workflow returns almost immediately - Phase 5 enqueues the run on
 * BullMQ rather than executing it inline. So the HTTP latency of the trigger
 * endpoint tells you nothing about whether the platform can actually keep up.
 *
 * The real question is whether CONSUMPTION keeps pace with ARRIVAL. This test
 * therefore:
 *   1. drives triggers at a known, increasing rate,
 *   2. polls execution status to measure END-TO-END completion time,
 *   3. reports the completion rate.
 *
 * A test that only checked for HTTP 202 would report a perfect result while the
 * queue grew without bound behind it.
 *
 * Requires WORKFLOW_ID: a PUBLISHED workflow in the load-test organisation. The
 * script does not create one, because a workflow's definition determines its cost
 * and a synthetic single-node workflow would not represent real load. Use a
 * workflow that resembles production - a few actions, a condition, no approval
 * node (an approval pauses execution indefinitely by design and would make every
 * measurement time out).
 */
import http from 'k6/http';
import { sleep, group, check, fail } from 'k6';
import { Trend, Counter, Rate } from 'k6/metrics';
import { API, login, opts, track, workflowDuration, clientOptions, think } from './lib/common.js';

const WORKFLOW_ID = __ENV.WORKFLOW_ID || '';
const POLL_TIMEOUT_MS = Number(__ENV.POLL_TIMEOUT_MS || 120000);
const POLL_INTERVAL_MS = Number(__ENV.POLL_INTERVAL_MS || 2000);

// End-to-end time from trigger to a terminal execution state. This is the metric
// that actually reflects user-perceived workflow performance.
const e2eDuration = new Trend('ekos_workflow_e2e_duration', true);
const completionRate = new Rate('ekos_workflow_completion_rate');
const timedOut = new Counter('ekos_workflow_poll_timeouts');
const queueDepthProxy = new Trend('ekos_workflow_queue_wait', true);

export const options = clientOptions({
  scenarios: {
    workflow_triggers: {
      executor: 'ramping-arrival-rate',
      startRate: 1,
      timeUnit: '1s',
      preAllocatedVUs: 20,
      maxVUs: 100,
      stages: [
        { target: 2, duration: '1m' }, // baseline
        { target: 5, duration: '2m' }, // near the default worker capacity
        // WORKFLOW_QUEUE_CONCURRENCY defaults to 5 per worker with 2 replicas,
        // so ~10 concurrent executions. 12/s pushes past that on purpose to see
        // the queue build and drain.
        { target: 12, duration: '3m' },
        { target: 1, duration: '2m' }, // drain: does the backlog clear?
      ],
      gracefulStop: '120s',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.05'],
    // The trigger endpoint only enqueues, so it must be fast regardless of backlog.
    'ekos_workflow_duration{name:POST /api/workflows/:id/trigger}': ['p(95)<1000'],
    // End-to-end includes queue wait; this is the SLO that matters to a user.
    ekos_workflow_e2e_duration: ['p(95)<60000'],
    ekos_workflow_completion_rate: ['rate>0.90'],
    ekos_workflow_poll_timeouts: ['count<10'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
});

export function setup() {
  if (!WORKFLOW_ID) {
    fail(
      'WORKFLOW_ID is required. Publish a workflow in the load-test organisation ' +
        'and pass its id: -e WORKFLOW_ID=<uuid>. Avoid workflows containing an ' +
        'approval node - approvals pause execution by design and every poll would time out.'
    );
  }

  const token = login();

  // Confirm the workflow exists and is published before generating load: an
  // unpublished workflow is skipped by the worker, which would look like a 100%
  // failure rate with no explanation.
  const res = http.get(`${API}/workflows/${WORKFLOW_ID}`, opts(token));
  const ok = check(res, {
    'workflow exists': (r) => r.status === 200,
    'workflow is published': (r) => {
      try {
        const w = r.json().data || r.json();
        return w.status === 'PUBLISHED';
      } catch {
        return false;
      }
    },
  });
  if (!ok) {
    fail(`workflow ${WORKFLOW_ID} is missing or not PUBLISHED (HTTP ${res.status})`);
  }

  return { token };
}

export default function (data) {
  const { token } = data;
  const o = opts(token);

  let executionId = null;

  group('trigger', () => {
    const res = track(workflowDuration, 'POST /api/workflows/:id/trigger', () =>
      http.post(
        `${API}/workflows/${WORKFLOW_ID}/trigger`,
        JSON.stringify({ payload: { source: 'k6-load-test', vu: __VU, iter: __ITER } }),
        { ...o, tags: { name: 'POST /api/workflows/:id/trigger' } }
      )
    );

    if (res.status >= 200 && res.status < 300) {
      try {
        const body = res.json().data || res.json();
        executionId = body.executionId || body.id || null;
      } catch {
        executionId = null;
      }
    }
  });

  if (!executionId) {
    // No id to follow - either rate limited or the trigger failed. Both are already
    // recorded by track(); do not count it as a completion failure, which would
    // conflate "not started" with "started and failed".
    sleep(think(1, 2));
    return;
  }

  group('await completion', () => {
    const start = Date.now();
    let firstRunningAt = null;
    let terminal = null;

    while (Date.now() - start < POLL_TIMEOUT_MS) {
      sleep(POLL_INTERVAL_MS / 1000);

      const res = http.get(`${API}/executions/${executionId}`, {
        ...o,
        tags: { name: 'GET /api/executions/:id (poll)' },
      });

      if (res.status !== 200) continue;

      let status;
      try {
        status = (res.json().data || res.json()).status;
      } catch {
        continue;
      }

      // Time from enqueue to a worker picking the job up. This is queue wait, and
      // it is the number that rises first when consumption falls behind arrival -
      // long before total duration looks bad.
      if (!firstRunningAt && status === 'RUNNING') {
        firstRunningAt = Date.now();
        queueDepthProxy.add(firstRunningAt - start);
      }

      if (['COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT'].includes(status)) {
        terminal = status;
        break;
      }
    }

    const elapsed = Date.now() - start;

    if (!terminal) {
      timedOut.add(1);
      completionRate.add(false);
      return;
    }

    e2eDuration.add(elapsed, { status: terminal });
    completionRate.add(terminal === 'COMPLETED');
  });

  sleep(think(1, 3));
}

export function handleSummary(data) {
  const triggerP95 =
    data.metrics['ekos_workflow_duration']?.values?.['p(95)'] ?? 0;
  const e2eP95 = data.metrics.ekos_workflow_e2e_duration?.values?.['p(95)'] ?? 0;
  const queueWaitP95 = data.metrics.ekos_workflow_queue_wait?.values?.['p(95)'] ?? 0;
  const completion = data.metrics.ekos_workflow_completion_rate?.values?.rate ?? 0;
  const timeouts = data.metrics.ekos_workflow_poll_timeouts?.values?.count ?? 0;

  const lines = [
    '',
    '=== EKOS workflow engine load test summary ===',
    `trigger p95 (enqueue only):  ${triggerP95.toFixed(0)} ms`,
    `queue wait p95:              ${queueWaitP95.toFixed(0)} ms`,
    `end-to-end p95:              ${e2eP95.toFixed(0)} ms`,
    `completion rate:             ${(completion * 100).toFixed(1)} %`,
    `poll timeouts:               ${timeouts}`,
    '',
    'Reading these numbers:',
    '  low trigger p95 + high queue wait  -> workers are the bottleneck.',
    '                                        Scale WORKER_REPLICAS or raise',
    '                                        WORKFLOW_QUEUE_CONCURRENCY.',
    '  low queue wait + high end-to-end   -> execution itself is slow. Look at',
    '                                        the action executors, especially any',
    '                                        that call the AI service.',
    '  high trigger p95                   -> the API or Redis is saturated, since',
    '                                        the trigger endpoint only enqueues.',
    '',
  ];

  return {
    stdout: lines.join('\n'),
    'load-test-results/workflow-load-test.json': JSON.stringify(data, null, 2),
  };
}
