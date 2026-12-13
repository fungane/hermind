"""Exercise schema-6 admission through Hermes install and code rollback."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest

from hermind import hermind_cli


ORIGINAL = "The display frame is made of cedar."
EDITED = "The display frame is made of maple."
FORGOTTEN = "The numbered drawers hold carving tools."


def files_under(root):
    return {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def install(profile, *flags):
    scratch = str(profile.parent)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HERMIND_", "HERMES_", "PYTHON"))}
    env.update(HOME=scratch, USERPROFILE=scratch, TMPDIR=scratch, TEMP=scratch, TMP=scratch,
               PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(hermind_cli.ROOT / "hermind_cli.py"), "install-hermes",
         "--hermes-home", str(profile), "--json", *flags],
        cwd=scratch, env=env, capture_output=True, text=True, timeout=60,
    )
    assert result.stderr == ""
    return result.returncode, json.loads(result.stdout)


@pytest.fixture
def profile(tmp_path):
    home = tmp_path / "profile"
    live = home / "plugins" / "hermind"
    live.mkdir(parents=True)
    (live / "plugin.yaml").write_text("name: hermind\nversion: 1.0.0\n", encoding="utf-8")
    (live / "store.py").write_bytes(b"# Current plugin marker\n")
    (home / "config.yaml").write_text("\n", encoding="utf-8")
    return home


@pytest.fixture
def previous_plugin(profile):
    previous = profile / "backups" / "hermind-plugin-previous"
    previous.mkdir(parents=True)
    for name in hermind_cli.runtime_files():
        shutil.copy2(hermind_cli.runtime_source(name), previous / name)
    return previous


def altered_database(profile, store_mod, ddl):
    db = profile / "hermind.db"
    with closing(store_mod.DecisionStore(str(db))) as store:
        store.add(ORIGINAL, kind="tech")
        store.conn.executescript(ddl)
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 6
        assert store.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")


def assert_refused(profile, *flags):
    before = files_under(profile)
    code, result = install(profile, *flags)
    assert (code, result["ok"], files_under(profile) == before) == (1, False, True), result
    assert result["error"].startswith("database preflight failed"), result
    assert ORIGINAL not in result["error"]
    assert list((profile / "plugins").iterdir()) == [profile / "plugins" / "hermind"]
    assert not (profile / "backups" / "db").exists()


@pytest.mark.parametrize("ddl", [
    "DROP TABLE tombstones; CREATE TABLE tombstones(digest TEXT PRIMARY KEY, "
    "note_id INTEGER NOT NULL, created_at REAL NOT NULL) WITHOUT ROWID;",
    "DROP INDEX notes_status; ALTER TABLE notes DROP COLUMN status; "
    "ALTER TABLE notes ADD COLUMN status TEXT; UPDATE notes SET status='active'; "
    "CREATE INDEX notes_status ON notes(status);",
], ids=["nonnullable-tombstone-owner", "missing-status-default"])
@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "dry-run"])
@pytest.mark.parametrize("rollback", [False, True], ids=["install", "rollback"])
def test_refuses_incompatible_schema_before_replacement(profile, store_mod, request, ddl, dry_run, rollback):
    altered_database(profile, store_mod, ddl)
    flags = ["--rollback", str(request.getfixturevalue("previous_plugin"))] if rollback else []
    if dry_run:
        flags.append("--dry-run")
    assert_refused(profile, *flags)


@pytest.mark.parametrize("ddl", [
    "CREATE TRIGGER skip_index BEFORE INSERT ON postings BEGIN SELECT RAISE(IGNORE); END;",
    "CREATE TRIGGER keep_note BEFORE DELETE ON notes BEGIN SELECT RAISE(IGNORE); END;",
    "CREATE TRIGGER skip_tombstone BEFORE INSERT ON tombstones BEGIN SELECT RAISE(IGNORE); END;",
], ids=["unsearchable-insert", "visible-after-forget", "missing-tombstone"])
def test_refuses_broken_behavior_with_expected_columns(profile, store_mod, ddl):
    altered_database(profile, store_mod, ddl)
    assert_refused(profile)


def test_accepts_configured_wal_database_with_history_and_preserves_backup(profile, previous_plugin, store_mod):
    pytest.importorskip("yaml")
    config = profile / "config.yaml"
    config.write_text("plugins: {hermind: {db_path: '$HERMES_HOME/data/notes.db'}}\n", encoding="utf-8")
    db = profile / "data" / "notes.db"
    with closing(store_mod.DecisionStore(str(db))) as store:
        store.conn.execute("PRAGMA wal_autocheckpoint=0")
        assert store.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
        note_id, _ = store.add(ORIGINAL, kind="tech")
        assert store.update(note_id, EDITED)
        forgotten_id, _ = store.add(FORGOTTEN, kind="tech")
        assert store.forget(forgotten_id)
        with closing(sqlite3.connect(f"{db.as_uri()}?immutable=1", uri=True)) as main_file:
            assert main_file.execute("SELECT count(*) FROM notes").fetchone() == (0,)
        wal = db.with_suffix(".db-wal")
        before = (db.read_bytes(), wal.read_bytes(), config.read_bytes())
        for flags in (["--dry-run"], [], ["--rollback", str(previous_plugin), "--dry-run"],
                      ["--rollback", str(previous_plugin)]):
            code, result = install(profile, *flags)
            assert code == 0 and result["ok"], result
            assert result["verify"]["active_notes"] == 1
            assert ORIGINAL not in json.dumps(result) and EDITED not in json.dumps(result)
            assert (db.read_bytes(), wal.read_bytes(), config.read_bytes()) == before
        archive, = (profile / "backups" / "db").rglob("*.db")
        with closing(sqlite3.connect(archive)) as reader:
            assert reader.execute("PRAGMA user_version").fetchone() == (6,)
            assert reader.execute("SELECT content, status FROM notes ORDER BY id").fetchall() == [
                (EDITED, "active"), (ORIGINAL, "superseded"),
            ]
            assert reader.execute("SELECT digest, note_id FROM tombstones").fetchall() == [
                tuple(store.conn.execute("SELECT digest, note_id FROM tombstones").fetchone()),
            ]
