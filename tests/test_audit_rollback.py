"""Automatic rollback selects a backup by its timestamp and collision suffix."""

import json

import pytest

from hermind import hermind_cli


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(hermind_cli.tempfile, "tempdir", str(tmp_path))
    live = tmp_path / "plugins" / "hermind"
    live.mkdir(parents=True)
    (live / "plugin.yaml").write_text("name: hermind\nversion: 1.1.2\n", encoding="utf-8")
    return tmp_path


def backup(home, name, version="1.0.10"):
    path = home / "backups" / name
    path.mkdir(parents=True)
    (path / "plugin.yaml").write_text(f"name: hermind\nversion: {version}\n", encoding="utf-8")
    return path


def preview(capsys, *choice):
    code = hermind_cli.main(["install-hermes", "--rollback", *choice, "--dry-run", "--json"])
    output = capsys.readouterr()
    assert output.err == ""
    return code, json.loads(output.out)


def assert_selected(capsys, expected, *choice):
    code, result = preview(capsys, *choice)
    assert code == 0 and result["ok"] and result["dry_run"], result
    assert result["restored_from"] == str(expected)
    return result


def test_bare_rollback_uses_timestamp_across_versions(home, capsys):
    backup(home, "hermind-plugin-1.0.9-20260101-000000-25", "1.0.9")
    latest = backup(home, "hermind-plugin-1.0.10-20260102-000000")

    result = assert_selected(capsys, latest)

    assert result["restored_version"] == "1.0.10"
    live = home / "plugins" / "hermind" / "plugin.yaml"
    assert live.read_text(encoding="utf-8") == "name: hermind\nversion: 1.1.2\n"


def test_collision_suffix_compares_numerically_across_versions(home, capsys):
    stamp = "20260102-030405"
    backup(home, f"hermind-plugin-1.0.10-rc.1-{stamp}", "1.0.10-rc.1")
    backup(home, f"hermind-plugin-1.0.9-{stamp}-9", "1.0.9")
    latest = backup(home, f"hermind-plugin-1.0.10-rc.1-{stamp}-10", "1.0.10-rc.1")

    assert_selected(capsys, latest)


def test_bare_rollback_ignores_malformed_and_incomplete_candidates(home, capsys):
    good = backup(home, "hermind-plugin-1.0.10-20260102-030405")
    backup(home, "hermind-plugin-z-20260230-030405")
    backup(home, "hermind-plugin-z-20260301-030405-extra")
    backup(home, "hermind-plugin-z-20260301-030405-0")
    (home / "backups" / "hermind-plugin-z-20260301-030405" / "plugin.yaml").mkdir(parents=True)

    assert_selected(capsys, good)


def test_bare_rollback_refuses_when_only_malformed_names_exist(home, capsys):
    backup(home, "hermind-plugin-manual-copy")

    code, result = preview(capsys)

    assert code == 1 and result["ok"] is False
    assert "no plugin backup found" in result["error"]
    assert "restored_from" not in result


def test_bare_rollback_refuses_ambiguous_latest_backup(home, capsys):
    backup(home, "hermind-plugin-1.0.10-20260102-030405-1")
    backup(home, "hermind-plugin-1.0.9-20260102-030405-1", "1.0.9")

    code, result = preview(capsys)

    assert code == 1 and result["ok"] is False
    assert "--rollback BACKUP_DIR" in result["error"]
    assert "restored_from" not in result


def test_explicit_rollback_uses_the_named_backup_without_parsing_its_name(home, capsys):
    backup(home, "hermind-plugin-1.0.10-20260102-030405")
    manual = backup(home, "manual archive", "1.0.8")

    result = assert_selected(capsys, manual, str(manual))

    assert result["restored_version"] == "1.0.8"
