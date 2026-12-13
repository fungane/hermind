"""Edits preserve exact wording while an identical repeat is idempotent."""

import struct


ORIGINAL = "The exhibition catalogue title is Moonlit Clay."


def remember(client):
    result, error = client.call_json("memory_remember", content=ORIGINAL, kind="decision",
                                     keywords="exhibition catalogue title moonlit clay")
    assert not error and result["created"], result
    return result["id"]


def test_case_only_edit_persists_exact_text(mcp_spawn, tmp_path):
    client = mcp_spawn("--db", str(tmp_path / "case.db"), "--write")
    nid = remember(client)
    corrected = ORIGINAL.replace("Moonlit Clay", "MOONLIT CLAY")

    result, error = client.call_json("memory_update", id=nid, content=corrected)
    assert not error and result["id"] == nid and result["updated"] is True, result
    note, error = client.call_json("memory_get", id=nid)
    assert not error and note["content"] == corrected, note
    assert [(h["rel"], h["content"]) for h in note["history"]] == [("version_of", ORIGINAL)]


def test_identical_repeat_preserves_history_and_vector(store, mcp_spawn):
    client = mcp_spawn("--db", store.db_path, "--write")
    nid = remember(client)
    corrected = ORIGINAL.replace("Moonlit Clay", "Glazed Clay")
    assert store.put_vectors("fixture", [(nid, struct.pack("<f", 1.0))]) == 1

    result, error = client.call_json("memory_update", id=nid, content=corrected)
    assert not error and result["updated"] is True, result
    before, error = client.call_json("memory_get", id=nid)
    assert not error and before["content"] == corrected, before
    assert [(h["rel"], h["content"]) for h in before["history"]] == [("version_of", ORIGINAL)]
    assert store.missing_vectors("fixture") == [(nid, corrected)]
    assert store.put_vectors("fixture", [(nid, struct.pack("<f", 1.0))]) == 1

    result, error = client.call_json("memory_update", id=nid, content=corrected)
    assert not error and result == {"id": nid, "updated": True}, result
    after, error = client.call_json("memory_get", id=nid)
    assert not error and after == before, after
    assert store.missing_vectors("fixture") == []
