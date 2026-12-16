/**
 * OpenTelemetry tracing bootstrap for the Node API (Phase 6).
 *
 * Loaded via `--require` so it runs before anything else:
 *
 *   NODE_OPTIONS="--require ./apps/api/dist/observability/tracing.js"
 *
 * That ordering is not optional. OpenTelemetry's auto-instrumentations work by
 * intercepting `require()` and wrapping modules as they load. If express, pg or
 * ioredis are already in the require cache by the time the SDK starts, those
 * modules are never patched and the traces come back empty. Importing this file
 * from the top of index.ts would put it *after* the other import statements in
 * the emitted CommonJS, which is exactly the failure mode above - hence a
 * separate preload entrypoint that also works standalone.
 *
 * Disabled by default: tracing only activates when OTEL_ENABLED=true, so
 * development and CI runs pay nothing for it.
 */
import { NodeSDK } from '@opentelemetry/sdk-node';
import { getNodeAutoInstrumentations } from '@opentelemetry/auto-instrumentations-node';
import { OTLPTraceExporter } from '@opentelemetry/exporter-trace-otlp-http';
import { Resource } from '@opentelemetry/resources';
import {
  ATTR_SERVICE_NAME,
  ATTR_SERVICE_VERSION,
} from '@opentelemetry/semantic-conventions';

const ENABLED = process.env.OTEL_ENABLED === 'true';

let sdk: NodeSDK | undefined;

export function startTracing(): void {
  if (!ENABLED || sdk) return;

  const endpoint =
    process.env.OTEL_EXPORTER_OTLP_TRACES_ENDPOINT ||
    `${(process.env.OTEL_EXPORTER_OTLP_ENDPOINT || 'http://otel-collector:4318').replace(/\/$/, '')}/v1/traces`;

  const exporter = new OTLPTraceExporter({
    url: endpoint,
    // Keep the export path cheap; a slow collector must never back-pressure
    // request handling.
    timeoutMillis: Number(process.env.OTEL_EXPORTER_TIMEOUT_MS || 10000),
  });

  sdk = new NodeSDK({
    resource: new Resource({
      [ATTR_SERVICE_NAME]: process.env.OTEL_SERVICE_NAME || 'ekos-api',
      [ATTR_SERVICE_VERSION]: process.env.APP_VERSION || '1.0.0',
      'deployment.environment.name': process.env.NODE_ENV || 'development',
      'service.namespace': 'ekos',
      'service.instance.id': process.env.HOSTNAME || `local-${process.pid}`,
      'ekos.process.role': process.env.PROCESS_ROLE || 'api',
    }),
    traceExporter: exporter,
    instrumentations: [
      getNodeAutoInstrumentations({
        // fs generates enormous span volume for almost no diagnostic value.
        '@opentelemetry/instrumentation-fs': { enabled: false },
        // dns/net spans duplicate what the http spans already tell us.
        '@opentelemetry/instrumentation-dns': { enabled: false },
        '@opentelemetry/instrumentation-net': { enabled: false },
        '@opentelemetry/instrumentation-http': {
          // Probes and scrapes would otherwise be the majority of all traces.
          ignoreIncomingRequestHook: (request) => {
            const url = request.url || '';
            return (
              url.startsWith('/metrics') ||
              url === '/health' ||
              url.startsWith('/health/')
            );
          },
        },
        '@opentelemetry/instrumentation-express': { enabled: true },
        '@opentelemetry/instrumentation-ioredis': { enabled: true },
        '@opentelemetry/instrumentation-pg': { enabled: true },
        '@opentelemetry/instrumentation-winston': { enabled: true },
      }),
    ],
  });

  sdk.start();

  // Flush buffered spans on shutdown, otherwise the final (often most
  // interesting) traces of a crashing process are lost.
  const shutdown = async () => {
    try {
      await sdk?.shutdown();
    } catch {
      // Never let telemetry teardown block or fail process exit.
    }
  };

  process.once('SIGTERM', () => void shutdown());
  process.once('SIGINT', () => void shutdown());

  // eslint-disable-next-line no-console -- the logger is not loaded this early
  console.log(`[otel] tracing enabled, exporting to ${endpoint}`);
}

export async function stopTracing(): Promise<void> {
  await sdk?.shutdown();
  sdk = undefined;
}

// Self-start when preloaded with `--require`.
startTracing();
