/**
 * Distributed lease for the cron scheduler (Phase 6).
 *
 * Problem being solved (recorded as a Phase 6 blocker in
 * PHASE5_COMPLETION_REPORT.md §9): `cronScheduler` was started unconditionally
 * in `src/index.ts`, so running N API replicas fired every scheduled workflow
 * trigger N times. Scheduled triggers are not idempotent - each firing enqueues
 * a real workflow execution.
 *
 * Approach: a Redis lease. Exactly one process holds the key at a time and
 * starts the scheduler; the rest sit in standby and take over within one lease
 * TTL if the holder dies. This keeps the scheduler co-located with the workers
 * (no extra single-point-of-failure container) while preserving single firing.
 *
 * Why a lease and not `SETNX` once: a plain lock leaks forever if the holder is
 * OOM-killed. An expiring key that the holder must keep renewing means a dead
 * leader releases its claim automatically.
 *
 * This module changes no scheduling logic. It only decides *whether* the
 * existing `cronScheduler.start()` runs in a given process.
 */
import IORedis from 'ioredis';
import { randomUUID } from 'crypto';
import { workflowConfig } from '@/config/workflowConfig';
import { schedulerLeader } from '@/observability/metrics';
import { logger } from '@/utils/logger';

const LEASE_KEY = process.env.SCHEDULER_LEASE_KEY || 'ekos:scheduler:leader';
const LEASE_TTL_MS = Number(process.env.SCHEDULER_LEASE_TTL_MS || 30000);
// Renew at a third of the TTL so two consecutive renewal failures still leave
// time to recover before the lease expires and another replica takes over.
const RENEW_INTERVAL_MS = Math.max(2000, Math.floor(LEASE_TTL_MS / 3));

/**
 * Extend the lease only if we still own it. A non-atomic GET-then-EXPIRE could
 * extend a lease that another replica has already acquired after our key
 * expired, producing two schedulers.
 */
const RENEW_SCRIPT = `
if redis.call("get", KEYS[1]) == ARGV[1] then
  return redis.call("pexpire", KEYS[1], ARGV[2])
else
  return 0
end
`;

/** Release only our own lease, for the same reason. */
const RELEASE_SCRIPT = `
if redis.call("get", KEYS[1]) == ARGV[1] then
  return redis.call("del", KEYS[1])
else
  return 0
end
`;

export interface SchedulerLeaseHandlers {
  onAcquired: () => Promise<void> | void;
  onLost: () => Promise<void> | void;
}

export class SchedulerLease {
  private readonly instanceId = `${process.env.HOSTNAME || 'local'}-${process.pid}-${randomUUID().slice(0, 8)}`;
  private readonly redis: IORedis;
  private timer: NodeJS.Timeout | null = null;
  private isLeader = false;
  private stopped = false;

  constructor(private readonly handlers: SchedulerLeaseHandlers) {
    // A dedicated connection: BullMQ's shared connection uses
    // maxRetriesPerRequest: null, which would make a lease renewal hang
    // indefinitely during a Redis outage instead of failing fast and letting us
    // step down.
    this.redis = new IORedis(workflowConfig.queue.redisUrl, {
      maxRetriesPerRequest: 2,
      enableOfflineQueue: false,
      lazyConnect: true,
    });
    this.redis.on('error', (error) => {
      logger.warn('Scheduler lease Redis error', { error: error.message });
    });
  }

  get leader(): boolean {
    return this.isLeader;
  }

  async start(): Promise<void> {
    if (this.redis.status === 'wait') {
      await this.redis.connect();
    }
    await this.tick();
    this.timer = setInterval(() => void this.tick(), RENEW_INTERVAL_MS);
    this.timer.unref();
    logger.info('Scheduler lease loop started', {
      instanceId: this.instanceId,
      leaseKey: LEASE_KEY,
      ttlMs: LEASE_TTL_MS,
      renewIntervalMs: RENEW_INTERVAL_MS,
    });
  }

  private async tick(): Promise<void> {
    if (this.stopped) return;

    try {
      if (this.isLeader) {
        const renewed = await this.redis.eval(RENEW_SCRIPT, 1, LEASE_KEY, this.instanceId, String(LEASE_TTL_MS));
        if (renewed === 1) return;

        logger.warn('Lost scheduler lease; stopping local scheduler', { instanceId: this.instanceId });
        await this.demote();
        return;
      }

      // NX + PX: atomic "acquire if free, with an expiry".
      const acquired = await this.redis.set(LEASE_KEY, this.instanceId, 'PX', LEASE_TTL_MS, 'NX');
      if (acquired === 'OK') {
        this.isLeader = true;
        schedulerLeader.set(1);
        logger.info('Acquired scheduler lease; starting scheduler', { instanceId: this.instanceId });
        await this.handlers.onAcquired();
      }
    } catch (error) {
      // Redis unreachable. If we were the leader we must step down: another
      // replica may acquire the lease once our key expires, and two schedulers
      // is worse than none.
      logger.error('Scheduler lease tick failed', {
        error: error instanceof Error ? error.message : String(error),
      });
      if (this.isLeader) {
        await this.demote();
      }
    }
  }

  private async demote(): Promise<void> {
    this.isLeader = false;
    schedulerLeader.set(0);
    try {
      await this.handlers.onLost();
    } catch (error) {
      logger.error('Scheduler stop handler failed', {
        error: error instanceof Error ? error.message : String(error),
      });
    }
  }

  /** Graceful shutdown: hand the lease over immediately instead of waiting for the TTL. */
  async stop(): Promise<void> {
    this.stopped = true;
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
    if (this.isLeader) {
      this.isLeader = false;
      schedulerLeader.set(0);
      try {
        await this.redis.eval(RELEASE_SCRIPT, 1, LEASE_KEY, this.instanceId);
        logger.info('Released scheduler lease', { instanceId: this.instanceId });
      } catch (error) {
        logger.warn('Failed to release scheduler lease; it will expire on its own', {
          error: error instanceof Error ? error.message : String(error),
        });
      }
    }
    await this.redis.quit().catch(() => undefined);
  }
}
