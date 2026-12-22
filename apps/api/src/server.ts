import express, { Application } from 'express';
import helmet from 'helmet';
import cors from 'cors';
import cookieParser from 'cookie-parser';
import { errorHandler } from '@/middlewares/errorHandler';
import { requestLogger } from '@/middlewares/requestLogger';
import { rateLimiter } from '@/middlewares/rateLimiter';
import { metricsMiddleware } from '@/middlewares/metricsMiddleware';
import { routes } from '@/routes';
import { operationalRoutes } from '@/routes/operationalRoutes';

/**
 * Number of reverse proxies in front of this process (Phase 6).
 *
 * Behind the edge NGINX this must be >= 1, otherwise `req.ip` is the proxy's
 * address: express-rate-limit would then bucket the entire fleet's traffic
 * together and audit logs would record one source IP for every user. Set as a
 * hop count rather than `true`, because trusting the whole X-Forwarded-For chain
 * lets a client spoof its own IP and bypass per-IP limits.
 */
const TRUST_PROXY_HOPS = Number(process.env.TRUST_PROXY_HOPS ?? 0);

/** Comma-separated allowlist so staging/production can serve several hostnames. */
function resolveCorsOrigin(): string | string[] {
  const configured = process.env.CORS_ORIGIN || 'http://localhost:3000';
  const origins = configured
    .split(',')
    .map((o) => o.trim())
    .filter(Boolean);
  if (process.env.NODE_ENV === 'production' && (!origins.length || origins.some((origin) =>
    !origin.startsWith('https://') || origin.includes('*') || new URL(origin).origin !== origin
  ))) throw new Error('CORS_ORIGIN must contain explicit HTTPS origins');
  return origins.length > 1 ? origins : origins[0] || 'http://localhost:3000';
}

export function createServer(): Application {
  const app = express();

  if (TRUST_PROXY_HOPS > 0) {
    app.set('trust proxy', TRUST_PROXY_HOPS);
  }

  // Security middleware
  app.use(helmet());

  // CORS
  app.use(
    cors({
      origin: resolveCorsOrigin(),
      credentials: true,
    })
  );

  // Body parsing
  app.use(express.json({ limit: '10mb' }));
  app.use(express.urlencoded({ extended: true, limit: '10mb' }));

  // Cookie parsing
  app.use(cookieParser());

  // Request logging
  app.use(requestLogger);

  // Phase 6: Prometheus HTTP metrics. Registered before the router so every
  // request (including 404s) is counted, and before the rate limiter so
  // throttled requests still show up as 429s in the error-rate SLI.
  app.use(metricsMiddleware);

  // Phase 6: probes and /metrics, mounted ahead of the rate limiter. A 429 on a
  // probe reads as "unhealthy" to a load balancer and would evict a healthy
  // replica from rotation.
  app.use(operationalRoutes);

  // Rate limiting
  app.use(rateLimiter);

  // Health check
  app.get('/health', (req, res) => {
    res.json({
      status: 'ok',
      timestamp: new Date().toISOString(),
      uptime: process.uptime(),
    });
  });

  // API routes
  app.use('/api', routes);

  // 404 handler
  app.use((req, res) => {
    res.status(404).json({
      success: false,
      message: 'Route not found',
      path: req.path,
    });
  });

  // Error handler (must be last)
  app.use(errorHandler);

  return app;
}
