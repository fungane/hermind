import json

import pytest


@pytest.fixture
def legacy_restore(store):
    first = store.add("A moonstone brooch rests on a linen pad.", "decision")[0]
    middle = store.add("A bronze sundial is on the pedestal.", "decision", scope="shared")[0]
    root = store.add("A wooden flute is in the display case.", "decision")[0]
    older = store.add("The gallery holds a plaster cast.", "decision", scope="gallery")[0]
    assert store.update(first, "A moonstone brooch rests on a velvet pad.")
    [version] = store.history(first)
    assert store.fold_notes(older, first, "superseded")
    assert store.fold_notes(first, middle, "merged")
    assert store.fold_notes(middle, root, "merged")

    # Reproduce the old restore, which left flattened descendant pointers behind.
    with store.conn:
        store.conn.execute("UPDATE notes SET status='active', canonical_id=NULL, locked=1 WHERE id=?", (middle,))
        store.conn.execute("DELETE FROM note_links WHERE src=? AND dst=? AND rel='merged_into'", (middle, root))
        store.conn.execute("UPDATE notes SET proof_count=1 WHERE id=?", (root,))
    return first, middle, root, older, version["id"]


@pytest.mark.parametrize("fmt", ["json", "jsonl"])
@pytest.mark.parametrize("scope", [None, "gallery"])
def test_export_resolves_the_restored_branch_in_bulk(store, legacy_restore, fmt, scope):
    from hermind.export_notes import run_export

    first, middle, root, older, version = legacy_restore
    expected_links = {first: (middle, "merged_into"), older: (first, "superseded_by"), version: (first, "version_of")}
    stored = dict(store.conn.execute("SELECT id, canonical_id FROM notes WHERE canonical_id IS NOT NULL"))
    assert stored == dict.fromkeys(expected_links, root)
    assert store.get(first)["canonical_id"] == middle

    before = store.conn.total_changes
    statements = []
    store.conn.set_trace_callback(statements.append)
    try:
        result = run_export(store, fmt=fmt, include_history=fmt == "jsonl", scope=scope)
    finally:
        store.conn.set_trace_callback(None)

    if fmt == "jsonl":
        lines = [json.loads(line) for line in result["text"].splitlines()]
        entities = {line["hermind"]["id"]: line for line in lines if line["type"] == "entity"}
        records = {note_id: entity["hermind"] for note_id, entity in entities.items()}
    else:
        records = {row["id"]: row for row in json.loads(result["text"])}
    if scope:
        assert set(records) == {older}
        expected_links = {older: expected_links[older]}
    if fmt == "jsonl":
        relations = {(line["from"], line["to"], line["relationType"]) for line in lines if line["type"] == "relation"}
        assert relations == {(f"hermind-note-{src}", f"hermind-note-{dst}", rel)
                             for src, (dst, rel) in expected_links.items() if dst in records}
    for note_id, (dst, rel) in expected_links.items():
        assert records[note_id]["canonical_id"] == middle
        assert records[note_id]["links"] == [{"to": dst, "rel": rel}]
        if fmt == "jsonl":
            assert f"(an older version of hermind-note-{middle}, kept for history)" in entities[note_id]["observations"][0]
    assert store.conn.total_changes == before
    assert not store.conn.in_transaction
    assert sum(sql.lstrip().upper().startswith(("SELECT", "WITH")) for sql in statements) <= 4


@pytest.mark.parametrize("corruption", ["missing", "competing", "cycle", "dangling", "rejected", "wrong_relation"])
def test_export_preserves_stored_values_when_the_history_cannot_be_resolved(store, legacy_restore, corruption):
    from hermind.export_notes import run_export

    first, middle, root, older, version = legacy_restore
    with store.conn:
        if corruption == "missing":
            store.conn.execute("DELETE FROM note_links WHERE src=?", (first,))
        elif corruption == "competing":
            store.conn.execute("INSERT INTO note_links VALUES (?,?,'version_of',1)", (first, middle))
        elif corruption == "cycle":
            store.conn.execute("UPDATE note_links SET dst=? WHERE src=?", (older, first))
        elif corruption == "dangling":
            store.conn.execute("UPDATE note_links SET dst=-1 WHERE src=?", (first,))
        elif corruption == "rejected":
            store.conn.execute("UPDATE notes SET status='rejected' WHERE id=?", (middle,))
        else:
            store.conn.execute("UPDATE note_links SET rel='superseded_by' WHERE src=?", (first,))
    raw_links = [{"to": dst, "rel": rel} for dst, rel in store.conn.execute(
        "SELECT dst, rel FROM note_links WHERE src=? ORDER BY dst, rel", (first,))]
    records = {row["id"]: row for row in json.loads(run_export(store)["text"])}
    assert [records[note_id]["canonical_id"] for note_id in (first, older, version)] == [root] * 3
    assert records[first]["links"] == raw_links
