/**
 * BullMQ queue metrics collector (Phase 6).
 *
 * Polls the three Phase 5 queues on an interval and publishes their depth, the
 * age of the oldest waiting job, and the number of live workers.
 *
 * Why polling rather than event listeners: queue depth is a property of Redis,
 * not of this process. Counting locally observed job events would under-report
 * on every replica once the API is scaled, and would report zero on a replica
 * that runs no workers at all. `getJobCounts()` asks Redis for the truth, so
 * every replica reports the same value and Grafana can use `max by (queue)`.
 */
import type { Queue } from 'bullmq';
import { workflowQueue } from '@/jobs/queues/workflowQueue';
import { reportQueue } from '@/jobs/queues/reportQueue';
import { notificationQueue } from '@/jobs/queues/notificationQueue';
import { queueJobs, queueOldestWaitingJobAge, queueWorkersActive } from '@/observability/metrics';
import { logger } from '@/utils/logger';

const QUEUES: Array<{ name: string; queue: Queue<never> }> = [
  { name: 'workflow-execution', queue: workflowQueue as unknown as Queue<never> },
  { name: 'report-generation', queue: reportQueue as unknown as Queue<never> },
  { name: 'notification-dispatch', queue: notificationQueue as unknown as Queue<never> },
];

const TRACKED_STATES = ['waiting', 'active', 'completed', 'failed', 'delayed', 'paused'] as const;

let timer: NodeJS.Timeout | null = null;

async function collectQueue(name: string, queue: Queue<never>): Promise<void> {
  const counts = await queue.getJobCounts(...TRACKED_STATES);

  for (const state of TRACKED_STATES) {
    queueJobs.set({ queue: name, state }, counts[state] ?? 0);
  }

  // Oldest waiting job: BullMQ returns the waiting list in FIFO order, so index
  // 0 is the head. Fetching a single job keeps this O(1) regardless of depth.
  const [oldest] = await queue.getWaiting(0, 0);
  if (oldest?.timestamp) {
    queueOldestWaitingJobAge.set({ queue: name }, Math.max(0, (Date.now() - oldest.timestamp) / 1000));
  } else {
    queueOldestWaitingJobAge.set({ queue: name }, 0);
  }

  const workers = await queue.getWorkers();
  queueWorkersActive.set({ queue: name }, workers.length);
}

async function collectAll(): Promise<void> {
  for (const { name, queue } of QUEUES) {
    try {
      await collectQueue(name, queue);
    } catch (error) {
      // A Redis blip must not crash the process or stop the collector loop;
      // Prometheus will see the series go stale, which the alert rules treat as
      // a signal in its own right.
      logger.warn('Queue metrics collection failed', {
        queue: name,
        error: error instanceof Error ? error.message : String(error),
      });
    }
  }
}

/**
 * Starts the collector. Interval defaults to 15s to match the Prometheus scrape
 * interval: collecting faster wastes Redis round trips, slower makes the gauge
 * stale relative to the scrape.
 */
export function startQueueMetricsCollector(): void {
  if (timer) return;

  const intervalMs = Number(process.env.QUEUE_METRICS_INTERVAL_MS || 15000);

  void collectAll();
  timer = setInterval(() => void collectAll(), intervalMs);
  // Do not hold the event loop open during shutdown.
  timer.unref();

  logger.info('Queue metrics collector started', { intervalMs });
}

export function stopQueueMetricsCollector(): void {
  if (timer) {
    clearInterval(timer);
    timer = null;
  }
}

/** Exposed for the /health/queue readiness probe. */
export async function getQueueSnapshot(): Promise<
  Array<{ queue: string; counts: Record<string, number>; workers: number }>
> {
  return await Promise.all(
    QUEUES.map(async ({ name, queue }) => ({
      queue: name,
      counts: (await queue.getJobCounts(...TRACKED_STATES)) as Record<string, number>,
      workers: (await queue.getWorkers()).length,
    }))
  );
}
