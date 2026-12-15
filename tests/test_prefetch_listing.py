"""The automatic listing is what the provider returned, not all search hits."""
import json
import re

import pytest

from tests.test_audit_limit import QUERY, decision_ids  # noqa: F401


def recall(p, limit, budget):
    p._config.update(prefetch_limit=limit, prefetch_chars=budget)
    block = p.prefetch(QUERY)
    ids = [int(i) for i in re.findall(r"^#(\d+)", block, re.M)]
    assert len(ids) == (2 if budget == 180 else limit)
    assert p.recall_status().count == len(ids)
    assert sum(len(line) + 1 for line in block.splitlines()[2:-1]) <= budget
    return ids


def event(p, source="auto"):
    return tuple(p._store.conn.execute(
        "SELECT id, n_results FROM usage_log WHERE kind='search' AND source=? ORDER BY id DESC LIMIT 1",
        (source,)).fetchone())


def attribution(p, nid, action):
    args = {"id": nid}
    if action == "feedback":
        args["helpful"] = True
    p.handle_tool_call("memory_" + action, args)
    row = p._store.conn.execute("SELECT note_id,search_id FROM usage_log WHERE kind=? ORDER BY id DESC LIMIT 1",
                                (action,)).fetchone()
    assert row[0] == nid
    return row[1]


@pytest.mark.parametrize("limit", [4, 10])
@pytest.mark.parametrize("budget", [180, 1200])
def test_listing_matches_text(provider, decision_ids, limit, budget):
    ids = recall(provider, limit, budget)
    eid, count = event(provider)
    db = provider._store.conn
    assert set(ids) <= decision_ids
    assert dict(db.execute("SELECT id,shown_count FROM notes")) == {i: int(i in ids) for i in decision_ids}
    logged = [tuple(r) for r in db.execute(
        "SELECT note_id,rank FROM recall_shown WHERE event_id=? ORDER BY rank", (eid,))]
    assert (logged, count) == ([(i, j) for j, i in enumerate(ids)], len(ids))


@pytest.mark.parametrize("action", ["get", "feedback"])
@pytest.mark.parametrize("earlier", [False, True])
def test_cut_note_keeps_only_real_attribution(provider, decision_ids, action, earlier):
    expected = None
    if earlier:
        assert set(recall(provider, 10, 1200)) == decision_ids
        expected = event(provider)[0]
    shown = recall(provider, 10, 180)
    newest = event(provider)[0]
    assert newest != expected
    assert attribution(provider, shown[0], action) == newest
    cut = max(decision_ids - set(shown))
    assert attribution(provider, cut, action) == expected


def test_empty_search_still_logged(provider):
    assert not provider.prefetch(QUERY)
    eid, count = event(provider)
    assert count == 0 and provider.recall_status() is None
    assert not list(provider._store.conn.execute("SELECT 1 FROM recall_shown WHERE event_id=?", (eid,)))


@pytest.mark.parametrize("with_notes", [False, True])
def test_prefetch_logs_listing_under_provider_lock(provider, monkeypatch, request, with_notes):
    if with_notes:
        request.getfixturevalue("decision_ids")
    observed = []
    log_listing = provider._log_listing

    def record_lock(kind, ids, **kwargs):
        observed.append((bool(ids), provider._lock._is_owned()))
        return log_listing(kind, ids, **kwargs)

    monkeypatch.setattr(provider, "_log_listing", record_lock)
    assert bool(provider.prefetch(QUERY)) is with_notes
    assert observed == [(with_notes, True)]


@pytest.mark.parametrize("action", ["get", "feedback"])
def test_session_and_tool(provider, decision_ids, action):
    nid = recall(provider, 4, 180)[0]
    original = event(provider)[0]
    provider.on_session_switch("20261019_120000_abcd")
    assert attribution(provider, nid, action) is None
    result = json.loads(provider.handle_tool_call("memory_search", {"query": QUERY, "limit": 10}))
    assert nid in [n["id"] for n in result["results"]]
    tool = event(provider, "tool")[0]
    assert tool != original and attribution(provider, nid, action) == tool
    provider.on_session_switch("20261018_120000_abcd")
    assert attribution(provider, nid, action) == original
