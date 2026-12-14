"""Local CLI profile selectors share the installer's database resolution."""

import json
import os
import sqlite3
import sys
from contextlib import closing

import pytest

from hermind import hermind_cli


@pytest.fixture
def profile(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.startswith("HERMIND_"):
            monkeypatch.delenv(name)
    base = tmp_path / "hermes base"
    monkeypatch.setenv("HERMES_HOME", str(base))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(hermind_cli, "_probe_hook", lambda command: {"ran": True})
    home = base / "profiles" / "lab"
    home.mkdir(parents=True)
    return home


@pytest.fixture(params=["config", "install-hook", "authorize-key", "review", "audit-db", "import-projects"])
def command(request, tmp_path):
    name = request.param
    if name == "config":
        return [name, "claude-code", "--source", "checkout"]
    if name == "install-hook":
        return [name, "--settings", str(tmp_path / "settings.json"), "--source", "checkout"]
    if name == "authorize-key":
        key = tmp_path / "lab.pub"
        key.write_text("ssh-ed25519 AAAA fictional-lab-key\n", encoding="utf-8")
        return [name, "--pubkey", str(key)]
    if name == "import-projects":
        sessions = tmp_path / "sessions.json"
        sessions.write_text("{}", encoding="utf-8")
        return [name, str(sessions), "--dry-run"]
    return [name]


def run(capsys, *args):
    code = hermind_cli.main([*args, "--json"])
    output = capsys.readouterr()
    assert output.err == ""
    return code, json.loads(output.out)


def select_profile(command):
    flag = "--db-from-profile" if command[0] in ("config", "install-hook") else "--profile"
    return [*command, flag, "lab"]


def seed_database(store_mod, db):
    with closing(store_mod.DecisionStore(str(db))) as store:
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 6
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")


def assert_database(command, result, db):
    name = command[0]
    if name == "config":
        assert f" -e {hermind_cli.shell_quote(f'HERMIND_DB={db}')} -- " in result["snippet"]
    elif name == "install-hook":
        assert result["command"].endswith(f" --db {hermind_cli.shell_quote(str(db))}")
        assert json.loads(result["snippet"])["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"] == result["command"]
    elif name == "authorize-key":
        assert result["database"]["path"] == str(db)
    else:
        assert result["database"] == str(db)


@pytest.mark.parametrize(("config", "filename"), [
    ("plugins: {hermind: {db_path: '$HERMES_HOME/custom.db'}}", "custom.db"),
    ("plugins: {hermind: {}, decision-memory: {db_path: '${HERMES_HOME}/decision_memory.db'}}", "decision_memory.db"),
], ids=["custom", "configured-legacy"])
def test_explicit_profile_uses_configured_database(command, profile, store_mod, capsys, config, filename):
    pytest.importorskip("yaml")
    (profile / "config.yaml").write_text(config, encoding="utf-8")
    db = profile / filename
    seed_database(store_mod, db)
    seed_database(store_mod, profile / "hermind.db")

    code, result = run(capsys, *select_profile(command))

    assert code == 0, result
    assert_database(command, result, db)


@pytest.mark.parametrize("settings", [
    "{db_path: 'relative/fictional-config-value.db'}",
    "{db_path: [fictional-config-value}",
    "{db_path: !!bool fictional-config-value}",
], ids=["unverifiable-path", "invalid-yaml", "invalid-yaml-tag"])
def test_unverifiable_profile_is_refused_without_config_values(command, profile, store_mod, capsys, settings):
    pytest.importorskip("yaml")
    (profile / "config.yaml").write_text(f"plugins: {{hermind: {settings}}}", encoding="utf-8")
    seed_database(store_mod, profile / "hermind.db")
    args = select_profile(command)
    if command[0] == "install-hook":
        args.append("--write")

    code, result = run(capsys, *args)

    assert code == 2, result
    assert "config.yaml" in result["error"]
    assert "fictional-config-value" not in json.dumps(result)
    assert {"snippet", "command", "authorized_keys_line", "database"}.isdisjoint(result)
    assert not (profile.parents[2] / "settings.json").exists()


def test_nonblank_config_without_yaml_is_refused(profile, capsys, monkeypatch):
    (profile / "config.yaml").write_text("plugins: {hermind: {db_path: '$HERMES_HOME/custom.db'}}", encoding="utf-8")
    monkeypatch.setitem(sys.modules, "yaml", None)

    code, result = run(capsys, "config", "claude-code", "--db-from-profile", "lab", "--source", "checkout")

    assert code == 2
    assert "PyYAML" in result["error"] and "snippet" not in result


def test_profile_without_config_keeps_legacy_default(command, profile, store_mod, capsys):
    db = profile / "decision_memory.db"
    seed_database(store_mod, db)

    code, result = run(capsys, *select_profile(command))

    assert code == 0, result
    assert_database(command, result, db)


def test_explicit_db_bypasses_profile_config(command, profile, store_mod, capsys):
    base = profile.parents[1]
    (base / "config.yaml").write_bytes(b"\xff")
    db = base / "explicit.db"
    seed_database(store_mod, db)

    code, result = run(capsys, *command, "--db", str(db))

    assert code == 0, result
    assert_database(command, result, db)


def test_implicit_review_preserves_default_database_lookup(profile, store_mod, capsys):
    base = profile.parents[1]
    (base / "config.yaml").write_bytes(b"\xff")
    db = base / "decision_memory.db"
    seed_database(store_mod, db)

    code, result = run(capsys, "review")

    assert code == 0, result
    assert result["database"] == str(db)


def test_remote_config_uses_the_supplied_remote_path(profile, capsys):
    (profile / "config.yaml").write_bytes(b"\xff")
    args = ["config", "cursor", "--remote", "lab@example.invalid"]
    code, result = run(capsys, *args, "--db", "/remote/lab.db")

    assert code == 0, result
    server = json.loads(result["snippet"])["mcpServers"]["hermind"]
    assert server["command"] == "ssh"
    assert "HERMIND_DB=/remote/lab.db " in server["args"][-1]
    code, result = run(capsys, *args, "--db-from-profile", "lab")
    assert code == 2 and "--remote" in result["error"] and "snippet" not in result
