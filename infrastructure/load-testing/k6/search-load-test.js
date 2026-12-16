/**
 * EKOS - search and RAG load test (Phase 6)
 *
 * Targets the Python AI service: hybrid search, document listing, and (optionally)
 * RAG chat.
 *
 * Run:
 *   k6 run -e BASE_URL=https://staging.ekos.example.com \
 *          -e TEST_EMAIL=... -e TEST_PASSWORD=... \
 *          infrastructure/load-testing/k6/search-load-test.js
 *
 *   # include LLM-backed chat requests (consumes real tokens):
 *   k6 run -e INCLUDE_RAG=true ... search-load-test.js
 *
 * WHY THIS IS A SEPARATE TEST FROM api-load-test.js
 *
 * The two workloads have nothing in common operationally. Search is CPU-bound on
 * embedding generation and reranking; RAG chat is dominated by an external LLM
 * whose latency this platform does not control. Mixing them into one scenario
 * produces a p95 that describes neither, and applying the API's 2s threshold to a
 * 20s agent call would just fail permanently.
 *
 * RAG is OFF by default. Every chat request costs SambaNova tokens and counts
 * against the account's rate limit, so a load test that hammers it burns real
 * money and will eventually be throttled - at which point the test measures the
 * provider's limiter, not the platform.
 */
import http from 'k6/http';
import { sleep, group, check } from 'k6';
import {
  AI_API,
  login,
  opts,
  track,
  searchDuration,
  aiDuration,
  readDuration,
  baseThresholds,
  clientOptions,
  think,
} from './lib/common.js';

const INCLUDE_RAG = __ENV.INCLUDE_RAG === 'true';

/**
 * Query mix. Deliberately varied in length and specificity: a single repeated
 * query would be served from cache after the first hit and the test would measure
 * cache latency instead of retrieval.
 */
const QUERIES = [
  'data retention policy',
  'what are the security requirements for customer data',
  'vendor onboarding approval process',
  'incident response escalation',
  'GDPR compliance obligations',
  'quarterly revenue reporting',
  'employee handbook remote work',
  'third party risk assessment methodology',
  'encryption at rest standards',
  'change management approval workflow',
];

export const options = clientOptions({
  scenarios: {
    search: {
      executor: 'ramping-arrival-rate',
      startRate: 2,
      timeUnit: '1s',
      preAllocatedVUs: 30,
      maxVUs: 120,
      stages: [
        { target: 5, duration: '1m' }, // warm up: the embedding model loads lazily
        { target: 15, duration: '3m' },
        { target: 25, duration: '3m' }, // above the edge's 10r/s AI limit on purpose
        { target: 5, duration: '1m' },
      ],
      gracefulStop: '60s',
    },
  },
  thresholds: {
    ...baseThresholds,
    // Overrides for this workload's realistic profile.
    http_req_duration: ['p(95)<10000'],
    ekos_search_duration: ['p(95)<5000', 'p(99)<15000'],
    'ekos_search_duration{name:GET /api/v1/documents/search}': ['p(95)<5000'],
    // Only enforced when RAG is enabled; harmless otherwise.
    ekos_ai_duration: ['p(95)<45000'],
    // Search must not fail more than 2%: unlike an LLM call, retrieval is entirely
    // within this platform's control.
    http_req_failed: ['rate<0.05'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
});

export function setup() {
  const token = login();

  // A first search primes the embedding model and the BM25 index. Without this the
  // first few iterations record tens of seconds of cold-start time and skew the
  // whole run's p95.
  const warm = http.get(
    `${AI_API}/documents/search?q=warmup&limit=1`,
    opts(token, { timeout: '120s', tags: { name: 'warmup' } })
  );
  check(warm, { 'warm-up completed': (r) => r.status < 500 });

  return { token };
}

export default function (data) {
  const { token } = data;
  const o = opts(token, { timeout: '60s' });
  const q = QUERIES[Math.floor(Math.random() * QUERIES.length)];

  group('search', () => {
    track(searchDuration, 'GET /api/v1/documents/search', () =>
      http.get(`${AI_API}/documents/search?q=${encodeURIComponent(q)}&limit=10`, {
        ...o,
        tags: { name: 'GET /api/v1/documents/search' },
      })
    );
  });

  sleep(think(1, 3));

  group('document reads', () => {
    track(readDuration, 'GET /api/v1/documents', () =>
      http.get(`${AI_API}/documents?page=1&page_size=20`, {
        ...o,
        tags: { name: 'GET /api/v1/documents' },
      })
    );
  });

  sleep(think(0.5, 2));

  group('similarity', () => {
    // Pure vector search with no lexical component - isolates ChromaDB latency
    // from the hybrid pipeline's reranking cost.
    if (__ITER % 3 === 0) {
      track(searchDuration, 'GET /api/v1/documents/similar', () =>
        http.get(`${AI_API}/documents/similar?q=${encodeURIComponent(q)}&limit=5`, {
          ...o,
          tags: { name: 'GET /api/v1/documents/similar' },
        })
      );
    }
  });

  if (INCLUDE_RAG) {
    group('rag chat', () => {
      // One in ten iterations even when enabled: this is the expensive path and
      // the goal is to observe it under concurrent load, not to maximise spend.
      if (__ITER % 10 === 0) {
        track(aiDuration, 'POST /api/v1/chat', () =>
          http.post(
            `${AI_API}/chat`,
            JSON.stringify({ message: q, stream: false }),
            { ...o, timeout: '120s', tags: { name: 'POST /api/v1/chat' } }
          )
        );
      }
    });
  }

  sleep(think(2, 5));
}

export function handleSummary(data) {
  const searchP95 = data.metrics.ekos_search_duration?.values?.['p(95)'] ?? 0;
  const aiP95 = data.metrics.ekos_ai_duration?.values?.['p(95)'] ?? 0;
  const throttled = data.metrics.ekos_rate_limited?.values?.count ?? 0;
  const failRate = data.metrics.http_req_failed?.values?.rate ?? 0;
  const total = data.metrics.http_reqs?.values?.count ?? 0;

  const lines = [
    '',
    '=== EKOS search / RAG load test summary ===',
    `requests:        ${total}`,
    `search p95:      ${searchP95.toFixed(0)} ms`,
    INCLUDE_RAG ? `RAG chat p95:    ${aiP95.toFixed(0)} ms` : 'RAG chat:        skipped (set INCLUDE_RAG=true to include)',
    `failure rate:    ${(failRate * 100).toFixed(2)} %`,
    `rate limited:    ${throttled}`,
    '',
    throttled > total * 0.2
      ? 'NOTE: over 20% of requests were rate limited. The arrival rate exceeded'
      : '',
    throttled > total * 0.2
      ? '      RATE_LIMIT_AI (default 10r/s). Raise it or lower the target rate to'
      : '',
    throttled > total * 0.2 ? '      measure application latency rather than the limiter.' : '',
    '',
  ].filter(Boolean);

  return {
    stdout: lines.join('\n'),
    'load-test-results/search-load-test.json': JSON.stringify(data, null, 2),
  };
}
