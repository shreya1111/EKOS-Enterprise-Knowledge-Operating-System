"""Check rendered production settings without contacting the Docker daemon."""
import argparse
import json
from pathlib import Path
import subprocess
from urllib.parse import urlparse

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--template", action="store_true", help="structure only, no secret checks")
template = parser.parse_args().template
env = ".env.production.example" if template else ".env.production"
cmd = ["docker", "compose", "--env-file", env, "-f", "docker-compose.prod.yml", "config", "--format", "json"]
result = subprocess.run(cmd, cwd=root, capture_output=True)
if result.returncode:
    raise SystemExit("Compose configuration invalid. Run config --quiet to diagnose.")
services = json.loads(result.stdout)["services"]
errors = []

def check(ok, label):
    if not ok:
        errors.append(label)

for name in "api api-worker ai ai-worker postgres redis neo4j chromadb web nginx".split():
    service = services[name]
    check(service.get("restart") == "unless-stopped", name + " restart")
    check(name == "nginx" or service.get("healthcheck"), name + " healthcheck")
    check(name == "nginx" or not service.get("ports"), name + " published ports")
    if "build" in service:
        check((root / service["build"]["dockerfile"]).is_file(), name + " Dockerfile")
    if name in ("api", "ai"):
        check(service["deploy"]["replicas"] == 1, name + " migration owner count")
    if name in ("api", "ai", "api-worker", "ai-worker"):
        e = service["environment"]
        check(e["RUN_MIGRATIONS"] == str(name in ("api", "ai")).lower(), name + " migrations")
        check(urlparse(e["DATABASE_URL"]).hostname == "postgres", name + " PostgreSQL")
        check(urlparse(e["REDIS_URL"]).hostname == "redis", name + " Redis")
api = services["api"]["environment"]
ai = services["ai"]["environment"]
check(api["JWT_SECRET"] == ai["SECRET_KEY"], "access key mismatch")
check("JWT_REFRESH_SECRET" not in ai and "SAMBANOVA_API_KEY" not in api, "secret scope")
check(ai["CHROMA_HOST"] == "chromadb" and ai["NEO4J_URI"] == "bolt://neo4j:7687", "AI stores")
check(ai["CHROMA_AUTH_TOKEN"] == services["chromadb"]["environment"]["CHROMA_SERVER_AUTHN_CREDENTIALS"], "vector token mismatch")
if not template:
    domain = services["nginx"]["environment"]["PRIMARY_DOMAIN"]
    check(domain and not domain.endswith("example.com"), "PRIMARY_DOMAIN")
    for key, val in [("CORS_ORIGIN", api["CORS_ORIGIN"]), ("CORS_ORIGINS", ai["CORS_ORIGINS"])]:
        check(val == "https://" + domain, key)
    secrets = [api["JWT_SECRET"], api["JWT_REFRESH_SECRET"], api["WEBHOOK_TRIGGER_SECRET"],
               ai["CHROMA_AUTH_TOKEN"], ai["NEO4J_PASSWORD"], urlparse(api["DATABASE_URL"]).password,
               urlparse(api["REDIS_URL"]).password]
    check(all(v and len(v) >= 32 and "CHANGE_ME" not in v for v in secrets), "weak or missing service secrets")
    check(len(set(secrets)) == len(secrets), "duplicate service secrets")
    check(ai["SAMBANOVA_API_KEY"] and "CHANGE_ME" not in ai["SAMBANOVA_API_KEY"], "SAMBANOVA_API_KEY")
if errors:
    raise SystemExit("Check failed: " + ", ".join(errors))
print("Template structure verified" if template else "Configuration checks passed. Runtime tests still required.")
