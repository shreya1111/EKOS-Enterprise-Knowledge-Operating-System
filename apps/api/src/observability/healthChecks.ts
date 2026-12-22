/**
 * Health and readiness probes (Phase 6).
 *
 * Three distinct probes, because they answer three different questions:
 *
 *   /health       - legacy/compat liveness surface that already existed. Kept
 *                   byte-compatible so nothing depending on it breaks.
 *   /health/live  - "is this process wedged?" Never touches the network. A
 *                   liveness probe that calls Postgres will restart every
 *                   healthy replica during a database failover, turning a
 *                   partial outage into a total one.
 *   /health/ready - "should this process receive traffic?" Checks the
 *                   dependencies a request actually needs.
 *   /health/queue - "is background processing healthy?" Reported separately so
 *                   a stalled queue does not pull HTTP replicas out of the load
 *                   balancer, and so worker containers have a probe of their own.
 */
import { prisma } from '@/config/database';
import { redisClient } from '@/config/redis';
import { queueConnection } from '@/config/queueConnection';
import { dependencyCheckDuration, dependencyUp } from '@/observability/metrics';
import { getQueueSnapshot } from '@/observability/queueMetrics';

export type ComponentStatus = 'healthy' | 'degraded' | 'unhealthy';

export interface ComponentResult {
  status: ComponentStatus;
  latencyMs?: number;
  error?: string;
  detail?: Record<string, unknown>;
}

const PROBE_TIMEOUT_MS = Number(process.env.HEALTH_PROBE_TIMEOUT_MS || 3000);

/**
 * Bounds a probe so a hung TCP connection cannot make the readiness endpoint
 * itself hang. Without this, a network partition to Postgres would make
 * /health/ready time out at the load balancer instead of returning 503, and the
 * LB's failure semantics for a timeout are less predictable than for a 503.
 */
async function withTimeout<T>(label: string, fn: () => Promise<T>): Promise<T> {
  let timer: NodeJS.Timeout | undefined;
  try {
    return await Promise.race([
      fn(),
      new Promise<never>((_, reject) => {
        timer = setTimeout(
          () => reject(new Error(`${label} probe timed out after ${PROBE_TIMEOUT_MS}ms`)),
          PROBE_TIMEOUT_MS
        );
      }),
    ]);
  } finally {
    if (timer) clearTimeout(timer);
  }
}

async function probe(name: string, fn: () => Promise<Record<string, unknown> | void>): Promise<ComponentResult> {
  const startedAt = process.hrtime.bigint();
  try {
    const detail = await withTimeout(name, fn);
    const latencyMs = Number(process.hrtime.bigint() - startedAt) / 1e6;
    dependencyUp.set({ dependency: name }, 1);
    dependencyCheckDuration.observe({ dependency: name }, latencyMs / 1000);
    return { status: 'healthy', latencyMs: Math.round(latencyMs * 100) / 100, ...(detail ? { detail } : {}) };
  } catch (error) {
    const latencyMs = Number(process.hrtime.bigint() - startedAt) / 1e6;
    dependencyUp.set({ dependency: name }, 0);
    dependencyCheckDuration.observe({ dependency: name }, latencyMs / 1000);
    return {
      status: 'unhealthy',
      latencyMs: Math.round(latencyMs * 100) / 100,
      error: error instanceof Error ? error.message : String(error),
    };
  }
}

export function checkDatabase(): Promise<ComponentResult> {
  // `SELECT 1` verifies the pool can hand out a live connection. Deliberately
  // not a table read: a probe that depends on application data starts failing
  // for reasons unrelated to connectivity.
  return probe('postgres', async () => {
    await prisma.$queryRaw`SELECT 1`;
  });
}

export function checkRedis(): Promise<ComponentResult> {
  return probe('redis', async () => {
    await redisClient.ping();
  });
}

export function checkQueueConnection(): Promise<ComponentResult> {
  return probe('bullmq_redis', async () => {
    const pong = await queueConnection.ping();
    return { response: pong, connectionStatus: queueConnection.status };
  });
}

/**
 * Queue health. Depth thresholds are configurable because "too deep" is a
 * deployment-specific judgement: a batch-heavy tenant may legitimately sit at
 * thousands of waiting jobs.
 *
 * Reported as `degraded` (HTTP 200) rather than `unhealthy` when only the backlog
 * is large but workers are alive - a growing queue with healthy workers is a
 * capacity signal for alerting, not a reason to restart anything.
 */
export async function checkQueues(): Promise<ComponentResult> {
  const maxWaiting = Number(process.env.QUEUE_HEALTH_MAX_WAITING || 1000);
  const requireWorkers = process.env.QUEUE_HEALTH_REQUIRE_WORKERS === 'true';

  const connection = await checkQueueConnection();
  if (connection.status !== 'healthy') {
    return { status: 'unhealthy', error: connection.error, detail: { redis: connection } };
  }

  try {
    const snapshot = await withTimeout('queues', () => getQueueSnapshot());

    const backlogged = snapshot.filter((q) => (q.counts.waiting ?? 0) > maxWaiting);
    const workerless = snapshot.filter((q) => q.workers === 0);

    if (requireWorkers && workerless.length > 0) {
      return {
        status: 'unhealthy',
        error: `no workers registered for: ${workerless.map((q) => q.queue).join(', ')}`,
        detail: { queues: snapshot },
      };
    }

    if (backlogged.length > 0) {
      return {
        status: 'degraded',
        error: `backlog above ${maxWaiting} on: ${backlogged.map((q) => q.queue).join(', ')}`,
        detail: { queues: snapshot },
      };
    }

    return { status: 'healthy', detail: { queues: snapshot } };
  } catch (error) {
    return { status: 'unhealthy', error: error instanceof Error ? error.message : String(error) };
  }
}

export interface ReadinessReport {
  status: ComponentStatus;
  timestamp: string;
  uptimeSeconds: number;
  version: string;
  role: string;
  components: Record<string, ComponentResult>;
}

/**
 * Aggregate readiness. Probes run concurrently so total latency is the slowest
 * probe, not their sum - readiness endpoints are polled frequently and a serial
 * implementation would triple the load-balancer's probe cost.
 */
export async function getReadiness(): Promise<ReadinessReport> {
  const [database, redis, queue] = await Promise.all([checkDatabase(), checkRedis(), checkQueueConnection()]);

  const components: Record<string, ComponentResult> = { database, redis, queue };

  // Ready means "can serve HTTP". Postgres and Redis are hard requirements
  // (auth and sessions depend on them); the BullMQ connection only degrades
  // background processing, so it does not gate traffic.
  const critical = [database, redis];
  const status: ComponentStatus = critical.every((c) => c.status === 'healthy')
    ? queue.status === 'healthy'
      ? 'healthy'
      : 'degraded'
    : 'unhealthy';

  return {
    status,
    timestamp: new Date().toISOString(),
    uptimeSeconds: Math.round(process.uptime()),
    version: process.env.APP_VERSION || '1.0.0',
    role: process.env.PROCESS_ROLE || 'api',
    components,
  };
}
