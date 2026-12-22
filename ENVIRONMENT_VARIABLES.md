# Environment variables

Use the root .env.production.example as the complete inventory for Compose. The application-level templates are for standalone processes. Run the generator on the target host with a restrictive umask. Store a protected recovery copy outside the checkout. Never commit a populated file or share rendered Compose output. Shell variables override --env-file.

| Setting | Required action |
|---|---|
| PRIMARY_DOMAIN, CERTBOT_EMAIL | Set a DNS hostname without a scheme or path and a working certificate contact. Keep additional domains empty for this single-host procedure. |
| CORS_ORIGIN, CORS_ORIGINS | Set both to the same HTTPS origin, without a trailing slash. The preflight checks this exact single-origin setup. |
| VITE_API_URL, VITE_DOCUMENT_API_URL | Keep /api and /api/v1. They are built into public JavaScript. Rebuild web after changing them. Never use a secret in a VITE variable. |
| JWT_SECRET, JWT_REFRESH_SECRET | Generate distinct high-entropy keys. Compose injects the access key as Python SECRET_KEY. Set it explicitly for standalone FastAPI. Keep the refresh key only on the Node side. |
| JWT_EXPIRY, JWT_REFRESH_EXPIRY | Defaults are 15m and 7d. The browser cookie currently lasts seven days. Keep the refresh lifetime aligned. Existing plaintext session records cannot be reused after the digest change. Sign in again. |
| POSTGRES_USER, POSTGRES_DB, POSTGRES_PASSWORD | Use URL-safe credentials. Initial values apply on an empty volume only. Rotation on an existing database requires changing the database role and connection settings together. |
| REDIS_PASSWORD, NEO4J_PASSWORD, CHROMA_AUTH_TOKEN | Generated independently. Keep NEO4J_USER and NEO4J_DATABASE set to neo4j for this setup. Chroma uses an internal bearer token. |
| WEBHOOK_TRIGGER_SECRET | Generated. Keep separate from session keys. Coordinate rotation with senders. |
| SAMBANOVA_API_KEY, SAMBANOVA_MODEL, SAMBANOVA_BASE_URL | An empty key disables generation. Chat and agent generation return HTTP 424 or a stream error. Full production preflight still requires credentials. Supply an approved provider key and verify account access to the configured model. Review provider handling of prompts and retrieved passages before uploading sensitive data. |
| EMBEDDING_MODEL_PRELOAD | Default BAAI/bge-large-en-v1.5 requires a large download. Empty defers loading to first use. Warm and verify both API and worker paths before release. Reranking uses a separate model. |
| SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM_ADDRESS, SLACK_WEBHOOK_URL, TEAMS_WEBHOOK_URL | Configure and test only the notification channels you intend to enable. |
| API_REPLICAS, AI_REPLICAS | Keep both at 1 while entrypoints own migrations. Scale workers cautiously after measuring memory, model loads and database connections. |
| TRUST_PROXY_HOPS, TRUSTED_PROXY_CIDR | Defaults assume one directly exposed Nginx gateway. Re-evaluate both if adding another proxy. |
| OTEL_ENABLED | Leave false unless a collector is reachable. Optional monitoring has its own Compose file and generated configuration. |
| IMAGE_TAG, REGISTRY, GIT_COMMIT | Use the release commit for both tag and build metadata. Build local images or use a trusted registry you control. |

The production file constructs database and queue URLs from internal service names. No separate host-local DATABASE_URL is needed for Compose. The deployment guide uses Docker volumes, so changing storage paths also requires matching mounts. Never rerun the generator with --force as a shortcut for database rotation.
