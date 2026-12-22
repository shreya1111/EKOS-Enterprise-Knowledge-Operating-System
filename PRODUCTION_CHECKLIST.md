# EKOS release gates

Record the exact commit, environment, time and evidence for each gate. Keep real users out until all applicable gates pass.

- [ ] Review the branch diff, scan the current tree and historical logs for credentials, rotate any exposures and retain an encrypted backup.
- [ ] Run the preflight against the actual environment. Verify the provider contract, privacy policy, model availability, domain, allowed origins and outbound notifications.
- [ ] Build every image on the target architecture. Check OS, JavaScript and Python dependencies and image vulnerabilities. Pin approved release digests.
- [ ] Start a clean database and separately exercise an upgrade from a sanitized snapshot. Verify Prisma status, Alembic head, document tables and role grants. Repeat startup without duplicate rows.
- [ ] Validate gateway configuration, HTTPS trust, redirect, renewal, proxy headers, rate limits and absence of publicly reachable internal ports.
- [ ] Register two users in different organizations. Check sign-in, wrong credentials, session refresh, expired tokens, logout, account suspension and revoked membership. Confirm the browser cookie is Secure and HttpOnly.
- [ ] Use owner, manager, employee and viewer accounts. Test denied reads and writes across organizations, including document IDs, teams, roles, chat sessions, search, exports, agent tools, events and graph nodes. Confirm no cross-tenant cache hits.
- [ ] Upload synthetic TXT, PDF and spreadsheet files. Verify type, size and empty-file handling, durable storage, Celery consumption, parsing, chunking, embedding count and persisted Chroma results. Restart and repeat retrieval.
- [ ] Test search, filtered search, cited RAG answers, streaming and cancellation with an approved provider. Verify graph extraction, neighbors, paths and agent planning on Neo4j. Test model and provider outages.
- [ ] Exercise BullMQ workflows, approval, retry, scheduler leadership, reports, downloads and enabled notification channels. Verify duplicate delivery handling.
- [ ] Inspect readiness JSON and logs. Test graceful shutdown, process restarts, storage exhaustion, concurrency and dependency failure. Confirm alert delivery.
- [ ] Restore a backup onto an isolated host. Compare tenant counts and document hashes. Test rollback and record recovery time.
