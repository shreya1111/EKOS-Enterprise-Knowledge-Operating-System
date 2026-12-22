# EKOS Disaster Recovery Plan

Recovery objectives, data classification, and step-by-step procedures for each
loss scenario.

---

## 1. Objectives

| Metric | Target | Basis |
| --- | --- | --- |
| **RTO** (time to restore service) | 2 hours | Restore Postgres + start containers on a prepared host |
| **RPO** (acceptable data loss) | 12 hours | Two Postgres backups per day (02:15 and 14:15 UTC) |
| **RPO with WAL replay** | ~5 minutes | `archive_timeout = 300s`, WAL archive included in each backup |
| **Queue-state RPO** | ~1 second | Redis AOF `appendfsync everysec` |

These are targets for the documented Compose deployment. Meeting them requires
`BACKUP_S3_BUCKET` to be set — with local-only backups, losing the host loses the
backups too and RTO becomes unbounded.

### Recovery time budget

| Step | Typical |
| --- | --- |
| Provision/prepare host, install Docker | 20 min |
| Fetch backups from off-host storage | 10–30 min (size dependent) |
| Restore Postgres | 10–40 min |
| Restore AI storage (documents + vectors) | 10–60 min |
| Start stack, wait for health | 10 min (AI model load dominates) |
| Verify | 15 min |
| **Total** | **~1.5–3 h** |

Neo4j restore is *not* on the critical path — see the data classification below.

---

## 2. Data classification

What actually matters, in priority order. This ordering is the single most
important thing to know during an incident, because it tells you what to restore
first and what you can defer.

| Priority | Data | Store | If lost |
| --- | --- | --- | --- |
| **1** | Users, orgs, permissions, document metadata, chunks, workflows, executions, approvals, audit trail | Postgres | **Unrecoverable.** The platform has no other copy |
| **2** | Original uploaded documents | `ai_storage` volume | **Unrecoverable** unless users still hold the source files |
| **3** | Generated reports | `api_storage` volume | Unrecoverable — the underlying data has moved on |
| **4** | Pending queue jobs, scheduler lease | Redis db 3 | Scheduled triggers fire again on schedule; in-flight executions are lost and must be re-triggered |
| **5** | Vector embeddings | ChromaDB in `ai_storage` | **Rebuildable** by re-embedding. Costs time and CPU, no API spend (local model) |
| **6** | Knowledge graph | Neo4j | **Rebuildable** by re-running Phase 4 extraction. Costs LLM API calls |
| **7** | Metrics, logs, traces | Prometheus / Loki | Expendable. Only affects retrospective analysis |
| **8** | Cache | Redis db 0 | Expendable. Rebuilds on demand |

**Restore priorities 1–3 to recover the business. Priorities 5–6 can be rebuilt
after service is restored**, which is why `backup-all.sh` dumps Postgres first
and treats a Postgres failure as fatal while continuing past any other component
failure.

---

## 3. Backup inventory

```
$BACKUP_ROOT/{daily,weekly,monthly}/<UTC timestamp>/
  MANIFEST.json                     what was captured, sizes, sha256, status
  postgres-ekos-*.dump              custom format, pg_restore-compatible
  postgres-globals-*.sql.gz         roles and memberships
  postgres-migration-state-*.txt    applied migrations, table inventory (plain text)
  postgres-wal-*.tar.gz             WAL segments for point-in-time recovery
  neo4j-*.dump.gz | *.cypher.gz     graph (offline dump or online export)
  chromadb-aistorage-*.tar.gz       vectors + documents + caches
  config-*.tar.gz                   compose, infrastructure/, prisma + alembic migrations
  tls-*.tar.gz                      certificates and DH params
  reports-*.tar.gz                  generated reports
  workflow-definitions-*.json.gz    human-readable secondary copy
  deployed-images-*.txt             container → image → digest map
  *.sha256                          checksum per artefact
$BACKUP_ROOT/daily/LATEST -> most recent
$BACKUP_ROOT/pre-restore/            safety dumps taken by the restore scripts
```

`MANIFEST.json` exists because a restore without it is guesswork: you cannot
otherwise tell whether an archive is complete, which server version produced it,
or whether the file is intact.

`postgres-migration-state-*.txt` is deliberately plain text — during a recovery
the first question is always "which migrations had been applied?", and reading a
file is faster and more reliable than restoring a dump to find out.

---

## 4. Scenario: accidental data deletion

Someone dropped a table, deleted an organisation, or a bad migration destroyed
data. The infrastructure is healthy.

```bash
cd /opt/ekos
C="docker compose -f docker-compose.prod.yml --env-file .env.production"

# 1. STOP THE WRITERS FIRST. Every minute of continued traffic is more data to
#    reconcile, and restoring underneath a live app interleaves restored rows
#    with new ones.
$C stop api api-worker ai ai-worker

# 2. Verify the backup is restorable BEFORE destroying anything
./infrastructure/backup/restore-postgres.sh --latest --dry-run

# 3. Restore into a SCRATCH database and confirm the data is actually there
./infrastructure/backup/restore-postgres.sh --latest --target ekos_verify --force
$C exec postgres psql -U "$POSTGRES_USER" -d ekos_verify \
  -c "SELECT count(*) FROM organizations; SELECT count(*) FROM documents;"

# 4. Only then restore over the live database. This takes its own safety dump of
#    the current state first.
./infrastructure/backup/restore-postgres.sh --latest

# 5. Drop the scratch copy and bring the app back
$C exec postgres psql -U "$POSTGRES_USER" -d postgres -c 'DROP DATABASE ekos_verify'
$C up -d
./infrastructure/scripts/health-check.sh
```

### Point-in-time recovery

To recover to a moment *between* backups (e.g. just before a destructive
statement), use the WAL archive rather than the dump alone:

```bash
# Extract the base backup and the WAL segments
tar -xzf $BACKUP_ROOT/daily/LATEST/postgres-wal-*.tar.gz -C /tmp/wal

# In the restored data directory, create recovery.signal and set:
#   restore_command = 'cp /tmp/wal/%f %p'
#   recovery_target_time = '2026-07-29 13:45:00 UTC'
#   recovery_target_action = 'promote'
```

Postgres replays WAL up to the target and stops. With
`archive_timeout = 300s` the granularity is ~5 minutes.

---

## 5. Scenario: a single datastore is lost

### Postgres volume lost or corrupt

```bash
$C stop api api-worker ai ai-worker
$C down postgres
docker volume rm ekos_postgres_data
$C up -d postgres
# Wait for initdb
until $C exec postgres pg_isready -U "$POSTGRES_USER"; do sleep 3; done

# Recreate roles, then restore
gunzip -c $BACKUP_ROOT/daily/LATEST/postgres-globals-*.sql.gz \
  | $C exec -T postgres psql -U "$POSTGRES_USER" -d postgres
# NOTE: globals are dumped WITHOUT passwords. Reset them from .env.production:
$C exec postgres psql -U "$POSTGRES_USER" -d postgres \
  -c "ALTER USER ekos_monitor PASSWORD '$POSTGRES_EXPORTER_PASSWORD';"

./infrastructure/backup/restore-postgres.sh --latest --force
$C up -d
```

### Redis lost

No restore needed in most cases. Redis holds cache (rebuilds on demand) and
queues (in-flight executions are lost; scheduled triggers fire again).

```bash
$C up -d redis
$C restart api api-worker    # reconnect and re-register workers
```

Confirm exactly one scheduler leader returns:
`sum(ekos_scheduler_leader) == 1` — it re-elects within one 30 s lease TTL.

### Neo4j lost

**Not on the critical path.** Bring the platform up without it; graph and agent
endpoints return 503 while documents, search and chat keep working.

```bash
./infrastructure/backup/restore-neo4j.sh --latest
# or, if no usable backup exists, re-run Phase 4 extraction over the corpus
# (costs LLM API calls, no data is lost permanently)
```

### ChromaDB / AI storage lost

```bash
# Documents are irreplaceable — restore them first, on their own if need be
./infrastructure/backup/restore-chromadb.sh --latest --only documents

# Then the vectors
./infrastructure/backup/restore-chromadb.sh --latest
```

If only the vector index is corrupt, re-running ingestion rebuilds it from the
documents. The restore script stops `ai`/`ai-worker` for you: the embedded index
is held open by the running process, and replacing those files underneath it
corrupts the collection.

---

## 6. Scenario: total host loss

The server is gone. This is the scenario that depends entirely on off-host
backups existing.

```bash
# --- On the new host ---
# 1. Docker + git
curl -fsSL https://get.docker.com | sh

# 2. Fetch the backup set
aws s3 sync "s3://$BACKUP_S3_BUCKET/$BACKUP_S3_PREFIX/daily/<timestamp>/" \
  /var/backups/ekos/daily/<timestamp>/

# 3. Recover the configuration from the backup itself
mkdir -p /tmp/ekos-config
./infrastructure/backup/restore-config.sh \
  --file /var/backups/ekos/daily/<timestamp>/config-*.tar.gz --to /tmp/ekos-config
# (or clone the repository, which is faster if it is reachable)
git clone <repo-url> /opt/ekos && cd /opt/ekos

# 4. Restore .env.production
#    From a secret manager if one is in use, otherwise from the --include-secrets
#    config archive. If neither exists, regenerate secrets and then reset the
#    datastore passwords to match after restoring.
./infrastructure/scripts/generate-secrets.sh   # only if the original is unavailable

# 5. Pin the exact images that were running
cat /var/backups/ekos/daily/<timestamp>/deployed-images-*.txt
# Set IMAGE_TAG (or pull by digest) so you recover the same code, not "latest".

# 6. Start datastores only
docker compose -f docker-compose.prod.yml --env-file .env.production up -d postgres redis neo4j

# 7. Restore in priority order
./infrastructure/backup/restore-postgres.sh \
  --file /var/backups/ekos/daily/<timestamp>/postgres-*.dump --force
./infrastructure/backup/restore-chromadb.sh \
  --file /var/backups/ekos/daily/<timestamp>/chromadb-aistorage-*.tar.gz --force
./infrastructure/backup/restore-config.sh --tls-only \
  --file /var/backups/ekos/daily/<timestamp>/tls-*.tar.gz --force
./infrastructure/backup/restore-neo4j.sh \
  --file /var/backups/ekos/daily/<timestamp>/neo4j-*.gz --force   # deferrable

# 8. Point DNS at the new host, then start everything
./infrastructure/scripts/deploy.sh --tag <recovered-tag> --no-backup
./infrastructure/scripts/health-check.sh
```

### If `.env.production` cannot be recovered

You can still recover the data, but every credential must be reset to match the
newly generated values:

```bash
# Postgres: the dump contains the data; the password comes from the new env file
$C exec postgres psql -U postgres -c "ALTER USER ekos PASSWORD '$POSTGRES_PASSWORD';"
# Neo4j: reset via NEO4J_AUTH on a fresh volume, then restore the graph
# Redis: requirepass comes from the command line, no state to reconcile
```

Rotating `JWT_SECRET` logs out every user — expected and acceptable in a DR
event. `SAMBANOVA_API_KEY` must be re-obtained from the provider.

---

## 7. Scenario: a bad release

See [Runbook → failed deploy](./RUNBOOK.md#failed-deploy). Summary:

```bash
./infrastructure/scripts/rollback.sh --tag <previous>       # code only, safe
./infrastructure/scripts/rollback.sh --with-database        # DESTRUCTIVE
```

Code-only rollback is safe when the migrations in the bad release were
**additive** (new nullable columns, new tables, new indexes) — the old code runs
fine against a slightly newer schema. `rollback.sh` inspects migrations applied in
the last two hours and warns before continuing.

It is **not** safe if a migration added a `NOT NULL` column without a default,
dropped or renamed a column, or tightened a constraint: the old code will fail on
write. Only then use `--with-database`, understanding that it discards every write
since the pre-deploy backup.

---

## 8. Verification after any recovery

```bash
./infrastructure/scripts/health-check.sh
BASE_URL="https://$PRIMARY_DOMAIN" ./infrastructure/scripts/health-check.sh
```

Then confirm by hand:

| Check | How |
| --- | --- |
| Migration state matches the backup | Compare against `postgres-migration-state-*.txt` |
| **13 Alembic `ai_*` tables present** | `health-check.sh` asserts this — a mistaken `prisma migrate dev` is the way they get lost |
| Row counts are plausible | `SELECT count(*) FROM users; organizations; documents; workflows;` |
| Login works | Authenticate as a real user in the UI |
| Documents are downloadable | Fetch one through the UI (proves `ai_storage`) |
| Search returns results | Proves the ChromaDB index loaded |
| Chat answers with citations | Proves RAG + LLM connectivity |
| Graph explorer loads | Proves Neo4j (or shows the expected 503 if deferred) |
| A workflow executes | Trigger one manually; proves queues and workers |
| Exactly one scheduler leader | `sum(ekos_scheduler_leader) == 1` |
| Metrics flowing | Grafana overview dashboard populated |

---

## 9. Testing this plan

An untested backup is a hypothesis. The automated drill runs weekly:

```
# infrastructure/backup/crontab
0  4 * * 0  restore-postgres.sh --latest --target ekos_restore_drill --force
30 4 * * 0  DROP DATABASE ekos_restore_drill
```

It restores the latest dump into a throwaway database, proving the dumps are
readable and complete without touching production.

### Quarterly manual drill

The automated drill does not exercise the parts most likely to fail under
pressure: finding the backups, recovering the configuration, and the sequencing
above.

1. Provision a scratch host.
2. Recover **only from off-host backups** — no access to the production host.
3. Time each step and compare against the RTO budget in §1.
4. Record what was missing or unclear, and fix this document.

The most common findings in a first drill are: `.env.production` was never backed
up anywhere retrievable, `BACKUP_S3_BUCKET` was empty, or nobody knew which
`IMAGE_TAG` had been running. All three are addressed by the artefacts above —
verify they are actually populated.

---

## 10. Escalation

| Situation | Action |
| --- | --- |
| Postgres data loss with no usable backup | Stop. Do not write to the volume. Engage a Postgres specialist — filesystem-level recovery may still be possible |
| Ransomware / suspected compromise | Do **not** restore into the same environment. Rebuild on clean infrastructure, rotate every secret, and treat backups as suspect from before the intrusion window |
| Restore verification fails repeatedly | Restore an older tier (`weekly/`, `monthly/`) — retention keeps 7 daily, 4 weekly, 12 monthly |
| Off-host backups also missing | The knowledge graph and vectors are rebuildable from documents; documents and Postgres are not. Recover whatever users still hold locally |

---

## Related documents

- [Deployment Guide](./DEPLOYMENT_GUIDE.md)
- [Runbook](./RUNBOOK.md)
- [Troubleshooting](./TROUBLESHOOTING.md)
- [Architecture](./ARCHITECTURE_PRODUCTION.md)
