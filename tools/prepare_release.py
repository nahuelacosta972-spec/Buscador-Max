#!/usr/bin/env python3
"""Prepare dependencies and verify a NEW release, without migrating or starting services."""
import argparse
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

def read_environment(path):
    path = Path(path).resolve(strict=True)
    mode = path.stat().st_mode
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise ValueError("Configuration file must be private (mode 0600)")
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep or not key.startswith("BM_"):
            raise ValueError("Only BM_NAME=value entries are accepted")
        values[key] = value  # Literal values; no shell interpolation, quoting or execution.
    return values

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", required=True)
    parser.add_argument("--target", required=True, help="New absolute directory outside the source checkout")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    target = Path(args.target).absolute()
    if target.exists() or target.is_symlink() or source == target or source in target.parents:
        raise ValueError("Target must be a NEW directory outside source; existing paths are never replaced")
    env_file = Path(args.env_file).resolve(strict=True)
    if env_file == source or source in env_file.parents:
        raise ValueError("Installation configuration must be outside the checkout")
    env = {**os.environ, **read_environment(env_file)}
    env.pop("BM_TESTING", None)
    subprocess.run([sys.executable, str(source / "tools/check_public.py")], cwd=source, check=True)
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=source).decode().split("\0")
    if not paths or "manage.py" not in paths:
        raise ValueError("Use a committed release checkout")
    target.mkdir(mode=0o750, parents=True)
    for name in filter(None, paths):
        item = source / name
        if item.is_symlink() or not item.is_file():
            raise ValueError("Release contains unsupported filesystem objects")
        output = target / name
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, output)
    subprocess.run([sys.executable, "-m", "venv", str(target / ".venv")], check=True)
    python = str(target / ".venv/bin/python")
    subprocess.run([python, "-m", "pip", "install", "--require-hashes", "-r", str(target / "requirements.lock")], check=True)
    subprocess.run([python, "-m", "pip", "check"], check=True)
    for command in [["check"], ["preflight"], ["migrate", "--plan"]]:
        subprocess.run([python, "manage.py", *command], cwd=target, env=env, check=True)
    (target / "PREPARED").write_text("Prepared only. No migrations, restart, network or service changes performed.\n")
    print("PREPARED: review migration plan and backup before activation.")

if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print("Preparation stopped: " + type(error).__name__, file=sys.stderr)
        sys.exit(1)
