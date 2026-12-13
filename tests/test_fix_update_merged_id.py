"""Editing a merged duplicate through MCP targets the live note and its access policy."""

import pytest


TUESDAY = "The Marigold exhibition opening reception takes place on Tuesday in the sculpture gallery."
FREE_TUESDAY = TUESDAY + " Entry is free."
FREE_FRIDAY = FREE_TUESDAY.replace("Tuesday", "Friday")
KEYWORDS = "marigold exhibition opening reception sculpture"


def merge_exhibition(store, *, pinned=False):
    old, _ = store.add(TUESDAY, kind="decision", keywords=KEYWORDS)
    kept, _ = store.add(FREE_TUESDAY, kind="decision", keywords=KEYWORDS, pinned=pinned)
    stats = store.consolidate()
    assert (stats["merged"], stats["superseded"]) == (1, 0)
    assert [(n["id"], n["rel"]) for n in store.history(kept)] == [(old, "merged_into")]
    assert [(n["id"], n["content"]) for n in store.list()] == [(kept, FREE_TUESDAY)]
    return old, kept


@pytest.fixture
def exhibition(store, mcp_spawn):
    old, kept = merge_exhibition(store)
    return mcp_spawn("--db", store.db_path, "--write"), old, kept


@pytest.mark.parametrize("target", ["merged", "active"])
def test_opening_edit_updates_the_live_note(store, exhibition, target):
    client, old, kept = exhibition
    result, error = client.call_json("memory_update", id=old if target == "merged" else kept,
                                     content=FREE_FRIDAY)
    assert not error and result["updated"] is True, result
    found, error = client.call_json("memory_search", query=KEYWORDS, detail="more")
    assert not error, found
    assert [(n["id"], n["content"]) for n in found["results"]] == [(kept, FREE_FRIDAY)], result
    assert result["id"] == kept
    assert store.get(kept)["status"] == "active"
    assert {(n["rel"], n["content"]) for n in store.history(kept)} == {
        ("merged_into", TUESDAY), ("version_of", FREE_TUESDAY),
    }
    assert store.count() == 3


def test_edit_through_merged_id_applies_pinned_note_review(store, mcp_spawn):
    old, kept = merge_exhibition(store, pinned=True)
    client = mcp_spawn("--db", store.db_path, "--write")
    assert FREE_TUESDAY in store.core_summary()

    result, error = client.call_json("memory_update", id=old, content=FREE_FRIDAY)
    assert not error and result.get("updated") is True, result
    assert "pinned note" in result.get("review", ""), result
    assert [(n["id"], n["content"]) for n in store.list_pending()] == [(kept, FREE_FRIDAY)]
    assert FREE_FRIDAY not in store.core_summary()


def test_edit_through_merged_id_stays_pending(store, mcp_spawn):
    old, _ = store.add(TUESDAY, kind="decision")
    kept, _ = store.add(FREE_TUESDAY, kind="decision", review="pending")
    assert store.fold_notes(old, kept, "merged")
    client = mcp_spawn("--db", store.db_path, "--write")

    result, error = client.call_json("memory_update", id=old, content=FREE_FRIDAY)

    assert not error and result["id"] == kept and result["updated"] is True, result
    assert "held for the maintainer" in result["review"]
    assert [(n["id"], n["content"]) for n in store.list_pending()] == [(kept, FREE_FRIDAY)]


def test_store_update_redirects_and_keeps_its_bool_result(store):
    old, kept = merge_exhibition(store)

    assert store.update(old, FREE_FRIDAY) is True
    assert store.get(kept)["content"] == FREE_FRIDAY
    assert store.get(old)["content"] == TUESDAY
    assert store.update(kept + 100, FREE_FRIDAY) is False


def test_read_only_mcp_cannot_edit_a_merged_id(store, exhibition, mcp_spawn):
    _, old, _ = exhibition
    before = store.list(include_hidden=True)
    reader = mcp_spawn("--db", store.db_path)
    result = reader.request("tools/call", {
        "name": "memory_update", "arguments": {"id": old, "content": FREE_FRIDAY},
    })
    assert "Unknown tool" in result.get("error", {}).get("message", ""), result
    assert store.list(include_hidden=True) == before


@pytest.mark.parametrize("scope,hidden", [("gallery", "source"), ("gallery", "intermediate"),
                                           ("gallery", "target"), ("*", "intermediate"), ("gallery", None)])
def test_mcp_checks_every_scope_in_a_merge_chain(store, mcp_spawn, scope, hidden):
    ids = {role: store.add(text, kind="decision", scope="annex" if hidden == role else note_scope)[0]
           for role, text, note_scope in (("source", TUESDAY, "gallery"), ("target", FREE_TUESDAY, "gallery"),
                                          ("intermediate", TUESDAY + " Doors open at noon.", "shared"))}
    old, middle, kept = (ids[role] for role in ("source", "intermediate", "target"))
    assert store.fold_notes(old, middle, "merged")
    assert store.fold_notes(middle, kept, "merged")
    before = store.list(include_hidden=True, scope="*")
    client = mcp_spawn("--db", store.db_path, "--scope", scope, "--write")

    result, error = client.call_json("memory_update", id=old, content=FREE_FRIDAY)

    if hidden and scope != "*":
        assert error and f"no note #{old}." in result["error"], result
        assert store.list(include_hidden=True, scope="*") == before
    else:
        assert not error and result == {"id": kept, "updated": True}, result
        assert store.get(kept)["content"] == FREE_FRIDAY
        assert store.get(old)["content"] == TUESDAY


@pytest.mark.parametrize("target", ["version", "merged-with-version-link", "superseded",
                                    "merged-then-superseded", "rejected", "missing"])
def test_inactive_ids_cannot_claim_an_edit(store, mcp_spawn, target):
    current, _ = store.add("The ceramics demonstration uses porcelain.", kind="decision")
    if target == "version":
        assert store.update(current, "The ceramics demonstration uses stoneware.")
        [version] = store.history(current)
        assert version["rel"] == "version_of"
        nid = version["id"]
    elif target == "merged-with-version-link":
        nid = store.add_older_version(current, "The demonstration used porcelain tiles.", kind="decision",
                                      created_at=store.get(current)["created_at"], status="merged", rel="version_of")
    elif target in ("superseded", "merged-then-superseded"):
        outdated, _ = store.add("The ceramics demonstration used terracotta.", kind="decision")
        nid = outdated
        if target == "merged-then-superseded":
            nid, _ = store.add("The terracotta demonstration included a glazing lesson.", kind="decision")
            assert store.fold_notes(nid, outdated, "merged")
        assert store.fold_notes(outdated, current, "superseded")
        expected_links = {(outdated, "superseded_by")}
        if nid != outdated:
            expected_links.add((nid, "merged_into"))
        assert {(n["id"], n["rel"]) for n in store.history(current)} == expected_links
    elif target == "rejected":
        nid, _ = store.add("The ceramics demonstration uses earthenware.", kind="decision", review="pending")
        assert store.reject(nid)
    else:
        nid = current + 1
        assert store.get(nid) is None
    before = store.list(include_hidden=True)
    client = mcp_spawn("--db", store.db_path, "--write")

    result, error = client.call_json("memory_update", id=nid, content="The ceramics demonstration is cancelled.")
    refused = error or result.get("updated") is False
    assert (refused, store.list(include_hidden=True)) == (True, before), result


def test_merged_id_keeps_write_screening(store, exhibition):
    client, old, kept = exhibition
    forgotten = "The Marigold exhibition displays a paper sculpture."
    nid, _ = store.add(forgotten, kind="decision")
    assert store.forget(nid)
    before = store.list(include_hidden=True)
    token = "sk-" + "X1y2Z3w4" * 4
    for args, reason in (
        ({"content": "<private>sample-only</private>"}, "<private>"),
        ({"content": f"The exhibition token is {token}."}, "API key"),
        ({"content": FREE_FRIDAY, "keywords": token}, "API key"),
        ({"content": forgotten}, "forgotten"),
    ):
        result, error = client.call_json("memory_update", id=old, **args)
        assert error and result.get("refused") and reason in result["error"], result
        assert store.list(include_hidden=True) == before
    assert store.get(kept)["content"] == FREE_TUESDAY
