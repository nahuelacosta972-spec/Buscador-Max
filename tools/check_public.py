#!/usr/bin/env python3
"""Additional publication guard; it does not replace human review of the complete diff."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
names = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT).decode().split("\0")
forbidden = {"data", "media", "uploads", "backups", "secrets", "logs", ".venv", "node_modules"}
failures = []
for name in filter(None, names):
    path = Path(name)
    if set(path.parts) & forbidden or (path.name.startswith(".env") and path.name != ".env.example"):
        failures.append((name, "private path"))
        continue
    full = ROOT / path
    if not full.is_file():
        continue
    if full.is_symlink():
        failures.append((name, "symlink"))
        continue
    if full.suffix in {".png", ".webp"}:
        continue  # Images require visual review.
    value = full.read_text(errors="replace")
    patterns = [r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"bm_[A-Za-z0-9_-]{35,}",
                r"gh[pousr]_[A-Za-z0-9_]{30,}", r"sk-(?:live|proj)-[A-Za-z0-9_-]{20,}"]
    for pattern in patterns:
        if re.search(pattern, value):
            failures.append((name, "possible secret"))
    if not name.startswith("tests/"):
        # Examples use hostname placeholders; loopback/documentation fixtures live in tests only.
        if re.search(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])", value):
            failures.append((name, "literal address requires review"))
if failures:
    for name, reason in failures:
        print(f"BLOCKED: {name}: {reason}")
    raise SystemExit(1)
print(f"PUBLICATION_GUARD_OK: {len(list(filter(None, names)))} files; manual review still required")
