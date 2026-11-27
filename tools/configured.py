#!/usr/bin/env python3
"""Run a Django command with protected configuration, without shell evaluation."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from prepare_release import read_environment

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--env-file", required=True)
parser.add_argument("command", nargs=argparse.REMAINDER)
args = parser.parse_args()
if not args.command:
    parser.error("A Django command is required")
env = {**os.environ, **read_environment(args.env_file)}
env.pop("BM_TESTING", None)
root = Path(__file__).resolve().parents[1]
raise SystemExit(subprocess.call([sys.executable, str(root / "manage.py"), *args.command], cwd=root, env=env))
