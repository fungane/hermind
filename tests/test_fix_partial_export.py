import os
import stat
from contextlib import closing, contextmanager
from types import SimpleNamespace

import pytest

from hermind import hermind_cli


@pytest.fixture(params=["json", "jsonl", "markdown"])
def export(request, tmp_path, monkeypatch, store_mod):
    for name in ("HERMIND_DB_KEY", "HERMIND_DB_KEY_FILE"):
        monkeypatch.delenv(name, raising=False)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    db = tmp_path / "hermind.db"
    fmt = request.param
    out = tmp_path / ("notes" if fmt == "markdown" else f"notes.{fmt}")
    with closing(store_mod.DecisionStore(str(db))) as store:
        store.add("The display stand is made of cedar.", kind="state")

    def run(*flags):
        return hermind_cli.main(["export", "--db", str(db), "--format", fmt, "--out", str(out), "--json", *flags])

    return out, run


def output_files(out):
    return [out] if out.is_file() else [p for p in out.rglob("*") if p.is_file()]


@pytest.mark.parametrize("existing", [False, True], ids=["new", "force"])
def test_failed_export_leaves_no_partial_files(export, existing, monkeypatch, capsys):
    out, run = export
    if existing:
        assert run() == 0
    before = {p: p.read_bytes() for p in output_files(out)}
    capsys.readouterr()
    fdopen = os.fdopen
    interrupted = []

    @contextmanager
    def open_with_failure(fd, *args, **kwargs):
        with fdopen(fd, *args, **kwargs) as handle:
            def write(text):
                handle.write(text[:5])
                handle.flush()
                interrupted.append(True)
                raise OSError("simulated disk full")

            yield SimpleNamespace(write=write)

    monkeypatch.setattr(os, "fdopen", open_with_failure)
    code = run("--force") if existing else run()

    assert interrupted and code != 0 and "disk full" in capsys.readouterr().out
    assert {p: p.read_bytes() for p in output_files(out)} == before, "failed export published partial output"
    assert not set(p for p in out.parent.iterdir() if p.name.startswith(".hermind-export-"))


def test_export_without_force_preserves_existing_output(export, capsys):
    out, run = export
    assert run() == 0
    before = {p: p.read_bytes() for p in output_files(out)}
    capsys.readouterr()
    assert run() != 0
    assert "--force" in capsys.readouterr().out
    assert {p: p.read_bytes() for p in output_files(out)} == before


def test_complete_export_writes_private_files(export):
    out, run = export
    assert run() == 0
    files = output_files(out)
    assert any(b"The display stand is made of cedar." in p.read_bytes() for p in files)
    if os.name == "posix":
        assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in files)
