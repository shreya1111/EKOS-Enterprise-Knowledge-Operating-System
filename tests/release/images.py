"""Build and smoke-test the four local images without starting a server."""
import subprocess
from pathlib import Path


def docker(*args):
    subprocess.run(["docker", *args], cwd=Path(__file__).resolve().parents[2], check=True)


if __name__ == "__main__":
    for service in ("api", "web", "nginx", "ai"):
        docker("buildx", "build", "--load", "-t", f"ekos-check/{service}:test",
               "-f", f"infrastructure/docker/Dockerfile.{service}.prod", ".")
    run = ["run", "--rm", "--network", "none"]
    docker(*run, "--entrypoint", "node", "ekos-check/api:test", "-e",
           "require('bcrypt');require('@prisma/client');require('fs').accessSync('apps/api/dist/bootstrap/seed.js')")
    docker(*run, "ekos-check/web:test", "nginx", "-t")
    docker(*run, "--add-host", "api:127.0.0.1", "--add-host", "web:127.0.0.1",
           "--add-host", "ai:127.0.0.1", "-e", "PRIMARY_DOMAIN=ekos.invalid",
           "ekos-check/nginx:test", "nginx", "-t")
    docker(*run, "-e", "DATABASE_URL=sqlite:////tmp/import.db", "-e", "HF_HUB_OFFLINE=1",
           "--entrypoint", "python", "ekos-check/ai:test", "-c",
           "from api.main import app;from workers.celery_app import celery_app;assert app.routes")
    print("PASS: offline image checks")
