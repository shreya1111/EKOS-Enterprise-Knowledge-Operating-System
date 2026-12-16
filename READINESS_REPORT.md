# EKOS deployment readiness audit

16 December 2026 · deployment-readiness · based on ekos-readiness at bd67c0c

**Release decision — hold.** This branch is prepared for further integration testing. No application was deployed, no hosting resources were created, and no production data was used. The working copy is an isolated checkout. The original development directory and main branch were preserved.

## Evidence

| Check | Observed result | Boundary |
|---|---|---|
| Node 24 and npm clean install, Prisma generation and validation | Passed | Windows development environment |
| Turbo production builds | 6 of 6 passed | Includes Vite React and Express TypeScript. Vite warned about plugins and bundle size. |
| Vitest | 97 API and 1 web passed | Shared package test scripts are placeholders. The web test renders the app. Redis connection warnings occurred in API tests. |
| Lint | 6 tasks passed, 9 web warnings | Includes hook dependencies and loose types |
| Python 3.11 | 163 passed, 4 failed, 12 setup errors, 10 skipped, 14 warnings across 189 tests | Offline model cache, SQLite, embedded Chroma. The test run is red. |
| API and worker imports | 64 FastAPI routes and 6 named Celery tasks registered | Import checks do not prove dependency readiness. |
| Authentication | Signed Node access token accepted by Python. HTTP registration, login, wrong password, cookie flags, token rotation, replay, logout and inactive account tests passed. | Express persistence mocked. No browser cookie or live session database verification. |
| Tenant and permission tests | Express membership and role checks, organization URL/header disagreement, foreign team lookup and SQLite Python membership checks passed | Limited paths and roles. Full tenant isolation remains a release gate. |
| Local document pipeline | FastAPI rejected unauthorized organization headers. Two synthetic organizations uploaded and processed TXT data with BAAI/bge-large-en-v1.5, stored vectors and returned the correct tenant's document for the same query | SQLite and embedded Chroma. Queue submission intercepted and Celery executed eagerly. No live Redis delivery. |
| SQL | Prisma SQL, PostgreSQL dialect Alembic output and document DDL executed in PGlite, 35 public tables including migration bookkeeping | In-memory SQL check only. Document DDL excluded a duplicate enum already created by Alembic. Corrected Python chat role casing. SQLite is unsuitable for the original PostgreSQL migration defaults. |
| Infrastructure | All 3 Compose files rendered. Seven Dockerfiles reviewed and local COPY paths checked. Bash syntax checks passed. Fixture secret generator produced 10 values. Preflight rejected placeholders and accepted synthetic configuration. | No running Docker Engine on either available context. No image build, startup, TLS or network proof. Linux dependency dry run resolved 248 packages. |
| Repository hygiene | Staged filenames and common credential patterns checked. Only example env files tracked. | The checker excludes the lockfile from its token regex. Its single manual scan hit was an integrity hash. No history rewrite or comprehensive historical secret certification. |

## Fixes in this branch

- Removed fallback signing secrets and enforced separate keys. Refresh tokens have unique IDs, digest storage, expiry-based sessions and one-time consumption. Old sessions require login. Added HTTPS origin checks and tightened active membership and resource checks.
- Fixed missing role initialization, separate migration ownership, Alembic database selection and production document table initialization. Removed demo credentials and made demo seeding development-only.
- Corrected Celery task signatures and JSON handoff. Replaced serialized Python object caches with JSON and NumPy data, limited reads during upload and redacted internal production error responses. Embedding loading is deferred.
- Updated container workspace dependencies, proxy bootstrap permissions, per-service configuration, health dependencies, private networking and persistence. The production vector server uses a shared authenticated Chroma index. Previous embedded indexes require reindexing. Disabled API proxy caching and removed the unused required Grafana upstream.
- Added configuration and index checks, synthetic test coverage, release gates and a manual deployment and recovery runbook.

## Remaining release gates

1. All four failures are in test_phase4_graph_api.py covering graph build, search, neighborhood, paths and tenant isolation. All 12 setup errors come from test_phase4_agents.py requiring Neo4j. The isolated run intentionally used an unavailable endpoint. Retest with disposable Neo4j. Treat these features as unverified.
2. Ten real-data RAG tests skipped. Other RAG tests include mocks. Test the configured SambaNova model, citations, streaming, real Redis cache, populated PostgreSQL, graph extraction and remote Chroma. Some pre-existing HTTP tests allow authorization errors and therefore cannot prove success.
3. Build and run the stack on a separate test host. Check clean installation, upgrade, role initialization, Chroma client/server compatibility, graceful termination, queue delivery, restart persistence, report access, notifications, TLS renewal and backup restore. Validate real PDF, office and scanned documents. Optional PaddleOCR was unavailable.
4. Complete browser workflows, load tests, dependency and container vulnerability review and a historical secret review. Previous repository history includes API logs. Treat backups, cached text, model data and logs as private. Validate role changes and revoked access across every endpoint.
5. The five requested guides are at the root. Start with DEPLOYMENT.md and record evidence against PRODUCTION_CHECKLIST.md. No external API keys are included.

The Python suite is defined by apps/ai/pytest.ini. Standalone live diagnostic scripts and infrastructure load generators were not executed against any running installation.
