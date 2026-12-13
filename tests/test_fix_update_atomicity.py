"""A failed MCP edit leaves the original note, history, and indexes intact."""

import sqlite3
import struct
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event

import pytest


ORIGINAL = "The Marigold exhibition uses blue display labels."
EDITED = "The Marigold exhibition uses orange display labels."


@pytest.mark.parametrize("column", ["content", "review"])
def test_failed_edit_rolls_back_including_review(store, mcp_spawn, column):
    nid, created = store.add(ORIGINAL, kind="decision", entities=["Marigold"], pinned=True)
    assert created
    assert store.put_vectors("fixture", [(nid, struct.pack("<f", 1.0))]) == 1
    client = mcp_spawn("--db", store.db_path, "--write")

    def state():
        return {
            "note": store.get(nid),
            "history": store.history(nid),
            "search": [n["content"] for n in store.search("Marigold display labels")],
            "entities": store.note_entities([nid]),
            "missing_vectors": store.missing_vectors("fixture"),
            "core": store.core_summary(),
        }

    before = state()
    assert before["search"] == [ORIGINAL] and ORIGINAL in before["core"]
    assert before["history"] == before["missing_vectors"] == []
    with closing(sqlite3.connect(store.db_path)) as db, db:
        db.execute(f"""CREATE TRIGGER fail_edit BEFORE UPDATE OF {column} ON notes
                       WHEN OLD.id = {nid} AND NEW.{column} <> OLD.{column}
                       BEGIN SELECT RAISE(ABORT, 'synthetic write failure'); END""")

    result, error = client.call_json("memory_update", id=nid, content=EDITED)
    assert error and "IntegrityError" in result["error"], result
    assert state() == before


def test_pinned_edit_redacts_text_and_waits_for_review(store, mcp_spawn):
    nid, created = store.add(ORIGINAL, kind="decision", pinned=True)
    assert created and ORIGINAL in store.core_summary()
    client = mcp_spawn("--db", store.db_path, "--write")
    canary = "syntheticwordcanary"
    result, error = client.call_json("memory_update", id=nid, content=f"{EDITED} <private>{canary}</private>",
                                     keywords=f"exhibition display <private>{canary}</private>")

    assert not error and result["updated"] and "pinned note" in result["review"], result
    [note] = store.list_pending()
    assert (note["id"], note["content"], note["keywords"]) == (
        nid, f"{EDITED} [REDACTED]", "exhibition display [REDACTED]",
    )
    assert EDITED not in store.core_summary()
    assert [h["content"] for h in store.history(nid)] == [ORIGINAL]
    assert not store.search(canary)


def test_failed_entity_link_leaves_no_cached_entity(store):
    nid, _ = store.add(ORIGINAL, kind="decision")
    venue = "Celadon Gallery"
    assert not store.detect_entities(venue)
    with store.conn:
        store.conn.execute(f"""CREATE TRIGGER fail_link BEFORE INSERT ON note_entities
                             WHEN NEW.note_id = {nid}
                             BEGIN SELECT RAISE(ABORT, 'synthetic link failure'); END""")

    with pytest.raises(sqlite3.IntegrityError, match="synthetic link failure"):
        store.update(nid, f"The exhibition moves to {venue}.")

    assert not store.detect_entities(venue)
    assert store.get(nid)["content"] == ORIGINAL
    assert not store.history(nid)


def test_unchanged_pinned_note_stays_confirmed(store, mcp_spawn):
    nid, _ = store.add(ORIGINAL, kind="decision", pinned=True)
    client = mcp_spawn("--db", store.db_path, "--write")

    result, error = client.call_json("memory_update", id=nid, content=ORIGINAL)

    assert not error and result == {"id": nid, "updated": True}
    assert store.get(nid)["review"] == "active"
    assert not store.history(nid)


def test_edit_uses_pin_state_committed_by_another_writer(provider):
    store = provider._store
    provider._config["remember_review"] = "auto"
    nid, _ = store.add(ORIGINAL, kind="decision")
    writing = Event()

    def trace(sql):
        if sql.startswith(("BEGIN IMMEDIATE", "DELETE FROM vectors WHERE note_id=")):
            writing.set()

    store.conn.set_trace_callback(trace)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with closing(sqlite3.connect(store.db_path)) as db, db:
                db.execute("UPDATE notes SET pinned=1 WHERE id=?", (nid,))
                result = pool.submit(provider.handle_tool_call, "memory_update", {"id": nid, "content": EDITED})
                assert writing.wait(timeout=3)
            assert "pinned note" in result.result(timeout=5)
    finally:
        store.conn.set_trace_callback(None)
    assert store.get(nid)["review"] == "pending"
