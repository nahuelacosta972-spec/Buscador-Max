#!/usr/bin/env python3
"""Restore ONLY into a NEW empty PostgreSQL database and empty mounted library."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from backup import initialize, digest, pg_environment

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", required=True, help="Configuration for NEW isolated targets")
    parser.add_argument("--backup", required=True)
    args = parser.parse_args()
    initialize(args.env_file)
    from django.db import connection
    from django.conf import settings
    from core.images import storage_lock
    if connection.vendor != "postgresql" or connection.introspection.table_names():
        raise ValueError("Restore requires a NEW EMPTY PostgreSQL database")
    source = Path(args.backup).resolve(strict=True)
    manifest = json.loads((source / "manifest.json").read_text())
    if manifest.get("format") != 1 or set(manifest["sha256"]) != {"database.dump", "library.tar"}:
        raise ValueError("Unsupported backup manifest")
    for name, expected in manifest["sha256"].items():
        if (source / name).is_symlink() or digest(source / name) != expected:
            raise ValueError("Backup checksum mismatch")
    with storage_lock() as root:
        if any(p.name != ".write.lock" for p in root.iterdir()):
            raise ValueError("Restore library is not empty; nothing replaced")
        with tarfile.open(source / "library.tar") as archive:
            total = 0
            for member in archive.getmembers():
                if not member.isfile() or not re.fullmatch(r"[a-f0-9]{32}/[a-f0-9]{64}(?:\.thumb)?\.webp", member.name):
                    raise ValueError("Unsafe backup member")
                total += member.size
            if total > settings.BM_LIBRARY_LIMIT:
                raise ValueError("Backup exceeds configured library limit")
            import shutil
            if shutil.disk_usage(root).free - total < settings.BM_DISK_RESERVE:
                raise ValueError("Not enough storage for restore")
            archive.extractall(root, filter="data")
            for entry in root.rglob("*"):
                entry.chmod(0o700 if entry.is_dir() else 0o600)
        subprocess.run(["pg_restore", "--dbname", settings.DATABASES["default"]["NAME"], "--single-transaction", "--exit-on-error", "--no-owner", "--no-privileges", str(source / "database.dump")],
                       env=pg_environment(), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("RESTORE_OK: new isolated targets restored. Verify content before any activation.")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Restore stopped: " + type(error).__name__ + ". Partial files preserved; existing targets are never cleared.", file=sys.stderr)
        sys.exit(1)
