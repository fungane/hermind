import json
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import pytest

from hermind import hermind_cli


NOTE = "The display stand is made of cedar."


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    for name in ("HERMIND_DB_KEY", "HERMIND_DB_KEY_FILE"):
        monkeypatch.delenv(name, raising=False)
    for name in ("HOME", "USERPROFILE", "TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


@pytest.fixture(params=["foreign", "foreign-v6", "incompatible", "metadata-only", "incomplete-v6", "bad-postings",
                        "future", "negative", "unknown", "damaged", "damaged-page"])
def unsupported_db(tmp_path, store_mod, request):
    db = tmp_path / "hermind.db"
    kind = request.param
    if kind in ("unknown", "damaged"):
        db.write_bytes(b"SQLite format 3\x00" + bytes(128) if kind == "damaged" else b"Unknown sample data\n")
    elif kind == "damaged-page":
        store_mod.DecisionStore(str(db)).close()
        with closing(sqlite3.connect(db)) as conn:
            conn.execute("PRAGMA journal_mode=DELETE")
            page_size = conn.execute("PRAGMA page_size").fetchone()[0]
            root_page = conn.execute("SELECT rootpage FROM sqlite_master WHERE name='vectors'").fetchone()[0]
        with db.open("r+b") as handle:
            handle.seek(page_size * (root_page - 1))
            handle.write(b"\xff")
    elif kind in ("future", "negative", "incomplete-v6", "bad-postings"):
        with closing(store_mod.DecisionStore(str(db))) as store, store.conn:
            store.add(NOTE, kind="state")
            if kind in ("future", "negative"):
                store.conn.execute(f"PRAGMA user_version = {7 if kind == 'future' else -1}")
                store.conn.execute("UPDATE meta SET value = 'different' WHERE key = 'tokenizer_version'")
            elif kind == "incomplete-v6":
                store.conn.execute("DROP INDEX notes_project")
                store.conn.execute("ALTER TABLE notes DROP COLUMN project")
            else:
                store.conn.executescript("DROP TABLE postings; CREATE TABLE postings(term TEXT)")
    else:
        with closing(sqlite3.connect(db)) as conn, conn:
            if kind.startswith("foreign"):
                conn.executescript("CREATE TABLE inventory(item TEXT); INSERT INTO inventory VALUES ('cedar');")
                if kind == "foreign-v6":
                    conn.execute("PRAGMA user_version = 6")
            elif kind == "metadata-only":
                conn.executescript("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT); PRAGMA user_version = 6;")
            else:
                conn.execute("CREATE TABLE notes(id INTEGER PRIMARY KEY, content TEXT, kind TEXT, created_at REAL)")
                conn.execute("INSERT INTO notes(content) VALUES ('cedar')")
    return db


def test_store_refuses_unsupported_database_without_mutation(unsupported_db, store_mod, monkeypatch):
    before = {p.name: p.read_bytes() for p in unsupported_db.parent.iterdir()}

    def forbid_wal(store):
        pytest.fail("Store tried to enable WAL before refusing the database")

    monkeypatch.setattr(store_mod.DecisionStore, "_enable_wal", forbid_wal)
    with pytest.raises((RuntimeError, sqlite3.DatabaseError)):
        store_mod.DecisionStore(str(unsupported_db)).close()

    assert {p.name: p.read_bytes() for p in unsupported_db.parent.iterdir()} == before


def test_store_refuses_future_schema_without_checkpointing_orphaned_wal(tmp_path, store_mod):
    db = tmp_path / "hermind.db"
    store_mod.DecisionStore(str(db)).close()
    code = """
import os, sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
conn.execute('PRAGMA wal_autocheckpoint=0')
conn.execute('PRAGMA user_version=7')
os._exit(0)
"""
    subprocess.run([sys.executable, "-c", code, str(db)], check=True, timeout=30)
    wal = db.with_suffix(".db-wal")
    before = db.read_bytes(), wal.read_bytes()

    with pytest.raises(RuntimeError, match="schema 7"):
        store_mod.DecisionStore(str(db)).close()

    assert (db.read_bytes(), wal.read_bytes()) == before


@pytest.fixture
def installed_plugin(tmp_path):
    plugin = tmp_path / "plugins" / "hermind"
    plugin.mkdir(parents=True)
    for name in hermind_cli.runtime_files():
        shutil.copy2(hermind_cli.runtime_source(name), plugin / name)
    with (plugin / "store.py").open("a", encoding="utf-8") as handle:
        handle.write("\n# Existing installation marker.\n")
    return plugin


@pytest.mark.parametrize("flags", [[], ["--dry-run"]], ids=["apply", "dry-run"])
def test_install_refuses_unsupported_database_before_live_plugin_copy(
    unsupported_db, installed_plugin, monkeypatch, capsys, flags,
):
    original_copy = shutil.copy2
    old_plugin = (installed_plugin / "store.py").read_bytes()
    old_db = unsupported_db.read_bytes()

    def guard_copy(src, dst, *args, **kwargs):
        target = Path(dst)
        assert not target.is_relative_to(installed_plugin), f"installer attempted a live plugin copy to {target.name}"
        return original_copy(src, dst, *args, **kwargs)

    monkeypatch.setattr(shutil, "copy2", guard_copy)
    code = hermind_cli.main(["install-hermes", "--hermes-home", str(unsupported_db.parent), "--json", *flags])
    result = json.loads(capsys.readouterr().out)
    assert code != 0 and result["ok"] is False and result["error"], result
    assert (installed_plugin / "store.py").read_bytes() == old_plugin
    assert unsupported_db.read_bytes() == old_db
    assert not (unsupported_db.parent / "backups").exists()


def files_under(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("installed", [False, True], ids=["fresh", "upgrade"])
def test_install_copy_failure_leaves_no_partial_plugin(tmp_path, request, installed, monkeypatch, capsys):
    plugin = request.getfixturevalue("installed_plugin") if installed else tmp_path / "plugins" / "hermind"
    before = files_under(plugin)
    original_copy = shutil.copy2

    def interrupted(src, dst, *args, **kwargs):
        if Path(src) == hermind_cli.runtime_source("store.py"):
            Path(dst).write_bytes(b"partial file")
            raise OSError("simulated disk full")
        return original_copy(src, dst, *args, **kwargs)

    monkeypatch.setattr(shutil, "copy2", interrupted)
    code = hermind_cli.main(["install-hermes", "--hermes-home", str(tmp_path), "--json"])
    result = json.loads(capsys.readouterr().out)
    assert code == 1 and not result["ok"] and "disk full" in result["error"], result
    assert plugin.exists() == installed
    assert files_under(plugin) == before
    assert not (tmp_path / "backups").exists()
    assert list(plugin.parent.glob("*")) == ([plugin] if installed else [])


@pytest.mark.parametrize("dry_run", [False, True], ids=["apply", "dry-run"])
def test_rollback_refuses_current_database_when_candidate_supports_only_v5(
    tmp_path, installed_plugin, store_mod, capsys, dry_run,
):
    with closing(store_mod.DecisionStore(str(tmp_path / "hermind.db"))) as store:
        store.add(NOTE, kind="state")
    before = files_under(installed_plugin)
    choice = tmp_path / "previous"
    shutil.copytree(installed_plugin, choice)
    schema = choice / "store_common.py"
    text = schema.read_text(encoding="utf-8")
    assert "SCHEMA_VERSION = 6" in text
    schema.write_text(text.replace("SCHEMA_VERSION = 6", "SCHEMA_VERSION = 5"), encoding="utf-8")

    flags = ["--dry-run"] if dry_run else []
    code = hermind_cli.main(["install-hermes", "--hermes-home", str(tmp_path), "--rollback", str(choice), "--json", *flags])
    result = json.loads(capsys.readouterr().out)
    assert code == 1 and "schema 6" in result["error"] and "5" in result["error"], result
    assert files_under(installed_plugin) == before
    assert not list(installed_plugin.parent.glob("hermind.replaced-*"))


def test_rollback_copy_failure_keeps_live_plugin(tmp_path, installed_plugin, monkeypatch, capsys):
    choice = tmp_path / "previous"
    shutil.copytree(installed_plugin, choice)
    before = files_under(installed_plugin)
    original_copytree = shutil.copytree

    def interrupted(src, dst, *args, **kwargs):
        if Path(src) == choice:
            Path(dst).mkdir()
            (Path(dst) / "store.py").write_bytes(b"partial file")
            raise OSError("simulated disk full")
        return original_copytree(src, dst, *args, **kwargs)

    monkeypatch.setattr(shutil, "copytree", interrupted)
    code = hermind_cli.main(["install-hermes", "--hermes-home", str(tmp_path), "--rollback", str(choice), "--json"])
    result = json.loads(capsys.readouterr().out)
    assert code == 1 and not result["ok"] and "disk full" in result["error"], result
    assert files_under(installed_plugin) == before
    assert list(installed_plugin.parent.iterdir()) == [installed_plugin]


def test_install_reports_working_rollback_for_a_profile_with_spaces(tmp_path, installed_plugin, capsys):
    before = files_under(installed_plugin)
    home = tmp_path / "profile with spaces"
    home.mkdir()
    (tmp_path / "plugins").rename(home / "plugins")
    code = hermind_cli.main(["install-hermes", "--hermes-home", str(home), "--json"])
    install = json.loads(capsys.readouterr().out)
    assert code == 0 and install["ok"], install

    rollback_args = shlex.split(install["rollback"])[2:]
    code = hermind_cli.main([*rollback_args, "--json"])
    rollback = json.loads(capsys.readouterr().out)
    assert code == 0 and rollback["ok"], rollback
    assert files_under(home / "plugins" / "hermind") == before


def test_rollback_dry_run_leaves_plugin_and_candidate_unchanged(tmp_path, installed_plugin, store_mod, capsys):
    store_mod.DecisionStore(str(tmp_path / "hermind.db")).close()
    choice = tmp_path / "previous"
    shutil.copytree(installed_plugin, choice)
    live = files_under(installed_plugin)
    candidate = files_under(choice)

    code = hermind_cli.main(["install-hermes", "--hermes-home", str(tmp_path), "--rollback", str(choice), "--dry-run", "--json"])
    result = json.loads(capsys.readouterr().out)
    assert code == 0 and result["ok"], result
    assert files_under(installed_plugin) == live
    assert files_under(choice) == candidate
    assert not list(installed_plugin.parent.glob("hermind.replaced-*"))


@pytest.fixture(params=[0, 4], ids=["unversioned", "versioned"])
def older_db(tmp_path, request):
    db = tmp_path / "hermind.db"
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.executescript("""
            CREATE TABLE notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'chat', keywords TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL, expires_at REAL, source_session TEXT NOT NULL DEFAULT '',
                pinned INTEGER NOT NULL DEFAULT 0, content_hash TEXT NOT NULL DEFAULT '',
                doc_len_content INTEGER NOT NULL DEFAULT 0, doc_len_keywords INTEGER NOT NULL DEFAULT 0
            );
        """)
        conn.execute("INSERT INTO notes(content, kind, created_at) VALUES (?, 'state', 1)", (NOTE,))
        conn.execute(f"PRAGMA user_version = {request.param}")
    return db, request.param


def test_supported_older_database_can_be_installed_and_upgraded(older_db, installed_plugin, store_mod, capsys):
    db, old_schema = older_db
    before = db.read_bytes()
    code = hermind_cli.main(["install-hermes", "--hermes-home", str(db.parent), "--json"])
    result = json.loads(capsys.readouterr().out)
    assert code == 0 and result["verify"]["opens_database_copy"], result
    assert result["verify"]["active_notes"] == 1
    assert db.read_bytes() == before
    assert (installed_plugin / "store.py").read_bytes() == hermind_cli.runtime_source("store.py").read_bytes()

    with closing(store_mod.DecisionStore(str(db))) as store:
        assert store.get(1)["content"] == NOTE
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == store_mod.SCHEMA_VERSION
    if old_schema:
        (backup,) = db.parent.glob(f"{db.name}.bak-v{old_schema}-*")
        with closing(sqlite3.connect(backup)) as conn:
            assert conn.execute("PRAGMA user_version").fetchone()[0] == old_schema
            assert conn.execute("SELECT content FROM notes").fetchone() == (NOTE,)


@pytest.mark.parametrize("journal", ["checkpointed", "wal"])
def test_install_verifies_all_committed_notes(journal, tmp_path, store_mod, capsys):
    db = tmp_path / "hermind.db"
    store_mod.DecisionStore(str(db)).close()

    with closing(sqlite3.connect(db)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO notes(content, created_at) VALUES ('committed', 1)")
        writer.commit()
        if journal == "checkpointed":
            assert writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
        else:
            with closing(sqlite3.connect(f"{db.as_uri()}?immutable=1", uri=True)) as main_file:
                assert main_file.execute("SELECT count(*) FROM notes").fetchone() == (0,)
        writer.execute("INSERT INTO notes(content, created_at) VALUES ('uncommitted', 2)")
        code = hermind_cli.main(["install-hermes", "--hermes-home", str(tmp_path), "--json"])
        result = json.loads(capsys.readouterr().out)

    assert code == 0 and result["verify"]["opens_database_copy"], result
    (backup,) = (tmp_path / "backups" / "db").rglob("*.db")
    with closing(sqlite3.connect(backup)) as copied:
        assert copied.execute("SELECT content FROM notes").fetchall() == [("committed",)]
    assert result["verify"]["active_notes"] == 1


def test_install_refuses_future_schema_committed_only_in_wal(tmp_path, store_mod, capsys):
    db = tmp_path / "hermind.db"
    store_mod.DecisionStore(str(db)).close()
    with closing(sqlite3.connect(db)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("PRAGMA user_version=7")
        with closing(sqlite3.connect(f"{db.as_uri()}?immutable=1", uri=True)) as main_file:
            assert main_file.execute("PRAGMA user_version").fetchone() == (6,)
        before = db.read_bytes(), db.with_suffix(".db-wal").read_bytes()
        code = hermind_cli.main(["install-hermes", "--hermes-home", str(tmp_path), "--json"])
        result = json.loads(capsys.readouterr().out)
        assert code == 1 and "schema 7" in result["error"], result
        assert not (tmp_path / "plugins").exists()
        assert not (tmp_path / "backups").exists()
        assert (db.read_bytes(), db.with_suffix(".db-wal").read_bytes()) == before
