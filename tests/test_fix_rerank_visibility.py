"""A second connection can change candidates while memory_search waits for a rerank."""

import json
from contextlib import closing
from datetime import datetime
from types import SimpleNamespace

import pytest


QUERY = "orchard workshop"


def noon(day):
    return datetime(2024, 4, day, 12).timestamp()


@pytest.fixture
def search_with_peer(pkg, store_mod, tmp_path):
    provider = pkg.HermindProvider(config={"db_path": "$HERMES_HOME/test.db", "scope": "orchard",
                                           "consolidate_on_init": False})
    provider.initialize("test-rerank", hermes_home=str(tmp_path))
    try:
        with closing(store_mod.DecisionStore(provider._store.db_path, scope="orchard")) as peer:
            yield provider, peer
    finally:
        provider.shutdown()


def search(provider, **args):
    response = json.loads(provider.handle_tool_call("memory_search", {"query": QUERY, **args}))
    assert "error" not in response, response
    return response


def rerank_with(provider, rank):
    provider._llm = SimpleNamespace(rerank_on=True, rerank_candidates=6, rerank=rank)


@pytest.mark.parametrize("outcome", ["success", "timeout", "exception"])
@pytest.mark.parametrize("forget", [True, False], ids=["forgotten", "unchanged"])
def test_rerank_rechecks_candidates_before_limit(search_with_peer, outcome, forget):
    provider, peer = search_with_peer
    old = "The orchard workshop stores its brushes in a wicker basket."
    old_keyword = "brushkeeper"
    target, _ = peer.add(old, "decision", keywords=f"{QUERY} {old_keyword}", pinned=True)
    keep, _ = peer.add("The orchard workshop meets in the greenhouse.", "decision", scope="shared")
    reserve, _ = peer.add("The orchard workshop opens the west gate on Saturdays.", "decision")
    ranked = []
    attempts = []

    def rank(query, notes):
        ranked.extend(n["id"] for n in notes)
        attempts.append((provider._store.conn.in_transaction, peer.forget(target) if forget else None))
        if outcome == "exception":
            raise RuntimeError("synthetic rerank failure")
        return [target, reserve, keep] if outcome == "success" else None

    rerank_with(provider, rank)
    response = search(provider, detail="more", limit=2)
    assert set(ranked) == {target, keep, reserve}
    assert attempts == [(False, True if forget else None)]
    expected = [target, reserve, keep] if outcome == "success" else ranked
    assert [n["id"] for n in response["results"]] == [i for i in expected if not forget or i != target][:2]
    assert response["count"] == 2
    if forget:
        assert peer.get(target) is None
        assert old not in json.dumps(response) and old_keyword not in json.dumps(response)


@pytest.mark.parametrize("detail", ["brief", "more"])
def test_rerank_returns_current_content_and_keywords(search_with_peer, detail):
    provider, peer = search_with_peer
    target, _ = peer.add("The orchard workshop uses a wicker basket.", "decision", keywords="willowcraft")
    other, _ = peer.add("The orchard workshop meets in the greenhouse.", "decision")
    updated = "The orchard workshop uses a cedar box."
    edits = []

    def rank(query, notes):
        edits.append(peer.update(target, updated, keywords="cedarcraft"))
        return [target, other]

    rerank_with(provider, rank)
    response = search(provider, detail=detail, limit=1)
    assert edits == [True]
    [result] = response["results"]
    assert result["id"] == target
    assert "wicker basket" not in json.dumps(response) and "willowcraft" not in json.dumps(response)
    if detail == "more":
        assert result["content"] == updated and result["keywords"] == "cedarcraft"
    else:
        assert result["text"] == updated


@pytest.mark.parametrize("change", ["scope", "superseded", "as_of"])
def test_rerank_rechecks_search_visibility(search_with_peer, change):
    provider, peer = search_with_peer
    old = "The orchard workshop uses a wicker basket."
    target, _ = peer.add(old, "decision", created_at=noon(1))
    keep, _ = peer.add("The orchard workshop meets in the greenhouse.", "decision", created_at=noon(2), scope="shared")
    changes = []

    def rank(query, notes):
        if change == "scope":
            with peer.conn:
                result = peer.conn.execute("UPDATE notes SET scope='annex' WHERE id=?", (target,)).rowcount == 1
        elif change == "superseded":
            result = peer.fold_notes(target, keep, "superseded")
        else:
            result = peer.update(target, "The orchard workshop uses a cedar box.", now=noon(3))
        changes.append(result)
        return [target, keep]

    rerank_with(provider, rank)
    # After an edit, wording valid on this day moves from the live ID to a new history ID.
    filters = {"as_of": "2024-04-02"} if change == "as_of" else {}
    response = search(provider, detail="more", **filters)
    assert changes == [True]
    assert [n["id"] for n in response["results"]] == [keep]
    assert old not in json.dumps(response)


@pytest.mark.parametrize("filters", [{"include_history": True}, {"as_of": "2024-04-02"}])
def test_rerank_keeps_eligible_history(search_with_peer, filters):
    provider, peer = search_with_peer
    original = "The orchard workshop uses a wicker basket."
    target, _ = peer.add(original, "decision", created_at=noon(1))
    keep, _ = peer.add("The orchard workshop meets in the greenhouse.", "decision", created_at=noon(2), scope="shared")
    assert peer.update(target, "The orchard workshop uses a cedar box.", now=noon(3))
    [version] = peer.history(target)
    history_id = version["id"]
    peer.add("The orchard workshop holds a separate class in the annex.", "decision", created_at=noon(1), scope="annex")
    ranked = []

    def rank(query, notes):
        ranked.extend(n["id"] for n in notes)
        return [history_id, keep]

    rerank_with(provider, rank)
    response = search(provider, detail="more", limit=2, **filters)
    expected = {history_id, keep, target} if filters.get("include_history") else {history_id, keep}
    assert set(ranked) == expected
    assert [n["id"] for n in response["results"]] == [history_id, keep]
    assert response["results"][0]["content"] == original
    assert response["results"][0]["status"] == "superseded"
