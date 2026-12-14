"""Pre-deletion guidance and the forget cascade after a complete manual edit."""

import json
from contextlib import closing

import pytest


def assert_forget_notice(text):
    text = " ".join(text.lower().split())
    assert "even one tracked source" in text
    assert "entire generated summary" in text
    assert "unrelated text added in a full replacement" in text
    assert "tell the user" in text and "before" in text
    assert "standalone wording free of source references" in text
    assert "identical normalized text" in text
    assert "created=true" in text and "distinct new id" in text


def test_audit_notice_is_visible_in_help_text_and_json_note(store, capsys):
    from hermind import hermind_cli

    fake_key = "sk-" + "A1b2C3d4E5" * 4
    store.add(f"The staging key is {fake_key} for the vendor sandbox.", screen=False)
    args = ["audit-db", "--db", store.db_path]

    with pytest.raises(SystemExit) as help_exit:
        hermind_cli.main(["audit-db", "--help"])
    assert help_exit.value.code == 0
    help_output = capsys.readouterr()
    assert_forget_notice(help_output.out)
    assert help_output.err == ""

    assert hermind_cli.main(args) == 0
    text_output = capsys.readouterr()
    assert_forget_notice(text_output.out)
    assert text_output.out.count("entire generated summary") == 1
    assert "hermind remember --db FILE --json TEXT" in text_output.out
    assert fake_key not in text_output.out
    assert text_output.err == ""

    assert hermind_cli.main([*args, "--json"]) == 0
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert report["ok"] and report["flagged"] == 1
    assert "excerpt" not in report["findings"][0]
    note = report["note"]
    assert_forget_notice(note)
    assert "pattern matching only" in note and "Edit a note with memory_update" in note
    assert note in text_output.out
    assert fake_key not in output.out
    assert output.err == ""


def test_forget_tool_descriptions_warn_before_call(pkg, mcp_spawn, tmp_path):
    provider = pkg.HermindProvider()
    hermes_tools = {tool["name"]: tool for tool in provider.get_tool_schemas()}
    client = mcp_spawn("--db", str(tmp_path / "notice.db"), "--write", "--tools", "forget,update")
    mcp_tools = {tool["name"]: tool for tool in client.request("tools/list")["result"]["tools"]}

    for tools, schema in ((hermes_tools, "parameters"), (mcp_tools, "inputSchema")):
        forget = tools["memory_forget"]
        assert_forget_notice(forget["description"])
        assert "memory_remember" in forget["description"]
        assert "offer a private backup first" in forget["description"].lower()
        assert "retain forgotten data" in forget["description"]
        assert forget[schema]["required"] == ["id"]
        assert set(forget[schema]["properties"]) == {"id"}
        assert "keeps its tracked sources" in tools["memory_update"]["description"]
    assert client.stderr() == ""


def test_forget_deletes_full_replacement_but_keeps_verified_new_note(tmp_path, store_mod, mcp_spawn, capsys):
    from hermind import hermind_cli
    from hermind.export_notes import run_export

    db = str(tmp_path / "cascade.db")
    source_text = "The cabinet contains a carnelian clasp."
    other_text = "The exhibit includes a rosewood stand."
    replacement = "Staff inspect the hygrometer every Tuesday."
    standalone = "The gallery checks humidity each Tuesday."
    with closing(store_mod.DecisionStore(db)) as store:
        source, _ = store.add(source_text, kind="decision")
        other, _ = store.add(other_text, kind="decision")
        [summary] = store.replace_summaries("cabinet", [("A carnelian clasp is on a rosewood stand.", [source, other])])
        original = store.get(summary)["content"]

    client = mcp_spawn("--db", db, "--write", "--tools", "update,get,forget")
    assert client.call_json("memory_update", id=summary, content=replacement) == ({"id": summary, "updated": True}, False)
    edited, error = client.call_json("memory_get", id=summary)
    assert not error and edited["content"] == replacement
    [version] = edited["history"]
    assert version["content"] == original

    def remember(text):
        assert hermind_cli.main(["remember", "--db", db, "--kind", "decision", "--json", text]) == 0
        return json.loads(capsys.readouterr().out)

    duplicate = remember(replacement)
    assert duplicate["created"] is False and duplicate["id"] == summary
    saved = remember(standalone)
    new_id = saved["id"]
    assert saved["created"] is True and new_id not in {source, other, summary, version["id"]}
    assert saved["kind"] == "decision" and saved["expires"] is None
    kept, error = client.call_json("memory_get", id=new_id)
    assert not error and kept["id"] == new_id and kept["content"] == standalone
    with closing(store_mod.DecisionStore(db)) as store:
        assert summary in {note["id"] for note in store.search("hygrometer", kind="summary")}

    assert client.call_json("memory_forget", id=source) == ({"id": source, "deleted": True}, False)
    assert client.close() == 0

    assert hermind_cli.main(["remember", "--db", db, "--json", replacement]) == 2
    refused = json.loads(capsys.readouterr().out)
    assert refused["ok"] is False and "forgotten earlier" in refused["error"]
    assert "created" not in refused and "id" not in refused

    with closing(store_mod.DecisionStore(db)) as store:
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 6
        assert all(store.get(note_id) is None for note_id in (source, summary, version["id"]))
        assert all(store.is_forgotten(text) for text in (source_text, original, replacement))
        assert store.search("carnelian", include_history=True) == []
        assert store.search("hygrometer", include_history=True) == []
        assert new_id in {note["id"] for note in store.search("gallery humidity")}

        expected = {other: other_text, new_id: standalone}
        records = json.loads(run_export(store)["text"])
        assert {note["id"]: note["content"] for note in records} == expected
        assert all(not note["links"] for note in records)

        output = run_export(store, fmt="jsonl", include_history=True)["text"]
        lines = [json.loads(line) for line in output.splitlines()]
        assert {line["hermind"]["id"]: line["hermind"]["content"] for line in lines} == expected

        folder = tmp_path / "export"
        result = run_export(store, fmt="markdown", out=str(folder), include_history=True)
        assert result["exported"] == len(expected)
        markdown = "\n".join(path.read_text(encoding="utf-8") for path in folder.rglob("*.md"))
        assert all(text in markdown for text in expected.values())
        assert all(text not in markdown for text in (source_text, original, replacement))
