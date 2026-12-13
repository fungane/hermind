"""One backup routine for Hermind databases, built on SQLite's online backup (``Connection.backup``).

It copies everything a new reader would see, including what is still in the write-ahead log: it needs no checkpoint
and waits for no reader (a checkpoint stops at the oldest open read transaction, so a copy of the main file can miss
the newest notes; the online backup does not). The copy is checked with ``PRAGMA integrity_check``, made owner-only,
keeps an encrypted database encrypted with the same key, and leaves no file behind when it fails.

Used by ``import_core`` (import and revert) and ``store_schema`` (the copy made before a schema upgrade). Standard
library only.
"""

from __future__ import annotations

import contextlib
import glob
import hashlib
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

try:
    from . import dbdriver
except ImportError:  # loaded as a top-level module (hermind_cli.py from a checkout, tests, tools/)
    import dbdriver


class BackupError(Exception):
    """The copy could not be made (nothing is left behind)."""


@dataclass
class Backup:
    path: Path
    removed: int = 0          # older copies of the same kind that were deleted to keep only the newest ones


_STAMP_END = re.compile(r"(\d{8}-\d{6})(?:-(\d+))?$")
_SEQ_WIDTH = 3


def _order_key(p: Path):
    """Backups sort in the order they were made: UTC-free local stamp, then the counter for copies made in the same
    second. Names that do not end in a stamp (made by hand) sort first, among themselves by modification time."""
    m = _STAMP_END.search(p.name)
    if m:
        return (1, m.group(1), int(m.group(2) or 0), 0.0)
    try:
        return (0, "", 0, p.stat().st_mtime)
    except OSError:
        return (0, "", 0, 0.0)


def _reserve(db: Path, prefix: str, now: float) -> Path:
    """Create the (empty, owner-only) destination file under a name no other copy has: the name is
    ``<db>.<prefix>-<YYYYmmdd-HHMMSS>-<NNN>``. The counter continues after the highest one already used in that second
    (a pruned copy's number is never reused), so copies made in one second still sort in the order they were made."""
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    stem = f"{db.name}.{prefix}-{stamp}-"
    counter = re.compile(rf"{re.escape(stem)}(\d+)")
    seen = [int(m.group(1)) for p in db.parent.iterdir() if (m := counter.fullmatch(p.name))]
    for seq in range(max(seen, default=0) + 1, 10 ** _SEQ_WIDTH):
        dst = db.with_name(f"{stem}{seq:0{_SEQ_WIDTH}d}")
        try:
            fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        os.close(fd)
        return dst
    raise BackupError(f"too many backups of {db.name} in one second")


def _copy(src, dst) -> None:
    """The online backup itself (one place to look at, and to replace in a test that simulates a failure)."""
    src.backup(dst)


def _integrity(conn) -> str:
    return conn.execute("PRAGMA integrity_check").fetchone()[0]


def copy_snapshot(db: Path, dst: Path, *, key: str | None = None) -> None:
    """Copy committed data into a fresh, private file reserved by the caller. Remove it if the copy fails."""
    try:
        plain = dbdriver.is_plaintext_file(db)
        key = None if plain is not False else (key if key is not None else dbdriver.key_from_env())
        if plain is False and key is None:
            raise BackupError(f"{db.name} is encrypted or unreadable: set HERMIND_DB_KEY_FILE (or HERMIND_DB_KEY) if encrypted")
        with contextlib.closing(dbdriver.connect(f"{db.resolve().as_uri()}?mode=ro", key, use_env=False, uri=True)) as src:
            with contextlib.closing(dbdriver.connect(str(dst), key, use_env=False)) as copy:
                _copy(src, copy)
                verdict = _integrity(copy)
                if verdict != "ok":
                    raise BackupError(f"the copy of {db.name} failed its integrity check: {verdict}")
        dst.chmod(0o600)
        for suffix in ("-wal", "-shm"):
            dst.with_name(dst.name + suffix).unlink(missing_ok=True)
    except BaseException as exc:
        for suffix in ("", "-wal", "-shm", "-journal"):
            with contextlib.suppress(OSError):
                dst.with_name(dst.name + suffix).unlink(missing_ok=True)
        if isinstance(exc, BackupError) or not isinstance(exc, Exception):
            raise
        raise BackupError(f"could not back up {db.name}: {getattr(exc, 'strerror', None) or exc}") from exc


def archive_database(db: Path, dest: Path, keep: int, *, stamp: str, snapshot: Path | None = None) -> str:
    """Publish a checked backup in a shared destination and rotate only copies of the same source."""
    source_id = hashlib.sha256(os.fsencode(os.path.normcase(str(db.resolve())))).hexdigest()
    prefix = f"hermind-source-{source_id}-"
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)

    def archives():
        pattern = re.compile(rf"{prefix}\d{{8}}-\d{{4}}-(\d{{{_SEQ_WIDTH}}})\.db")
        return sorted(p for p in dest.iterdir() if pattern.fullmatch(p.name) and p.is_file() and not p.is_symlink())

    with tempfile.TemporaryDirectory(prefix=".hermind-backup-", dir=dest) as work:
        staged = Path(work) / "snapshot.db"
        staged.touch(mode=0o600, exist_ok=False)
        if snapshot is None:
            copy_snapshot(db, staged)
        else:
            shutil.copyfile(snapshot, staged)  # already integrity-checked and closed
            staged.chmod(0o600)
        size = staged.stat().st_size // 1024
        stem = prefix + stamp + "-"
        seen = [int(p.stem.rsplit("-", 1)[1]) for p in archives() if p.name.startswith(stem)]
        for seq in range(max(seen, default=0) + 1, 10 ** _SEQ_WIDTH):
            out = dest / f"{stem}{seq:0{_SEQ_WIDTH}d}.db"
            try:
                if os.name == "nt":
                    staged.rename(out)
                else:
                    os.link(staged, out)
            except FileExistsError:
                continue
            break
        else:
            raise BackupError(f"too many backups of {db.name} in one minute")
    copies = archives()
    if out not in copies:
        raise BackupError(f"backup of {db.name} is missing before rotation")
    keep = max(1, keep)
    # The fresh copy takes one slot even if the clock moved back since earlier backups.
    previous = [p for p in copies if p != out]
    for old in previous[:max(0, len(copies) - keep)]:
        old.unlink(missing_ok=True)
    if not out.is_file() or out.is_symlink():
        raise BackupError(f"backup of {db.name} is missing after rotation")
    return f"ok {out} ({size} KB), kept {min(len(copies), keep)}"


def backup_database(db: Path | str, *, prefix: str = "bak-import", keep: int = 5, key: str | None = None,
                    prune_glob: str | None = None, now: float | None = None) -> Backup | None:
    """Copy *db* to ``<db>.<prefix>-<stamp>-<NNN>`` and return Backup(path, removed); None for a missing or empty db.
    Keep the newest *keep* timestamped copies of this database and prefix. *prune_glob* filters those names and
    ``<db>.bak-v*`` selects copies across schema versions. A failed copy raises BackupError and leaves retention alone.
    """
    db = Path(db).expanduser()
    try:
        if not db.exists() or db.stat().st_size == 0:
            return None
    except OSError as exc:
        raise BackupError(f"cannot look at {db}: {exc.strerror or exc}") from exc
    try:
        dst = _reserve(db, prefix, time.time() if now is None else now)
    except OSError as exc:
        raise BackupError(f"cannot create a backup next to {db}: {exc.strerror or exc}") from exc
    copy_snapshot(db, dst, key=key)
    removed = 0
    stem = db.name + "."
    family = r"bak-v[0-9]+" if prune_glob == stem + "bak-v*" else re.escape(prefix)
    backup_name = re.compile(rf"{re.escape(stem)}{family}-{_STAMP_END.pattern}")
    if prune_glob and prune_glob.startswith(stem):
        prune_glob = glob.escape(stem) + prune_glob[len(stem):]
    selector = prune_glob or glob.escape(stem + prefix) + "-*"
    olds = sorted((p for p in db.parent.glob(selector)
                   if p != dst and p.parent == db.parent and backup_name.fullmatch(p.name)
                   and not p.is_symlink() and p.is_file()), key=_order_key)
    keep = max(1, keep)
    for stale in olds[:max(0, len(olds) + 1 - keep)]:    # +1: the copy just made counts among the kept ones
        try:
            stale.unlink()
            removed += 1
        except OSError:
            pass
    return Backup(dst, removed)
