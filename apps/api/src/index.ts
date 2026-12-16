import dotenv from 'dotenv';
import { createServer } from './server';
import { logger } from '@/utils/logger';
import { prisma } from '@/config/database';
import { redisClient } from '@/config/redis';
// Phase 5: Workflow Automation workers and scheduler
import { startWorkflowWorker } from '@/jobs/workers/workflowWorker';
import { startReportWorker } from '@/jobs/workers/reportWorker';
import { startNotificationWorker } from '@/jobs/workers/notificationWorker';
import { cronScheduler } from '@/workflow/scheduler/cronScheduler';
// Phase 6: observability + role gating for horizontal scaling
import { SchedulerLease } from '@/jobs/schedulerLease';
import { startQueueMetricsCollector, stopQueueMetricsCollector } from '@/observability/queueMetrics';

dotenv.config();

const PORT = process.env.PORT || 4000;

/**
 * Phase 6 role flags.
 *
 * Defaults keep single-process development and the existing test suite behaving
 * exactly as before (workers and scheduler run in-process). In production,
 * docker-compose.prod.yml sets both to `false` on the API replicas and runs the
 * dedicated `api-worker` service (src/worker.ts) instead, so:
 *   - request latency is not affected by job execution
 *   - `--scale api=N` does not multiply worker concurrency by N
 */
const WORKERS_ENABLED = process.env.WORKERS_ENABLED !== 'false';
const SCHEDULER_ENABLED = process.env.SCHEDULER_ENABLED !== 'false';

async function bootstrap() {
  let schedulerLease: SchedulerLease | undefined;

  try {
    // Test database connection
    await prisma.$connect();
    logger.info('✅ Database connected');

    // Test Redis connection
    await redisClient.connect();
    logger.info('✅ Redis connected');

    // Phase 5: Start BullMQ workers (Parallel Jobs, Queue Processing)
    if (WORKERS_ENABLED) {
      startWorkflowWorker();
      startReportWorker();
      startNotificationWorker();
      logger.info('✅ BullMQ workers started');
    } else {
      logger.info('WORKERS_ENABLED=false - jobs are handled by the dedicated worker service');
    }

    // Phase 6: publish queue depth / oldest-job-age gauges for Prometheus.
    // Runs on API replicas too: queue depth is read from Redis, so it is
    // reported correctly even when this process runs no workers.
    startQueueMetricsCollector();

    // Phase 5: cron scheduler (Scheduled Triggers, Recurring Jobs, maintenance sweeps).
    // Phase 6: guarded by a Redis lease so N replicas fire each trigger once,
    // not N times.
    if (SCHEDULER_ENABLED) {
      schedulerLease = new SchedulerLease({
        onAcquired: async () => {
          await cronScheduler.start();
          logger.info('✅ Cron scheduler started (lease holder)');
        },
        onLost: () => {
          cronScheduler.stop();
          logger.warn('Cron scheduler stopped (lease lost)');
        },
      });
      await schedulerLease.start();
    } else {
      logger.info('SCHEDULER_ENABLED=false - cron scheduler runs in the dedicated worker service');
    }

    // Create Express app
    const app = createServer();

    // Start server
    const server = app.listen(PORT, () => {
      logger.info(`🚀 Server running on port ${PORT}`);
      logger.info(`📚 Environment: ${process.env.NODE_ENV}`);
    });

    // Graceful shutdown
    const gracefulShutdown = async (signal: string) => {
      logger.info(`${signal} received. Starting graceful shutdown...`);

      server.close(async () => {
        logger.info('HTTP server closed');

        // Release the lease explicitly so a standby replica can take over
        // immediately instead of waiting out the TTL.
        await schedulerLease?.stop();
        stopQueueMetricsCollector();

        cronScheduler.stop();
        logger.info('Cron scheduler stopped');

        await prisma.$disconnect();
        logger.info('Database disconnected');

        await redisClient.quit();
        logger.info('Redis disconnected');

        process.exit(0);
      });

      // Force shutdown after 10 seconds
      setTimeout(() => {
        logger.error('Forced shutdown after timeout');
        process.exit(1);
      }, 10000);
    };

    process.on('SIGTERM', () => gracefulShutdown('SIGTERM'));
    process.on('SIGINT', () => gracefulShutdown('SIGINT'));
  } catch (error) {
    logger.error('Failed to start server:', error);
    process.exit(1);
  }
}

bootstrap();
