/**
 * Operational endpoints: probes and metrics (Phase 6).
 *
 * Mounted by both the HTTP API (src/server.ts) and the standalone worker
 * process (src/worker.ts) so orchestrators and Prometheus use one identical
 * contract regardless of which role a container plays.
 *
 * These routes carry no authentication on purpose:
 *   - probes must work before/without a valid token, and cloud load balancers
 *     cannot present credentials
 *   - /metrics is instead restricted at the network edge
 *     (infrastructure/nginx/templates/snippets/internal-only.conf), which is
 *     where allowlisting belongs when the app itself is replicated
 *
 * They are also mounted ahead of the global rate limiter: a throttled probe
 * returns 429, which a load balancer reads as "unhealthy" and would remove a
 * perfectly healthy replica from rotation.
 */
import { Router, type Request, type Response } from 'express';
import { getReadiness, checkQueues } from '@/observability/healthChecks';
import { renderMetrics } from '@/observability/metrics';
import { logger } from '@/utils/logger';

export const operationalRoutes = Router();

const startedAt = Date.now();

/**
 * Liveness: process-local only. Answering purely from memory is the point - a
 * liveness probe that touches Postgres turns a database failover into a
 * fleet-wide restart storm.
 */
operationalRoutes.get('/health/live', (_req: Request, res: Response) => {
  res.status(200).json({
    status: 'ok',
    role: process.env.PROCESS_ROLE || 'api',
    pid: process.pid,
    uptimeSeconds: Math.round(process.uptime()),
    startedAt: new Date(startedAt).toISOString(),
  });
});

/**
 * Readiness: 200 when this replica can serve traffic, 503 when it cannot.
 * `degraded` still returns 200 - background processing being impaired is not a
 * reason to stop serving reads and writes.
 */
operationalRoutes.get('/health/ready', async (_req: Request, res: Response) => {
  try {
    const report = await getReadiness();
    res.status(report.status === 'unhealthy' ? 503 : 200).json(report);
  } catch (error) {
    logger.error('Readiness probe failed', { error: error instanceof Error ? error.message : String(error) });
    res.status(503).json({ status: 'unhealthy', error: 'readiness probe error' });
  }
});

/**
 * Queue readiness, kept separate from /health/ready so a backlog never removes
 * HTTP replicas from the load balancer. This is the probe the worker containers
 * are checked against.
 */
operationalRoutes.get('/health/queue', async (_req: Request, res: Response) => {
  try {
    const result = await checkQueues();
    res.status(result.status === 'unhealthy' ? 503 : 200).json({
      status: result.status,
      timestamp: new Date().toISOString(),
      ...(result.error ? { message: result.error } : {}),
      ...(result.detail ?? {}),
    });
  } catch (error) {
    logger.error('Queue probe failed', { error: error instanceof Error ? error.message : String(error) });
    res.status(503).json({ status: 'unhealthy', error: 'queue probe error' });
  }
});

/** Prometheus scrape target. */
operationalRoutes.get('/metrics', async (_req: Request, res: Response) => {
  try {
    const { contentType, body } = await renderMetrics();
    res.setHeader('Content-Type', contentType);
    res.status(200).send(body);
  } catch (error) {
    logger.error('Metrics rendering failed', { error: error instanceof Error ? error.message : String(error) });
    res.status(500).send('# metrics unavailable\n');
  }
});
