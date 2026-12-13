"""As-of reads resolve edit history without changing stored validity fields."""

from datetime import datetime

import pytest


ORIGINAL = "The Marigold gallery uses blue display labels."
MIDDLE = ORIGINAL.replace("blue", "green")
LATEST = ORIGINAL.replace("blue", "orange")
REPLACEMENT = ORIGINAL.replace("blue", "violet")
QUERY = "Marigold gallery display labels"


def noon(day):
    return datetime.fromisoformat(f"2024-04-{day:02}T12:00:00").timestamp()


@pytest.fixture(params=["search", "rewrites", "related", "by-id"])
def texts_at(request, store):
    def read(day):
        filters = {"as_of": f"2024-04-{day:02}", "now": noon(30)}
        if request.param == "search":
            notes = store.search(QUERY, **filters)
        elif request.param == "rewrites":
            notes = store.search_multi([QUERY, "gallery label wording"], **filters)
        elif request.param == "related":
            notes = store.related("Marigold", **filters)["notes"]
        else:
            notes = store.notes_by_ids([n[0] for n in store.conn.execute("SELECT id FROM notes")], **filters)
        return [n["content"] for n in notes]
    return read


def edit_twice(store, **validity):
    nid, _ = store.add(ORIGINAL, kind="decision", created_at=noon(3), entities=["Marigold"], **validity)
    assert store.update(nid, MIDDLE, now=noon(5))
    assert store.update(nid, LATEST, now=noon(10))
    return nid


def test_explicit_window_after_two_edits(store, texts_at):
    nid = edit_twice(store, valid_from=noon(2), valid_to=noon(20))

    assert [texts_at(day) for day in (1, 2, 4, 5, 9, 10, 19, 20)] == [
        [], [ORIGINAL], [ORIGINAL], [MIDDLE], [MIDDLE], [LATEST], [LATEST], [],
    ]
    live = store.get(nid)
    assert (live["valid_from"], live["valid_to"]) == (noon(2), noon(20))
    assert all(n["valid_from"] == noon(2) for n in store.history(nid))
    assert [n["content"] for n in store.search(QUERY, now=noon(30))] == [LATEST]


def test_release_data_with_overlapping_edit_windows(store, texts_at):
    nid = edit_twice(store)
    # v1.1.1 stored the first edit's start on both the middle and latest wording.
    assert next(n for n in store.history(nid) if n["content"] == MIDDLE)["valid_from"] == noon(5)
    with store.conn:
        store.conn.execute("UPDATE notes SET valid_from=? WHERE id=?", (noon(5), nid))

    assert [texts_at(day) for day in (4, 5, 9, 10, 11)] == [
        [ORIGINAL], [MIDDLE], [MIDDLE], [LATEST], [LATEST],
    ]
    assert store.get(nid)["valid_from"] == noon(5)


def test_backdated_supersession_closes_the_edited_note(store, texts_at):
    nid = edit_twice(store, valid_from=noon(2))
    replacement, _ = store.add(REPLACEMENT, kind="decision", created_at=noon(8), entities=["Marigold"])
    assert store.fold_notes(nid, replacement, "superseded", now=noon(11))

    assert [texts_at(day) for day in (4, 7, 8, 10, 11)] == [
        [ORIGINAL], [MIDDLE], [REPLACEMENT], [REPLACEMENT], [REPLACEMENT],
    ]
    assert store.get(nid)["valid_to"] == noon(8)


def test_edit_after_expiry_preserves_the_wording_within_the_window(store, texts_at):
    edit_twice(store, valid_from=noon(2), valid_to=noon(8))

    assert [texts_at(day) for day in (2, 5, 7, 8, 10)] == [
        [ORIGINAL], [MIDDLE], [MIDDLE], [], [],
    ]


def test_historical_related_filters_versions_before_applying_limit(store):
    edit_twice(store, valid_from=noon(2))

    notes = store.related("Marigold", as_of="2024-04-04", now=noon(30), limit=1)["notes"]
    assert [n["content"] for n in notes] == [ORIGINAL]


def test_historical_tools_keep_scope_and_review_state(store, mcp_spawn):
    nid = edit_twice(store, valid_from=noon(2))
    hidden, _ = store.add("The Marigold gallery displays red labels.", kind="decision", scope="other",
                          created_at=noon(3), entities=["Marigold"])
    assert store.update(hidden, "The Marigold gallery displays amber labels.", now=noon(6))
    assert store.mark_pending(nid)
    client = mcp_spawn("--db", store.db_path)

    for day, expected in [(7, MIDDLE), (11, LATEST)]:
        filters = {"as_of": f"2024-04-{day:02}"}
        for tool, key, args in [
            ("memory_search", "results", {"query": QUERY, "detail": "more"}),
            ("memory_search", "results", {"query": QUERY, "queries": ["gallery label wording"], "detail": "more"}),
            ("memory_related", "notes", {"entity": "Marigold"}),
        ]:
            result, error = client.call_json(tool, **filters, **args)
            assert not error
            [note] = result[key]
            assert note["content"] == expected
            assert note.get("pending", False) == (day == 11)
