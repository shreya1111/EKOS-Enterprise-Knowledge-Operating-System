import IORedis from 'ioredis';
import { logger } from '@/utils/logger';
import { workflowConfig } from '@/config/workflowConfig';

/**
 * Dedicated ioredis connection for BullMQ (Phase 5 workflow job queues).
 *
 * BullMQ requires ioredis specifically (the existing src/config/redis.ts
 * uses the `redis` v4 client for simple cache/session get/set, which is
 * incompatible with BullMQ's blocking-command and Lua-script requirements).
 * Uses a distinct Redis logical DB (BULLMQ_REDIS_URL, defaults to db 3) so
 * job/queue keys never collide with node-redis's cache keys (db 0, per
 * REDIS_URL) or apps/ai's Celery broker/backend (db 1/2).
 */
export const queueConnection = new IORedis(workflowConfig.queue.redisUrl, {
  maxRetriesPerRequest: null, // required by BullMQ
});

queueConnection.on('error', (err) => {
  logger.error('BullMQ Redis connection error:', err);
});

queueConnection.on('connect', () => {
  logger.info('BullMQ Redis connection established');
});
