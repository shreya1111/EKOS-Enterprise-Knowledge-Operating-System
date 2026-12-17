"""Offline Gitleaks and sensitive path review of all locally reachable refs."""
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def capture(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def main():
    # Report paths only. Never dump source lines or matched values.
    sensitive = re.compile(
        r"(^|/)(\.env(?!.*(example|sample))[^/]*|uploads?|datasets?|logs?|backups?|chroma_data)(/|$)"
        r"|\.(log|pem|p12|key|sqlite3?|dump|pdf|docx?|xlsx?|csv|parquet|jsonl)$", re.I)
    seen = set()
    for commit in capture("git", "rev-list", "--all", "--reverse").splitlines():
        for path in capture("git", "ls-tree", "-r", "--name-only", commit).splitlines():
            if path not in seen and sensitive.search(path):
                print("Review", commit[:10], path, flush=True)
                seen.add(path)
    gitdir = Path(capture("git", "rev-parse", "--absolute-git-dir"))
    if not (gitdir / "objects").exists():
        raise SystemExit("Use a standalone clone with full history")
    container = capture("docker", "create", "--network", "none",
                        "zricethezav/gitleaks:v8.24.3", "git", "--redact=100",
                        "--log-opts=--all", "--report-path=/tmp/report.json",
                        "--no-banner", "/tmp/repo")
    try:
        subprocess.run(["docker", "cp", str(gitdir), container + ":/tmp/repo"], check=True)
        capture("docker", "start", container)
        status = int(capture("docker", "wait", container))
        with tempfile.TemporaryDirectory() as tmp:
            import json
            report = Path(tmp) / "report.json"
            capture("docker", "cp", container + ":/tmp/report.json", str(report))
            for hit in json.loads(report.read_text(encoding="utf8")) or []:
                print(hit["RuleID"], hit["Commit"][:10], hit["File"], hit["StartLine"])
        if status:
            raise SystemExit(status)
    finally:
        capture("docker", "rm", "-f", container)


if __name__ == "__main__":
    main()
