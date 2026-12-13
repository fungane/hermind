import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest


OLDER_NOTE = "The office printer has been moved to the second floor."
LATEST_NOTE = "The second-floor printer now has a new toner cartridge."
FALLBACK_MINUTE = "20261101-0105"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    for name in ("HERMIND_DB", "HERMIND_DB_KEY", "HERMIND_DB_KEY_FILE", "HERMES_HOME"):
        monkeypatch.delenv(name, raising=False)


def add_note(store_mod, db, note):
    with closing(store_mod.DecisionStore(str(db))) as store:
        store.add(note, kind="state")


def run_backup(backup, db, dest, keep, minute, monkeypatch, capsys):
    monkeypatch.setattr(backup, "time", SimpleNamespace(strftime=lambda fmt: minute))
    assert backup.backup_one(db, dest, keep)
    output = capsys.readouterr().out.strip()
    assert output.startswith("ok ")
    return Path(output.removeprefix("ok ").split(" (", 1)[0]), output


def check_snapshot(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert conn.execute("SELECT content FROM notes ORDER BY id").fetchall() == [(OLDER_NOTE,), (LATEST_NOTE,)]


@pytest.mark.parametrize("keep", [1, 3])
@pytest.mark.parametrize("clock", ["fallback", "same-minute"])
def test_standalone_retains_fresh_copy_at_full_retention(tmp_path, store_mod, monkeypatch, capsys, keep, clock):
    from hermind.tools import backup

    db = tmp_path / "profile" / "hermind.db"
    other_db = tmp_path / "other" / "hermind.db"
    dest = tmp_path / "backups"
    add_note(store_mod, db, OLDER_NOTE)
    add_note(store_mod, other_db, "The meeting room has a whiteboard.")
    other, _ = run_backup(backup, other_db, dest, keep, "20261101-0100", monkeypatch, capsys)
    other_before = other.read_bytes()
    minutes = [f"20261101-01{minute}" for minute in range(10, 10 + keep)]
    previous = [run_backup(backup, db, dest, keep, minute, monkeypatch, capsys)[0] for minute in minutes]
    assert set(dest.iterdir()) == {other, *previous}
    add_note(store_mod, db, LATEST_NOTE)

    minute = FALLBACK_MINUTE if clock == "fallback" else minutes[-1]
    fresh, output = run_backup(backup, db, dest, keep, minute, monkeypatch, capsys)

    assert fresh.is_file(), output
    assert fresh not in previous
    assert f"-{minute}-" in fresh.name
    assert output.endswith(f", kept {keep}")
    assert set(dest.iterdir()) == {other, fresh, *previous[1:]}
    assert other.read_bytes() == other_before
    check_snapshot(fresh)


@pytest.mark.parametrize("lose_snapshot", [False, True], ids=["fallback", "missing-snapshot"])
def test_installer_verifies_backup_before_replacing_plugin(tmp_path, store_mod, monkeypatch, capsys, lose_snapshot):
    from hermind import hermind_cli
    from hermind.tools import backup

    home = tmp_path / "profile"
    db, dest = home / "hermind.db", home / "backups" / "db"
    plugin = home / "plugins" / "hermind"
    plugin.mkdir(parents=True)
    original = "name: hermind\nversion: 0.0.0\n"
    (plugin / "plugin.yaml").write_text(original, encoding="utf-8")
    add_note(store_mod, db, OLDER_NOTE)
    previous = [run_backup(backup, db, dest, 7, f"20261101-01{minute}", monkeypatch, capsys)[0]
                for minute in range(10, 17)]
    add_note(store_mod, db, LATEST_NOTE)
    live_before = db.read_bytes()
    minute = "20261101-0120" if lose_snapshot else FALLBACK_MINUTE
    monkeypatch.setattr(hermind_cli, "time", SimpleNamespace(strftime=lambda fmt: minute + "00"))
    args = ["install-hermes", "--hermes-home", str(home), "--json"]

    assert hermind_cli.main([*args, "--dry-run"]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["verify"] == {"opens_database_copy": True, "active_notes": 2}
    assert set(dest.iterdir()) == set(previous)
    assert (plugin / "plugin.yaml").read_text(encoding="utf-8") == original
    assert db.read_bytes() == live_before

    if lose_snapshot:
        unlink = Path.unlink

        def remove_fresh_during_rotation(path, *args, **kwargs):
            if path == previous[0]:
                (fresh,) = set(dest.glob("*.db")) - set(previous)
                unlink(fresh)
            return unlink(path, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", remove_fresh_during_rotation)

    code = hermind_cli.main(args)
    result = json.loads(capsys.readouterr().out)
    assert db.read_bytes() == live_before
    assert not list(home.rglob(".hermind-*"))

    if lose_snapshot:
        assert code != 0 and result["ok"] is False
        assert "backup" in result["error"] and "db_backup" not in result
        assert set(plugin.iterdir()) == {plugin / "plugin.yaml"}
        assert (plugin / "plugin.yaml").read_text(encoding="utf-8") == original
    else:
        assert code == 0 and result["ok"]
        assert result["verify"] == {**preview["verify"], "files_identical": True}
        fresh = Path(result["db_backup"].removeprefix("ok ").split(" (", 1)[0])
        assert fresh.is_file(), result["db_backup"]
        assert fresh not in previous
        assert set(dest.iterdir()) == {fresh, *previous[1:]}
        check_snapshot(fresh)
        assert (plugin / "plugin.yaml").read_text(encoding="utf-8") != original
        assert (Path(result["plugin_backup"]) / "plugin.yaml").read_text(encoding="utf-8") == original
