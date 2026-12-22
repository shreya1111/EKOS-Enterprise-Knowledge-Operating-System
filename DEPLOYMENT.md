# Operator deployment runbook

These are commands for the operator to run later. Docker runtime, certificate issuance, restore and external integrations are unverified. Start with an isolated staging host, synthetic data and a staging domain. Restrict application traffic until the checklist passes. Use a separate host for production because volume names are fixed.

## Prepare the release

Use Linux with Compose v2, Bash, Python 3, OpenSSL, curl and Git. Point DNS to the intended host. Only Nginx should receive public HTTP and HTTPS traffic. Back up any existing installation first.

~~~bash
git clone --branch deployment-readiness --single-branch https://github.com/shreya1111/EKOS-Enterprise-Knowledge-Operating-System.git ekos
cd ekos
umask 077
test ! -e .env.production && cp .env.production.example .env.production
bash infrastructure/scripts/generate-secrets.sh
chmod 600 .env.production
nano .env.production
~~~

Follow ENVIRONMENT_VARIABLES.md. Replace the domain, certificate email, both CORS origins and provider key. Confirm model availability and configure notification channels. Keep the migration owners at one replica each. Protect the generator's backup file. Use the same Bash session in the repository root for the remaining commands.

~~~bash
export GIT_COMMIT="$(git rev-parse HEAD)"
export IMAGE_TAG="$GIT_COMMIT"
dc() { docker compose --env-file .env.production -f docker-compose.prod.yml "$@"; }
python3 infrastructure/scripts/preflight.py
dc config --quiet
dc build --pull api ai web nginx
dc up -d --pull missing --wait --wait-timeout 900 postgres redis neo4j chromadb
dc up -d --pull never --wait --wait-timeout 1200 api ai api-worker ai-worker web nginx
dc ps -a
dc exec -T api sh -c 'cd /app/apps/api && npx --no-install prisma migrate status'
dc exec -T ai alembic current
dc exec -T ai alembic heads
dc exec -T nginx nginx -t
dc exec -T api curl -fsS http://localhost:4000/health/ready
dc exec -T api-worker curl -fsS http://localhost:4001/health/live
dc exec -T ai curl -fsS http://localhost:8000/health/ready
dc exec -T ai-worker celery -A workers.celery_app inspect ping
~~~

Stop on any failure. Workers reuse the locally built images. Prisma deploy and roles-only bootstrap run in api. Alembic upgrade and initialization of missing document tables run in ai. Existing tables created outside Alembic require schema reconciliation on a copy first. Never stamp an unknown database or use reset, migrate dev or the demo seed against production. If upgrading an embedded Chroma installation, preserve the old index and reindex original files into the new server before cutover.

## HTTPS

Nginx bootstraps a temporary self-signed certificate. Keep users out until verification succeeds. HTTP-01 requires public access to the challenge path on port 80. Use plain unquoted hostname and email values in the env file.

~~~bash
domain=$(sed -n 's/^PRIMARY_DOMAIN=//p' .env.production)
email=$(sed -n 's/^CERTBOT_EMAIL=//p' .env.production)
dc --profile tls run --rm --no-deps --entrypoint certbot certbot certonly --webroot -w /var/www/certbot --agree-tos --non-interactive --email "$email" --cert-name "$domain" -d "$domain"
sync_cert() {
  dc exec -T nginx sh -ec 'for f in fullchain.pem privkey.pem chain.pem; do cp -L "/etc/nginx/ssl/live/$PRIMARY_DOMAIN/$f" "/etc/nginx/ssl/live/ekos/$f"; done; chmod 600 /etc/nginx/ssl/live/ekos/privkey.pem; nginx -t && nginx -s reload'
}
sync_cert
curl -fsS "https://$domain/health"
curl -fsS "https://$domain/health/ai"
dc --profile tls run --rm --no-deps --entrypoint certbot certbot renew --dry-run
~~~

Schedule the following in a protected host script with the same working directory, dc and sync_cert functions and release variables. Run twice daily, monitor failures and check certificate expiry independently.

~~~bash
dc --profile tls run --rm --no-deps --entrypoint certbot certbot renew --quiet && sync_cert
~~~

## Backup and recovery

Before every upgrade and on a regular schedule, drain writes and jobs. The following is a maintenance-window backup. Keep the archives and secrets encrypted off-host. Archive only trusted volumes. Protect private keys separately.

~~~bash
umask 077
backup="$HOME/ekos-backups/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup"
git rev-parse HEAD > "$backup/revision"
dc stop nginx api-worker ai-worker api ai
dc exec -T postgres sh -ec 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup/postgres.dump"
dc exec -T postgres pg_restore -l < "$backup/postgres.dump" > "$backup/catalog"
dc stop neo4j chromadb redis
for v in neo4j_data chromadb_data redis_data ai_storage api_storage nginx_ssl; do
  docker run --rm -v "ekos_$v:/data:ro" -v "$backup:/out" alpine:3.21 tar -C /data -czf "/out/$v.tar.gz" .
done
(cd "$backup" && sha256sum postgres.dump *.tar.gz > SHA256SUMS)
dc up -d --wait --wait-timeout 1200
~~~

Restore only on a clean, isolated host with empty volumes, matching software revision and protected configuration. Set backup to the absolute archive directory and define dc as above. Inspect pending jobs before allowing outbound traffic. Replaying Redis jobs could duplicate messages. Keep the same database user and credentials.

~~~bash
(cd "$backup" && sha256sum -c SHA256SUMS)
dc build api ai web nginx
dc up -d --wait postgres
dc exec -T postgres sh -ec 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$backup/postgres.dump"
for v in neo4j_data chromadb_data redis_data ai_storage api_storage nginx_ssl; do
  docker volume create "ekos_$v"
  docker run --rm -v "ekos_$v:/data" -v "$backup:/in:ro" alpine:3.21 sh -ec 'test -z "$(ls -A /data)" && tar -C /data -xzf "$1"' sh "/in/$v.tar.gz"
done
dc up -d --wait --wait-timeout 1200
~~~

Verify row counts, file hashes, graph ownership, search results, sessions and job queues against the backup. For rollback, restore a matching snapshot on an isolated host and validate it before switching traffic. A source-code rollback alone cannot undo schema changes.
