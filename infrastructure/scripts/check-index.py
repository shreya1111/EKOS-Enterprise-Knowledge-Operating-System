"""Check the Git index for accidental artifacts and likely credentials.

Only paths are printed. This is a guardrail, not a full history or entropy scan.
"""
from pathlib import Path
import re
import subprocess

root = Path(__file__).resolve().parents[2]
files = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
artifacts = re.compile(r"(^|/)(uploads|datasets|logs|backups|__pycache__|venv|\.venv|node_modules|storage/documents)/|\.(pdf|xlsx?|docx?|csv|parquet|safetensors|pt|pkl|pem|key|pfx|p12|log|db|sqlite3?|dump|zip|tgz|gz|pyc)$", re.I)
bad = []
for name in filter(bool, files):
    base = Path(name).name
    if artifacts.search(name) or (base.startswith(".env") and base not in {".env.example", ".env.production.example"}):
        bad.append(name)
pattern = r"(gh[pousr]_[a-zA-Z0-9]{30}|github_pat_[a-zA-Z0-9_]{50}|AKIA[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|eyJ[A-Za-z0-9_-]{12,}\.eyJ[A-Za-z0-9_-]{10,}\.|sk-[A-Za-z0-9_-]{28,}|(postgresql|redis)://[^ /]+:[a-zA-Z0-9_-]{16,}@)"
scan = subprocess.run(["git", "grep", "--cached", "-IlE", pattern, "--", ".", ":!package-lock.json"], cwd=root, capture_output=True, text=True)
if scan.returncode not in (0, 1):
    raise SystemExit("Unable to scan index")
bad.extend(scan.stdout.splitlines())
if bad:
    raise SystemExit("Review before push\n" + "\n".join(sorted(set(bad))))
print("No matching artifacts or credential patterns in the index")
