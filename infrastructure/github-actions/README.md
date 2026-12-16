# GitHub Actions — location note

The Phase 6 brief specified `infrastructure/github-actions/` for the CI/CD
definitions. The actual workflows live in **`.github/workflows/`** instead:

| File | Purpose |
| --- | --- |
| [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) | Lint, type check, Node + Python tests, infrastructure config validation, image build/push |
| [`.github/workflows/cd.yml`](../../.github/workflows/cd.yml) | Staging auto-deploy, gated production deploy, automatic rollback |
| [`.github/workflows/security.yml`](../../.github/workflows/security.yml) | Dependency, image, SAST, secret and IaC scanning |

## Why the deviation

GitHub only discovers and executes workflow files from `.github/workflows/`. A
workflow placed anywhere else is inert YAML: it would pass review, sit in the
repository, and never run. Since the point of the deliverable is a pipeline that
actually gates merges and deploys, correctness won over directory layout.

Supporting configuration that CI *consumes* does live under `infrastructure/`,
which keeps the spirit of the requested structure:

| Path | Used by |
| --- | --- |
| `infrastructure/security/gitleaks.toml` | `security.yml` → Gitleaks |
| `infrastructure/security/.trivyignore` | `security.yml` → Trivy config scan |
| `infrastructure/docker/*.prod` | `ci.yml` → image build matrix |
| `infrastructure/monitoring/prometheus/**` | `ci.yml` → `promtool check` |
| `infrastructure/scripts/deploy.sh`, `rollback.sh`, `health-check.sh` | `cd.yml` (invoked over SSH) |
| `infrastructure/load-testing/k6/**` | `ci.yml` → `k6 inspect` |

## Required repository configuration

**Secrets** (Settings → Secrets and variables → Actions):

| Secret | Used by | Notes |
| --- | --- | --- |
| `SAMBANOVA_API_KEY` | `ci.yml` | Optional. Tests needing a live LLM skip when absent, so forks still get a meaningful run. |
| `STAGING_SSH_HOST` / `STAGING_SSH_USER` / `STAGING_SSH_KEY` | `cd.yml` | Deploy user must be able to reach the Docker socket. |
| `PROD_SSH_HOST` / `PROD_SSH_USER` / `PROD_SSH_KEY` | `cd.yml` | Same, for production. |
| `SLACK_WEBHOOK_URL` | `cd.yml` | Optional deploy notifications. |

`GITHUB_TOKEN` is provided automatically and is what pushes images to GHCR.

**Environments** (Settings → Environments):

- `staging` — no protection rules; deploys automatically on a push to `main`.
- `production` — add **required reviewers**. This is the approval gate that
  prevents an unattended production deploy. It matters here because migrations
  are forward-only across two migration tools sharing one database, and the
  rollback path for a bad migration is a database restore.

**Branch protection** on `main`: require the `CI status` check. It aggregates
every CI job, so adding or renaming a job does not require editing repository
settings.

## Running the same checks locally

```bash
# What CI runs, minus the container builds
npm ci --ignore-scripts
cd apps/api && npx prisma generate && npx tsc --noEmit && npx vitest run && cd ../..
cd apps/web && npx tsc --noEmit && cd ../..
cd apps/ai   && python -m pytest tests/ && cd ../..

# Infrastructure validation
docker compose -f docker-compose.prod.yml --env-file .env.production config -q
./infrastructure/scripts/render-monitoring-config.sh   # also runs promtool/amtool
shellcheck -e SC1091 infrastructure/**/*.sh
```
