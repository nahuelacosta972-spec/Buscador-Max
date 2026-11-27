#!/usr/bin/env python3
"""Create a consistent DB/library backup without restarting any service."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from prepare_release import read_environment

def pg_environment():
    from django.conf import settings
    config = settings.DATABASES["default"]
    return {**os.environ, "PGHOST": str(config["HOST"]), "PGPORT": str(config["PORT"] or 5432),
        "PGUSER": config["USER"], "PGPASSWORD": config["PASSWORD"], "PGDATABASE": config["NAME"]}

def initialize(env_file):
    os.environ.update(read_environment(env_file))
    os.environ.pop("BM_TESTING", None)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "buscadormax.settings")
    import django
    django.setup()

def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024**2), b""):
            result.update(chunk)
    return result.hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", required=True)
    parser.add_argument("--output", required=True, help="New private directory outside the checkout and library")
    args = parser.parse_args()
    initialize(args.env_file)
    from django.db import connection
    from core.images import storage_lock
    from django.conf import settings
    if connection.vendor != "postgresql":
        raise ValueError("PostgreSQL required")
    output = Path(args.output).absolute()
    source = Path(__file__).resolve().parents[1]
    library = settings.BM_LIBRARY_ROOT.resolve()
    if output.exists() or output.is_symlink() or source in output.parents or library in output.parents or output == library:
        raise ValueError("Backup target must be a new private directory outside code and library")
    output.mkdir(parents=True, mode=0o700)
    os.chmod(output, 0o700)
    with storage_lock() as root:
        subprocess.run(["pg_dump", "--format=custom", "--file", str(output / "database.dump")], env=pg_environment(), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with tarfile.open(output / "library.tar", "w") as archive:
            for file in sorted(root.rglob("*")):
                if file.name == ".write.lock":
                    continue
                if file.is_symlink():
                    raise ValueError("Library contains symlinks")
                if file.is_file():
                    archive.add(file, arcname=str(file.relative_to(root)), recursive=False)
    files = {name: digest(output / name) for name in ["database.dump", "library.tar"]}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source).decode().strip() if (source / ".git").exists() else "packaged-release"
    (output / "manifest.json").write_text(json.dumps({"format": 1, "revision": revision, "sha256": files}, indent=2) + "\n")
    for file in output.iterdir():
        file.chmod(0o600)
    print("BACKUP_OK: database, library and manifest written. Restore rehearsal required.")

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Backup stopped: " + type(error).__name__ + ". Partial output preserved; do not use without manifest verification.", file=sys.stderr)
        sys.exit(1)
