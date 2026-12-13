import json
import sqlite3

import pytest


USER = "We chose obsidian fittings for the telescope."
ASSISTANT = "The fittings are ready."
FIRST = f"User: {USER}\nAssistant: {ASSISTANT}"
SECOND = "The telescope originally used a mahogany cradle."
BASE = "The alder telescope uses a motorized equatorial mount with a steel tripod"


@pytest.fixture
def merged_chain(store):
    first = store.add(FIRST, "tech")[0]
    assert store.update(first, SECOND)
    assert store.update(first, BASE + ".")
    versions = {row["content"]: row["id"] for row in store.history(first)}
    assert set(versions) == {FIRST, SECOND}

    middle = store.add(BASE + " and brass fittings.", "tech")[0]
    assert store.consolidate()["merged"] == 1
    assert store.get(first)["canonical_id"] == middle
    final = store.add(BASE + " and brass fittings and removable wheels.", "tech")[0]
    assert store.consolidate()["merged"] == 1
    assert store.get(middle)["canonical_id"] == final
    assert {row["id"]: row["rel"] for row in store.history(final)} == {
        first: "merged_into", middle: "merged_into",
        versions[FIRST]: "version_of", versions[SECOND]: "version_of",
    }
    return final, first


def test_nested_history_is_removed(store, store_mod, merged_chain):
    from hermind.export_notes import run_export

    final, first = merged_chain
    unrelated = store.add("The pantry shelves are lined with cork.", "decision")[0]
    assert [row["id"] for row in store.search("obsidian")] == [final]
    assert FIRST in {row["content"] for row in json.loads(run_export(store)["text"])}

    assert store.forget(final)
    assert store.search("obsidian") == []
    assert {row["id"] for row in json.loads(run_export(store)["text"])} == {unrelated}
    assert not store.restore(first)
    for text in (FIRST, SECOND):
        assert store.is_forgotten(text)
        with pytest.raises(store_mod.RefusedWrite, match="forgotten"):
            store.add(text, "tech")

def test_nested_versions_block_recapture(pkg, store, merged_chain, tmp_path):
    final, _ = merged_chain
    assert store.forget(final)
    provider = pkg.HermindProvider(config={"db_path": store.db_path, "consolidate_on_init": False})
    provider.initialize("garden-session", hermes_home=str(tmp_path))
    try:
        provider.sync_turn(USER, ASSISTANT)
        provider.sync_turn("We picked a frame for the map.", "The oak frame fits.")
        assert [row["content"] for row in store.list(kind="chat")] == [
            "User: We picked a frame for the map.\nAssistant: The oak frame fits."
        ]
    finally:
        provider.shutdown()


def test_undo_before_forget_preserves_separate_note(store):
    edited = store.add("The exhibit originally opened in the morning.", "decision")[0]
    original = store.get(edited)["content"]
    assert store.update(edited, "The exhibit now opens after lunch.")
    history_id = store.history(edited)[0]["id"]
    separate, created = store.add(original, "decision")
    assert created and separate != history_id
    assert store.fold_notes(separate, edited, "merged")
    assert store.restore(separate)
    assert store.forget(edited)
    assert store.get(history_id) is None
    assert store.is_forgotten(original)
    assert store.get(separate)["status"] == "active"
    assert store.get(separate)["content"] == original


def test_forget_rolls_back_when_final_link_cleanup_fails(store, store_mod, merged_chain):
    final, _ = merged_chain
    before = store.list(include_hidden=True)
    history_before = store.history(final)
    store.conn.execute("""CREATE TRIGGER stop_forget BEFORE DELETE ON note_links
        BEGIN SELECT RAISE(ABORT, 'injected cleanup failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="injected cleanup failure"):
        store.forget(final)
    reader = store_mod.DecisionStore(store.db_path)
    try:
        assert {row["id"]: row for row in reader.list(include_hidden=True)} == {
            row["id"]: row for row in before
        }
        assert {row["id"]: row for row in reader.history(final)} == {
            row["id"]: row for row in history_before
        }
        assert [row["id"] for row in reader.search("obsidian")] == [final]
        assert all(not reader.is_forgotten(row["content"]) for row in before)
    finally:
        reader.close()
    store.conn.execute("DROP TRIGGER stop_forget")
    assert store.forget(final)
    assert store.get(final) is None
