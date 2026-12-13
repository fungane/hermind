#!/usr/bin/env python3
"""Consistent backup of hermind databases: SQLite online-backup API, integrity_check, newest N kept.

Usage: backup.py [--keep 7] [--dest DIR] DB [DB ...]
Exit code 1 if any database fails the integrity check (the bad copy is discarded and older backups are kept).
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db_backup import BackupError, archive_database  # noqa: E402


def backup_one(src: Path, dest: Path, keep: int) -> bool:
    try:
        print(archive_database(src, dest, keep, stamp=time.strftime("%Y%m%d-%H%M")))
    except (BackupError, OSError) as exc:
        print(f"FAILED backup for {src}: {exc}", file=sys.stderr)
        return False
    return True


def _keep(value: str) -> int:
    try:
        n = int(value)
    except ValueError:
        n = 0
    if n < 1:
        raise argparse.ArgumentTypeError(f"{value!r} is not a whole number of backups to keep (1 or more)")
    return n


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("dbs", nargs="+")
    p.add_argument("--keep", type=_keep, default=7, help="how many of the newest backups to keep (1 or more, default 7)")
    old, new = Path.home() / "backups" / "decision-memory", Path.home() / "backups" / "hermind"
    p.add_argument("--dest", default=str(old if old.exists() and not new.exists() else new))
    a = p.parse_args()
    results = []
    for d in a.dbs:
        if not Path(d).exists():
            print(f"backup.py: database not found: {d}", file=sys.stderr)
            results.append(False)
            continue
        results.append(backup_one(Path(d).resolve(), Path(a.dest), a.keep))
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
