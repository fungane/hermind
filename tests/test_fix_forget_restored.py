"""Explicit forget follows edit history even after a version is restored."""

import json

import pytest


USER = "The amber cabinet contains an ivory compass."
ASSISTANT = "The compass is ready for display."
OLD = f"User: {USER}\nAssistant: {ASSISTANT}"
CURRENT = "The amber cabinet now contains a slate compass."


@pytest.mark.parametrize("case", ["unrestored", "direct", "nested"])
def test_forget_removes_edit_history(provider, store_mod, case):
    from hermind.export_notes import run_export

    store = provider._store
    edited = store.add(OLD, "decision")[0]
    assert store.update(edited, CURRENT)
    version = store.history(edited)[0]["id"]
    target = edited
    if case == "nested":
        middle = store.add("The amber cabinet also holds a map.", "decision")[0]
        target = store.add("The amber cabinet holds a map and an atlas.", "decision")[0]
        assert store.fold_notes(edited, middle, "merged")
        assert store.fold_notes(middle, target, "merged")
    if case != "unrestored":
        assert store.restore(version)
        assert store.get(version)["status"] == "active"
        assert store.get(version)["canonical_id"] is None
        assert version in {row["id"] for row in store.search("ivory compass")}
    assert {row["id"]: row["rel"] for row in store.history(target)}[version] == "version_of"
    assert OLD in {row["content"] for row in json.loads(run_export(store)["text"])}

    result = json.loads(provider.handle_tool_call("memory_forget", {"id": target}))
    assert result == {"id": target, "deleted": True}
    assert store.get(target) is None
    leaks = {
        "get": store.get(version) is not None,
        "search": any(row["content"] == OLD for row in store.search("ivory compass")),
        "history search": any(row["content"] == OLD for row in store.search("ivory compass", include_history=True)),
        "export": OLD in {row["content"] for row in json.loads(run_export(store)["text"])},
        "missing tombstone": not store.is_forgotten(OLD),
    }
    provider.sync_turn(USER, ASSISTANT)
    provider.sync_turn("The map frame is oak.", "The frame fits the map.")
    captured = {row["content"] for row in store.list(kind="chat")}
    assert "User: The map frame is oak.\nAssistant: The frame fits the map." in captured
    leaks["recapture"] = OLD in captured
    assert not any(leaks.values()), leaks
    with pytest.raises(store_mod.RefusedWrite, match="forgotten"):
        store.add(OLD, "decision")


def test_forget_refuses_restored_edit_outside_scope(provider):
    store = provider._store
    target = store.add(CURRENT, "decision")[0]
    version = store.add_older_version(target, OLD, kind="decision", created_at=store.get(target)["created_at"],
                                      scope="hidden")
    assert store.restore(version)
    before = store.get(target), store.history(target)
    assert before[1][0]["id"] == version and before[1][0]["status"] == "active"

    result = json.loads(provider.handle_tool_call("memory_forget", {"id": target}))

    assert result.get("refused") and "scope" in result["error"], result
    assert (store.get(target), store.history(target)) == before
    assert all(not store.is_forgotten(text) for text in (OLD, CURRENT))

    assert store.forget(target)
    assert store.get(target) is None and store.get(version) is None
    assert all(store.is_forgotten(text) for text in (OLD, CURRENT))
