import os
import sqlite3
import stat
import sys
from contextlib import closing
from types import SimpleNamespace

import pytest


@pytest.fixture
def backup_cli(tmp_path, monkeypatch, pkg):
    from hermind.tools import backup

    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    def run(source, minute, keep=1):
        monkeypatch.setattr(sys, "argv", ["backup.py", "--dest", str(tmp_path / "copies"),
                                           "--keep", str(keep), str(source)])
        monkeypatch.setattr(backup, "time", SimpleNamespace(strftime=lambda fmt: f"20300101-120{minute}"))
        previous = os.umask(0o022)
        try:
            return backup.main()
        finally:
            os.umask(previous)

    return run


@pytest.mark.parametrize("minute", [0, 1], ids=["same-minute", "later-minute"])
def test_failed_backup_preserves_previous_copy_and_removes_partial_output(tmp_path, backup_cli, monkeypatch, capsys, minute):
    db, dest = tmp_path / "hermind.db", tmp_path / "copies"
    with closing(sqlite3.connect(db)) as conn:
        conn.executescript("CREATE TABLE inventory(item TEXT); INSERT INTO inventory VALUES ('cedar');")
    assert backup_cli(db, 0) == 0
    before = {p: p.read_bytes() for p in dest.rglob("*.db")}
    assert len(before) == 1
    capsys.readouterr()
    connect = sqlite3.connect

    class InterruptedCopy(sqlite3.Connection):
        def backup(self, target, *args, **kwargs):
            target.execute("CREATE TABLE incomplete(item TEXT)")
            target.commit()
            raise sqlite3.OperationalError("simulated disk full")

    def connect_with_failure(path, *args, **kwargs):
        if kwargs.get("uri") and "mode=ro" in str(path):
            kwargs["factory"] = InterruptedCopy
        return connect(path, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", connect_with_failure)
    try:
        result = backup_cli(db, minute)
    except sqlite3.Error as exc:
        result = str(exc)

    assert {p: p.read_bytes() for p in dest.rglob("*") if p.is_file()} == before
    assert result == 1 and "disk full" in capsys.readouterr().err


def test_backup_is_private_from_creation_and_restores_committed_wal_rows(tmp_path, backup_cli, store_mod, monkeypatch):
    db, dest = tmp_path / "hermind.db", tmp_path / "copies"
    store_mod.DecisionStore(str(db)).close()
    connect = sqlite3.connect

    class CheckDestination(sqlite3.Connection):
        def backup(self, target, *args, **kwargs):
            if os.name == "posix":
                path = target.execute("PRAGMA database_list").fetchone()[2]
                assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
            return super().backup(target, *args, **kwargs)

    def check_private_copy(path, *args, **kwargs):
        if kwargs.get("uri") and "mode=ro" in str(path):
            kwargs["factory"] = CheckDestination
        return connect(path, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", check_private_copy)
    with closing(sqlite3.connect(db)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO notes(content, created_at) VALUES ('committed', 1)")
        writer.commit()
        writer.execute("INSERT INTO notes(content, created_at) VALUES ('uncommitted', 2)")
        assert db.with_name(db.name + "-wal").stat().st_size > 0
        assert backup_cli(db, 0) == 0

    (copy,) = [p for p in dest.rglob("*") if p.is_file()]
    with closing(sqlite3.connect(copy)) as conn:
        assert conn.execute("SELECT content FROM notes").fetchall() == [("committed",)]
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    if os.name == "posix":
        assert stat.S_IMODE(copy.stat().st_mode) == 0o600
    with closing(store_mod.DecisionStore(str(copy))) as restored:
        assert restored.get(1)["content"] == "committed"


def backup_contents(dest):
    snapshots = []
    for path in dest.rglob("*.db"):
        with closing(sqlite3.connect(path)) as conn:
            snapshots.append(tuple(row[0] for row in conn.execute("SELECT content FROM notes ORDER BY id")))
    return sorted(snapshots)


def add_note(store_mod, db, text):
    with closing(store_mod.DecisionStore(str(db))) as store:
        store.add(text, kind="state")


@pytest.mark.parametrize("second_minute", [0, 1], ids=["same-minute", "later-minute"])
def test_rotation_keeps_one_backup_per_source_with_matching_names(tmp_path, store_mod, backup_cli, second_minute):
    left = tmp_path / "left" / "profile" / "hermind.db"
    right = tmp_path / "right" / "profile" / "hermind.db"
    add_note(store_mod, left, "The display stand is made of cedar.")
    add_note(store_mod, right, "The banner is made of linen.")
    assert backup_cli(left, 0) == 0
    assert backup_cli(right, second_minute) == 0

    assert backup_contents(tmp_path / "copies") == [
        ("The banner is made of linen.",),
        ("The display stand is made of cedar.",),
    ]


@pytest.mark.parametrize("profile", ["profile", "profile[a]"])
def test_rotation_keeps_the_latest_backup_and_leaves_ambiguous_legacy_copies(tmp_path, store_mod, backup_cli, profile):
    db = tmp_path / profile / "hermind.db"
    add_note(store_mod, db, "The display stand is made of cedar.")
    assert backup_cli(db, 0) == 0
    dest = tmp_path / "copies"
    legacy = dest / "profile-hermind-20290101-0000.db"
    legacy.write_bytes(b"Older copy with unknown source")
    add_note(store_mod, db, "The banner is made of linen.")
    assert backup_cli(db, 1) == 0

    assert legacy.read_bytes() == b"Older copy with unknown source"
    legacy.unlink()
    assert backup_contents(dest) == [
        ("The display stand is made of cedar.", "The banner is made of linen."),
    ]


def test_two_backups_in_one_minute_keep_both_when_requested(tmp_path, store_mod, backup_cli):
    db = tmp_path / "hermind special#.db"
    add_note(store_mod, db, "The display stand is made of cedar.")
    assert backup_cli(db, 0, keep=2) == 0
    add_note(store_mod, db, "The banner is made of linen.")
    assert backup_cli(db, 0, keep=2) == 0

    assert backup_contents(tmp_path / "copies") == [
        ("The display stand is made of cedar.",),
        ("The display stand is made of cedar.", "The banner is made of linen."),
    ]
