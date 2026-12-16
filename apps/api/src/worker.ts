/**
 * Standalone background worker entrypoint (Phase 6).
 *
 * Runs the Phase 5 BullMQ workers - and, when it wins the Redis lease, the cron
 * scheduler - in a process with no public HTTP surface.
 *
 * Why split this out of src/index.ts:
 *   - independent scaling: report rendering and workflow execution are CPU and
 *     wall-clock heavy. Sharing a process with request handling means a burst of
 *     jobs adds event-loop lag to every API response.
 *   - blast radius: an OOM from a large PDF render restarts a worker, not the
 *     public API.
 *   - correct scheduling: with the scheduler lease, `docker compose up
 *     --scale api-worker=4` still fires each scheduled trigger exactly once.
 *
 * No Phase 5 logic is duplicated here. It calls the same
 * `startWorkflowWorker()` / `startReportWorker()` / `startNotificationWorker()`
 * factories and the same `cronScheduler` singleton that index.ts uses.
 */
import dotenv from 'dotenv';
import express from 'express';
import type { Worker } from 'bullmq';
import { logger } from '@/utils/logger';
import { prisma } from '@/config/database';
import { redisClient } from '@/config/redis';
import { startWorkflowWorker } from '@/jobs/workers/workflowWorker';
import { startReportWorker } from '@/jobs/workers/reportWorker';
import { startNotificationWorker } from '@/jobs/workers/notificationWorker';
import { cronScheduler } from '@/workflow/scheduler/cronScheduler';
import { SchedulerLease } from '@/jobs/schedulerLease';
import { operationalRoutes } from '@/routes/operationalRoutes';
import { startQueueMetricsCollector, stopQueueMetricsCollector } from '@/observability/queueMetrics';

dotenv.config();

// Identifies this process in metrics labels and log lines.
process.env.PROCESS_ROLE = process.env.PROCESS_ROLE || 'worker';

const OPS_PORT = Number(process.env.WORKER_OPS_PORT || 4001);
const SCHEDULER_ENABLED = process.env.SCHEDULER_ENABLED !== 'false';

async function bootstrap() {
  const workers: Worker[] = [];
  let lease: SchedulerLease | undefined;

  try {
    await prisma.$connect();
    logger.info('✅ Database connected (worker)');

    await redisClient.connect();
    logger.info('✅ Redis connected (worker)');

    workers.push(startWorkflowWorker() as unknown as Worker);
    workers.push(startReportWorker() as unknown as Worker);
    workers.push(startNotificationWorker() as unknown as Worker);
    logger.info('✅ BullMQ workers started (worker process)');

    startQueueMetricsCollector();

    // The scheduler runs on exactly one worker at a time. Every replica competes
    // for the lease; the loser stands by and takes over if the leader dies.
    if (SCHEDULER_ENABLED) {
      lease = new SchedulerLease({
        onAcquired: async () => {
          await cronScheduler.start();
          logger.info('✅ Cron scheduler started (lease holder)');
        },
        onLost: () => {
          cronScheduler.stop();
          logger.warn('Cron scheduler stopped (lease lost)');
        },
      });
      await lease.start();
    } else {
      logger.info('SCHEDULER_ENABLED=false - cron scheduler disabled in this process');
    }

    /**
     * Minimal ops listener. A worker with no socket cannot be probed by Docker
     * or a load balancer, and Prometheus needs a scrape target for the queue
     * gauges. Bound to the container network only; never published publicly.
     */
    const opsApp = express();
    opsApp.disable('x-powered-by');
    opsApp.use(operationalRoutes);
    const opsServer = opsApp.listen(OPS_PORT, () => {
      logger.info(`🔧 Worker ops endpoint listening on :${OPS_PORT} (/health/live, /health/queue, /metrics)`);
    });

    const gracefulShutdown = async (signal: string) => {
      logger.info(`${signal} received. Shutting down worker...`);

      // Order matters: stop taking new work first, then drain, then release
      // shared resources.
      await lease?.stop();
      cronScheduler.stop();
      stopQueueMetricsCollector();

      // `worker.close()` waits for in-flight jobs to finish so a deploy does not
      // abandon a half-executed workflow.
      await Promise.all(workers.map((w) => w.close()));
      logger.info('BullMQ workers closed');

      opsServer.close();
      await prisma.$disconnect();
      await redisClient.quit().catch(() => undefined);
      logger.info('Worker shutdown complete');
      process.exit(0);
    };

    process.on('SIGTERM', () => void gracefulShutdown('SIGTERM'));
    process.on('SIGINT', () => void gracefulShutdown('SIGINT'));

    // Docker's default stop timeout is 10s; give in-flight jobs a bounded window
    // then exit non-zero so the orchestrator records an unclean stop.
    const forceTimeoutMs = Number(process.env.WORKER_SHUTDOWN_TIMEOUT_MS || 30000);
    process.on('SIGTERM', () => {
      setTimeout(() => {
        logger.error('Forced worker shutdown after timeout');
        process.exit(1);
      }, forceTimeoutMs).unref();
    });
  } catch (error) {
    logger.error('Failed to start worker:', error);
    process.exit(1);
  }
}

void bootstrap();
