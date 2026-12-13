import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from hermind import hermind_cli


FIRST = "The sample cabinet is made of maple."
SECOND = "The workshop uses a blue vise."


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    for name in os.environ.copy():
        if name.startswith(("HERMIND_", "HERMES_")):
            monkeypatch.delenv(name)
    for name in ("HOME", "USERPROFILE", "TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp_path))


@pytest.fixture
def profile(tmp_path):
    home = tmp_path / "profile"
    installed = home / "plugins" / "hermind"
    candidate = tmp_path / "previous"
    for plugin in (installed, candidate):
        plugin.mkdir(parents=True)
        for name in hermind_cli.runtime_files():
            shutil.copy2(hermind_cli.runtime_source(name), plugin / name)
        with (plugin / "store.py").open("a", encoding="utf-8") as handle:
            handle.write(f"\n# {plugin.name} plugin fixture\n")
    return home, installed, candidate


def files_under(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def install(home, *flags):
    result = subprocess.run(
        [sys.executable, "-B", str(hermind_cli.ROOT / "hermind_cli.py"),
         "install-hermes", "--hermes-home", str(home), "--json", *flags],
        cwd=home, capture_output=True, text=True, timeout=60,
    )
    assert result.stdout, result.stderr
    return result.returncode, json.loads(result.stdout)


@pytest.fixture(params=["mandatory-column", "unique-kind"])
def incompatible_db(request, profile, store_mod):
    home, _, _ = profile
    db = home / "hermind.db"
    with closing(store_mod.DecisionStore(str(db))) as store:
        assert store.count() == 0
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 6
        if request.param == "mandatory-column":
            store.conn.execute("ALTER TABLE notes ADD COLUMN unsupported TEXT NOT NULL")
            expected = "NOT NULL constraint failed: notes.unsupported"
        else:
            store.conn.execute("CREATE UNIQUE INDEX incom ON notes(kind)")
            note_id, created = store.add(FIRST, kind="tech")
            assert created and store.get(note_id)["content"] == FIRST
            expected = "UNIQUE constraint failed: notes.kind"
        with pytest.raises(sqlite3.IntegrityError, match=expected):
            store.add(SECOND, kind="tech")
    with closing(sqlite3.connect(db)) as conn:
        # A read-only WAL connection can create sidecars even when it leaves the database intact.
        conn.execute("PRAGMA journal_mode=DELETE")
    return db


@pytest.mark.parametrize("operation", ["install", "rollback"])
@pytest.mark.parametrize("flags", [(), ("--dry-run",)], ids=["apply", "dry-run"])
def test_installer_refuses_incompatible_writes(incompatible_db, profile, operation, flags):
    home, _, candidate = profile
    before_home = files_under(home)
    before_candidate = files_under(candidate)
    args = ("--rollback", str(candidate)) if operation == "rollback" else ()

    code, result = install(home, *args, *flags)

    assert (code, result["ok"], files_under(home) == before_home) == (1, False, True)
    assert result["error"]
    assert files_under(candidate) == before_candidate
    assert not (home / "backups").exists()
    assert not list((home / "plugins").glob("hermind.replaced-*"))


def test_store_refuses_incompatible_writes_on_open(incompatible_db, store_mod):
    before = files_under(incompatible_db.parent)
    with pytest.raises(RuntimeError, match="incompatible Hermind database schema 6"):
        store_mod.DecisionStore(str(incompatible_db)).close()
    assert files_under(incompatible_db.parent) == before


@pytest.mark.parametrize("trigger_body", ["RAISE(IGNORE)", "RAISE(ABORT, 'sample-private-detail')"],
                         ids=["silently-ignored", "private-error"])
def test_preflight_refuses_failed_write_probe(profile, store_mod, trigger_body):
    home, _, _ = profile
    db = home / "hermind.db"
    with closing(store_mod.DecisionStore(str(db))) as store:
        store.conn.execute(f"CREATE TRIGGER reject_note BEFORE INSERT ON notes BEGIN SELECT {trigger_body}; END")
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
    before = files_under(home)

    code, result = install(home)

    assert (code, result["ok"], files_under(home) == before) == (1, False, True)
    assert "write" in result["error"]
    assert "sample-private-detail" not in json.dumps(result)


@pytest.mark.parametrize("additive", [False, True], ids=["standard", "additive"])
def test_compatible_database_can_be_installed_and_rolled_back(profile, store_mod, tmp_path, additive):
    home, installed, candidate = profile
    db = home / "hermind.db"
    with closing(store_mod.DecisionStore(str(db))) as store:
        store.add(FIRST, kind="tech")
        if additive:
            store.conn.executescript("""
                ALTER TABLE notes ADD COLUMN external_label TEXT;
                ALTER TABLE notes ADD COLUMN format TEXT NOT NULL DEFAULT 'sample';
                CREATE INDEX external_labels ON notes(external_label);
                CREATE TABLE external_metadata (label TEXT UNIQUE);
            """)
            with store.conn:
                store.conn.execute("UPDATE notes SET external_label='sample'")
    before = db.read_bytes()
    candidate_files = files_under(candidate)

    code, result = install(home, "--dry-run")
    assert code == 0 and result["ok"], result
    code, result = install(home)
    assert code == 0 and result["verify"]["active_notes"] == 1, result
    assert (installed / "store.py").read_bytes() == hermind_cli.runtime_source("store.py").read_bytes()
    code, result = install(home, "--rollback", str(candidate))
    assert code == 0 and result["ok"], result
    assert (installed / "store.py").read_bytes() == (candidate / "store.py").read_bytes()
    assert files_under(candidate) == candidate_files
    assert db.read_bytes() == before
    (backup,) = (home / "backups" / "db").glob("*.db")
    with closing(sqlite3.connect(backup)) as conn:
        assert conn.execute("SELECT content FROM notes").fetchall() == [(FIRST,)]

    copy = tmp_path / "write-check.db"
    shutil.copyfile(db, copy)
    with closing(store_mod.DecisionStore(str(copy))) as store:
        note_id, created = store.add(SECOND, kind="tech")
        assert created and store.get(note_id)["content"] == SECOND
        if additive:
            assert [tuple(row) for row in store.conn.execute(
                "SELECT external_label, format FROM notes ORDER BY id"
            )] == [("sample", "sample"), (None, "sample")]
