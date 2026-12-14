"""Exercise Hermes plugin replacement with synthetic profiles and real CLI entry points."""

import importlib.util
import json
import os
import shlex
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from hermind import hermind_cli


ROOT = Path(__file__).resolve().parents[1] / "hermind"
SECRET = "synthetic-config-secret-789"
NOTE = "The sample cabinet is made of maple."


@pytest.fixture
def profile(tmp_path):
    home = tmp_path / "home" / ".hermes" / "profiles" / "fixture"
    plugin = home / "plugins" / "hermind"
    plugin.mkdir(parents=True)
    (plugin / "plugin.yaml").write_text("name: hermind\nversion: 1.0.0\n", encoding="utf-8")
    (plugin / "store.py").write_bytes(b"# Existing plugin marker\n")
    return home


@pytest.fixture
def yaml_available():
    if importlib.util.find_spec("yaml") is None:
        pytest.skip("this case exercises the optional YAML reader")


def write_config(profile, settings):
    (profile / "config.yaml").write_text(
        f"memory: {{provider: hermind}}\napi_key: {SECRET}\n{settings}\n", encoding="utf-8",
    )


def seed(db, store_mod, version=6):
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(store_mod.DecisionStore(str(db))) as store:
        store.add(NOTE, kind="state")
        store.conn.execute(f"PRAGMA user_version={version}")
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")


def files_under(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def windows_git_bash():
    git = shutil.which("git.exe")
    roots = list(Path(git).resolve().parents[1:3]) if git else []
    roots.extend(Path(os.environ[key]) / "Git" for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")
                 if os.environ.get(key))
    for root in roots:
        bin_dir = root / "usr" / "bin"
        bash = bin_dir / "bash.exe"
        if (bash.is_file() and (root / "cmd" / "git.exe").is_file()
                and (bin_dir / "msys-2.0.dll").is_file()):
            return bash
    pytest.fail("Git for Windows Bash (Git/usr/bin/bash.exe) is required for the deploy wrapper test")


def run(profile, *flags, deploy=False, stdlib_only=False):
    home = profile.parents[2]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HERMIND_", "HERMES_", "PYTHON"))}
    env.update(HOME=str(home), USERPROFILE=str(home), TMPDIR=str(home), TEMP=str(home), TMP=str(home),
               SAMPLE_DB=str(profile / "unused.db"), PYTHONDONTWRITEBYTECODE="1")
    if deploy and os.name == "nt":
        bash = windows_git_bash()
        script = ROOT / "tools" / "deploy.sh"
        assert b"\r" not in script.read_bytes(), f"{script} must use LF line endings"
        shim_dir = home / "test-bin"
        shim_dir.mkdir(exist_ok=True)
        shim = shim_dir / "python3"
        python = shlex.quote(Path(sys.executable).as_posix())
        shim.write_text(f'#!/bin/bash\nexec {python} "$@"\n', encoding="utf-8", newline="\n")
        shim.chmod(0o755)
        env["PATH"] = os.pathsep.join((str(shim_dir), str(bash.parent), env.get("PATH", os.defpath)))
        env.pop("BASH_ENV", None)
        args = [str(bash), "--noprofile", "--norc", script.as_posix(), profile.name]
    elif deploy:
        env["PATH"] = os.pathsep.join((str(Path(sys.executable).parent), env.get("PATH", os.defpath)))
        args = ["bash", str(ROOT / "tools" / "deploy.sh"), profile.name]
    else:
        python = [sys.executable, "-I", "-B", *(["-S"] if stdlib_only else [])]
        args = [*python, str(ROOT / "hermind_cli.py"), "install-hermes", "--hermes-home", str(profile), "--json", *flags]
    return subprocess.run(args, cwd=home, env=env, capture_output=True, text=True, timeout=60)


def assert_refused(result, message, *, deploy=False):
    assert SECRET not in result.stdout + result.stderr
    assert result.stderr == ""
    assert result.returncode == 1, result.stdout
    if deploy:
        assert result.stdout.startswith("FAILED")
        assert message in result.stdout
    else:
        data = json.loads(result.stdout)
        assert data["ok"] is False and message in data["error"], data


@pytest.mark.parametrize("flags", [(), ("--dry-run",)], ids=["apply", "dry-run"])
@pytest.mark.parametrize("location", ["custom", "explicit-legacy"])
def test_install_refuses_configured_future_database(profile, store_mod, yaml_available, location, flags):
    if location == "custom":
        db = profile.parents[2] / "elsewhere" / "art.db"
        setting = str(db)
    else:
        db = profile / "decision_memory.db"
        seed(profile / "hermind.db", store_mod)
        setting = "${HERMES_HOME}/decision_memory.db"
    seed(db, store_mod, version=7)
    write_config(profile, f"plugins:\n  hermind:\n    db_path: {json.dumps(setting)}")
    before = files_under(profile.parents[2])

    result = run(profile, *flags)

    assert_refused(result, "schema 7")
    assert files_under(profile.parents[2]) == before
    assert not (profile / "backups").exists()


def test_deploy_refuses_profile_relative_token_before_replacement(profile, store_mod, yaml_available):
    if os.name != "nt" and shutil.which("bash") is None:
        pytest.skip("deploy wrapper requires bash")
    db = profile / "data" / "art.db"
    seed(db, store_mod, version=7)
    write_config(profile, "plugins: {hermind: {db_path: '$HERMES_HOME/data/art.db'}}")
    before = files_under(profile)

    assert_refused(run(profile, deploy=True), "schema 7", deploy=True)
    assert files_under(profile) == before
    assert not (profile / "backups").exists()


@pytest.mark.parametrize("flags", [(), ("--dry-run",)], ids=["apply", "dry-run"])
def test_rollback_refuses_configured_database_unsupported_by_previous_plugin(profile, store_mod, yaml_available, flags):
    candidate = profile / "previous"
    candidate.mkdir()
    for name in hermind_cli.runtime_files():
        shutil.copy2(hermind_cli.runtime_source(name), candidate / name)
    schema = candidate / "store_common.py"
    text = schema.read_text(encoding="utf-8")
    assert "SCHEMA_VERSION = 6" in text
    schema.write_text(text.replace("SCHEMA_VERSION = 6", "SCHEMA_VERSION = 5"), encoding="utf-8")
    seed(profile / "art.db", store_mod)
    write_config(profile, "plugins: {decision-memory: {db_path: '$HERMES_HOME/art.db'}, hermind: {}}")
    before = files_under(profile)

    assert_refused(run(profile, "--rollback", str(candidate), *flags), "schema 6")
    assert files_under(profile) == before
    assert not list((profile / "plugins").glob("hermind.replaced-*"))


def test_install_and_rollback_check_the_selected_database(profile, store_mod, yaml_available):
    plugin = profile / "plugins" / "hermind"
    for name in hermind_cli.runtime_files():
        if name != "plugin.yaml":
            shutil.copy2(hermind_cli.runtime_source(name), plugin / name)
    with (plugin / "store.py").open("ab") as old_store:
        old_store.write(b"\n# Existing plugin marker\n")
    original_plugin = files_under(plugin)
    default = profile / "hermind.db"
    seed(default, store_mod, version=7)
    db = profile / "sub dir" / "art.db"
    seed(db, store_mod)
    write_config(profile, "settings: &defaults {db_path: unused.db}\n"
                 "plugins:\n  hermind: {<<: *defaults, db_path: '${HERMES_HOME}/sub dir/art.db'}")
    before = files_under(profile)

    preview = run(profile, "--dry-run")
    assert preview.returncode == 0, preview.stdout + preview.stderr
    assert json.loads(preview.stdout)["verify"]["active_notes"] == 1
    assert files_under(profile) == before

    applied = run(profile)
    assert applied.returncode == 0, applied.stdout + applied.stderr
    assert SECRET not in preview.stdout + preview.stderr + applied.stdout + applied.stderr
    result = json.loads(applied.stdout)
    assert Path(result["db"]["path"]) == db
    assert result["verify"] == {"opens_database_copy": True, "active_notes": 1, "files_identical": True}
    assert (Path(result["plugin_backup"]) / "store.py").read_bytes() == before[Path("plugins/hermind/store.py")]
    (archive,) = (profile / "backups" / "db").glob("*.db")
    with closing(sqlite3.connect(archive)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (6,)
        assert conn.execute("SELECT content FROM notes").fetchall() == [(NOTE,)]
    rollback = run(profile, "--rollback", result["plugin_backup"])
    assert rollback.returncode == 0, rollback.stdout + rollback.stderr
    assert json.loads(rollback.stdout)["verify"]["active_notes"] == 1
    assert SECRET not in rollback.stdout + rollback.stderr
    assert files_under(plugin) == original_plugin
    for path in (db, default, profile / "config.yaml"):
        assert path.read_bytes() == before[path.relative_to(profile)]


def test_explicit_new_location_does_not_fall_back_to_legacy_file(profile, store_mod, yaml_available):
    seed(profile / "decision_memory.db", store_mod, version=7)
    write_config(profile, "plugins: {hermind: {db_path: '${HERMES_HOME}/hermind.db'}}")
    before = files_under(profile)

    result = run(profile, "--dry-run")

    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["db"] == {"path": str(profile / "hermind.db"), "state": "missing"}
    assert files_under(profile) == before


def test_configured_database_inside_plugin_is_protected(profile, store_mod, yaml_available):
    seed(profile / "plugins" / "hermind" / "art.db", store_mod)
    write_config(profile, "plugins: {hermind: {db_path: '$HERMES_HOME/plugins/hermind/art.db'}}")
    before = files_under(profile)

    assert_refused(run(profile), "inside the replaceable plugin directory")
    assert files_under(profile) == before
    assert not (profile / "backups").exists()


@pytest.mark.parametrize("config", [None, " \n", "memory: {provider: hermind}\n", "plugins: {hermind: {db_path: '$HERMES_HOME/hermind.db'}}"])
def test_normal_legacy_fallback(profile, store_mod, request, config):
    stdlib_only = config in (None, " \n")
    if not stdlib_only:
        request.getfixturevalue("yaml_available")
    if config is not None:
        (profile / "config.yaml").write_text(config, encoding="utf-8")
    db = profile / "decision_memory.db"
    seed(db, store_mod)
    before = files_under(profile)

    result = run(profile, "--dry-run", stdlib_only=stdlib_only)

    assert result.returncode == 0, result.stdout + result.stderr
    data = json.loads(result.stdout)
    assert Path(data["db"]["path"]) == db and data["verify"]["opens_database_copy"]
    assert files_under(profile) == before


@pytest.mark.parametrize("settings", [
    "plugins: {hermind: {db_path: 'relative/synthetic-config-secret-789.db'}}",
    "plugins: {hermind: {db_path: '${SAMPLE_DB}'}}",
    "plugins: {hermind: {db_path: '$HERMES_HOME_SUFFIX/art.db'}}",
    "plugins: {hermind: {db_path: [synthetic-config-secret-789]}}",
    "plugins: {hermind: {db_path: '$HERMES_HOME/first.db', db_path: '$HERMES_HOME/second.db'}}",
    "plugins: {hermind: {db_path: [synthetic-config-secret-789}",
])
def test_unverifiable_configuration_fails_without_echoing_values(profile, yaml_available, settings):
    write_config(profile, settings)
    before = files_under(profile)

    assert_refused(run(profile), "config.yaml")
    assert files_under(profile) == before
    assert not (profile / "backups").exists()


def test_nonempty_yaml_without_parser_fails_with_remedy(profile):
    write_config(profile, "plugins: {hermind: {db_path: '$HERMES_HOME/data/art.db'}}")
    before = files_under(profile)

    assert_refused(run(profile, stdlib_only=True), "PyYAML")
    assert files_under(profile) == before
    assert not (profile / "backups").exists()
