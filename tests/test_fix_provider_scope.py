"""Note-ID tools honor the provider's configured scope and shared visibility."""

import json

import pytest


EDIT = "The sculpture gallery now opens at noon."


@pytest.fixture
def gallery(pkg, tmp_path, request):
    provider = pkg.HermindProvider(config={"scope": "gallery", "db_path": str(tmp_path / "scope.db"),
                                           "consolidate_on_init": False})
    provider.initialize("gallery-test", hermes_home=str(tmp_path),
                        agent_context=getattr(request, "param", "primary"))
    yield provider
    provider.shutdown()


def call(provider, tool, **args):
    return json.loads(provider.handle_tool_call(f"memory_{tool}", args))


def note(store, scope, content):
    nid, created = store.add(content, "decision", scope=scope)
    assert created
    return nid


@pytest.mark.parametrize("tool,args", [("update", {"content": EDIT}), ("forget", {})])
def test_provider_refuses_direct_writes_to_hidden_scope(gallery, tool, args):
    store = gallery._store
    text = "The annex uses a separate opening schedule."
    hidden = note(store, "hidden", text)
    before = store.get(hidden)

    result = call(gallery, tool, id=hidden, **args)

    assert "error" in result, result
    assert store.get(hidden) == before and store.count() == 1
    assert not store.is_forgotten(text)


def test_provider_refuses_update_through_visible_id_into_hidden_scope(gallery):
    store = gallery._store
    old = note(store, "gallery", "The exhibit opens on Tuesday.")
    kept = note(store, "hidden", "The exhibit opens on Friday.")
    assert store.fold_notes(old, kept, "merged")
    before = store.list(include_hidden=True, scope="*")

    result = call(gallery, "update", id=old, content=EDIT)

    assert "error" in result, (result, store.get(old)["content"], store.get(kept)["content"])
    assert store.list(include_hidden=True, scope="*") == before


@pytest.mark.parametrize("relation", ["merged", "superseded"])
def test_provider_refuses_mixed_scope_forget_cascade(gallery, relation):
    store = gallery._store
    hidden = note(store, "hidden", "The annex exhibit uses cedar plinths.")
    shared = note(store, "shared", "The main exhibit uses marble plinths.")
    kept = note(store, "gallery", "The sculpture hall uses oak plinths.")
    assert store.fold_notes(hidden, shared, relation)
    assert store.fold_notes(shared, kept, "merged")
    before = store.list(include_hidden=True, scope="*")

    result = call(gallery, "forget", id=kept)

    assert result.get("refused") and "scope" in result["error"], result
    assert store.list(include_hidden=True, scope="*") == before
    assert all(not store.is_forgotten(row["content"]) for row in before)


def test_provider_can_update_and_forget_visible_family(gallery):
    store = gallery._store
    old = note(store, "gallery", "Tickets are sold at the gallery desk.")
    kept = note(store, "shared", "Tickets are sold at the museum desk.")
    assert store.fold_notes(old, kept, "merged")

    assert call(gallery, "update", id=old, content=EDIT) == {"id": kept, "updated": True}
    assert store.get(kept)["content"] == EDIT
    assert call(gallery, "forget", id=kept) == {"id": kept, "deleted": True}
    assert store.get(old) is None and store.get(kept) is None


@pytest.mark.parametrize("gallery", ["subagent"], indirect=True)
def test_non_primary_provider_cannot_mutate_visible_notes(gallery):
    store = gallery._store
    shared = note(store, "shared", "The ramp entrance is on the west side.")
    before = store.get(shared)

    for tool, args in (("update", {"content": EDIT}), ("forget", {}), ("feedback", {"helpful": False})):
        assert "read-only" in call(gallery, tool, id=shared, **args)["error"]
    assert call(gallery, "get", id=shared)["content"] == before["content"]
    assert store.get(shared) == before


def test_mcp_star_can_update_and_forget_across_scopes(gallery, mcp_spawn):
    store = gallery._store
    old = note(store, "gallery", "The first tour starts at eleven.")
    kept = note(store, "hidden", "The first tour starts at twelve.")
    assert store.fold_notes(old, kept, "merged")
    admin = mcp_spawn("--db", store.db_path, "--scope", "*", "--write", "--trust-writes",
                      "--tools", "update,forget")

    assert admin.call_json("memory_update", id=old, content=EDIT) == ({"id": kept, "updated": True}, False)
    assert store.get(kept)["content"] == EDIT
    assert admin.call_json("memory_forget", id=kept) == ({"id": kept, "deleted": True}, False)
    assert store.get(old) is None and store.get(kept) is None


@pytest.mark.parametrize("tool,args", [("get", {}), ("feedback", {"helpful": False})])
def test_provider_treats_direct_hidden_ids_as_missing(gallery, tool, args):
    store = gallery._store
    hidden = note(store, "hidden", "The annex lights use a manual timer.")
    before = store.get(hidden)
    missing = call(gallery, tool, id=hidden + 1, **args)

    result = call(gallery, tool, id=hidden, **args)

    assert result == {"error": missing["error"].replace(f"#{hidden + 1}", f"#{hidden}")}
    assert store.get(hidden) == before
    usage = store.usage_report(1)
    assert usage["gets"] == 0 and usage["feedback"] == {}


def test_provider_can_read_and_rate_visible_alias_without_exposing_hidden_canonical(gallery):
    store = gallery._store
    old = note(store, "gallery", "The maple frame is reserved for prints.")
    kept = note(store, "hidden", "The walnut frame is reserved for drawings.")
    assert store.fold_notes(old, kept, "merged")
    before = store.get(kept)

    result = call(gallery, "get", id=old)
    assert result["content"] == store.get(old)["content"]
    assert result.get("canonical_id") is None, result
    assert call(gallery, "feedback", id=old, helpful=False) == {"id": old, "trust": 0.3, "hidden": False}
    assert store.get(kept) == before


@pytest.mark.parametrize("client", ["provider", "mcp", "admin"])
def test_get_filters_history_by_each_entry_scope(gallery, mcp_spawn, client):
    store = gallery._store
    hidden = note(store, "hidden", "The annex exhibit was lit with red bulbs.")
    shared = note(store, "shared", "The traveling exhibit was lit with blue bulbs.")
    kept = note(store, "gallery", "The current exhibit uses white bulbs.")
    assert store.fold_notes(hidden, kept, "merged")
    assert store.fold_notes(shared, kept, "superseded")

    if client == "provider":
        result = call(gallery, "get", id=kept)
    else:
        mcp = mcp_spawn("--db", store.db_path, "--scope", "*" if client == "admin" else "gallery")
        result, error = mcp.call_json("memory_get", id=kept)
        assert not error, result

    assert result["id"] == kept
    expected = [row for row in store.history(kept) if row["id"] == shared or client == "admin"]
    assert [(row["id"], row["content"]) for row in result["history"]] == [
        (row["id"], row["content"]) for row in expected
    ]
