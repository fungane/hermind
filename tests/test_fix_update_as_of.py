"""Historical reads choose the wording in effect between two edits."""

from datetime import datetime

import pytest


ORIGINAL = "The Marigold exhibition uses blue display labels."
MIDDLE = ORIGINAL.replace("blue", "green")
LATEST = ORIGINAL.replace("blue", "orange")


def noon(day):
    return datetime.fromisoformat(day + "T12:00:00").timestamp()


@pytest.fixture
def edited_exhibition(store, mcp_spawn):
    nid, created = store.add(ORIGINAL, kind="decision", created_at=noon("2024-04-01"), entities=["Marigold"])
    assert created
    assert store.update(nid, MIDDLE, now=noon("2024-04-05"))
    assert store.update(nid, LATEST, now=noon("2024-04-10"))
    assert store.get(nid)["content"] == LATEST
    assert {(h["rel"], h["content"]) for h in store.history(nid)} == {
        ("version_of", ORIGINAL), ("version_of", MIDDLE),
    }
    return mcp_spawn("--db", store.db_path)


@pytest.mark.parametrize("reader", ["search", "search-rewrites", "related"])
@pytest.mark.parametrize("day,expected", [
    pytest.param("2024-04-03", ORIGINAL, id="before-edits"),
    pytest.param("2024-04-07", MIDDLE, id="between-edits"),
    pytest.param("2024-04-12", LATEST, id="after-edits"),
])
def test_as_of_returns_only_the_version_valid_that_day(edited_exhibition, reader, day, expected):
    if reader == "related":
        result, error = edited_exhibition.call_json("memory_related", entity="Marigold", as_of=day)
        assert not error and result["found"], result
        notes = result["notes"]
    else:
        args = {"queries": ["Marigold display labels", "exhibition label wording"]} if reader == "search-rewrites" else {}
        result, error = edited_exhibition.call_json("memory_search", query="Marigold exhibition", detail="more",
                                                   as_of=day, **args)
        assert not error, result
        notes = result["results"]
    assert [n["content"] for n in notes] == [expected]


def test_edit_before_explicit_start_preserves_the_scheduled_window(store):
    start, end = noon("2024-04-10"), noon("2024-04-20")
    nid, _ = store.add(ORIGINAL, kind="decision", created_at=noon("2024-04-01"), valid_from=start, valid_to=end)

    assert store.update(nid, MIDDLE, now=noon("2024-04-05"))

    note = store.get(nid)
    assert (note["valid_from"], note["valid_to"]) == (start, end)
    [history] = store.history(nid)
    assert history["content"] == ORIGINAL and history["valid_to"] >= history["valid_from"]
    assert not store.search("Marigold exhibition", as_of="2024-04-07")
    assert [n["content"] for n in store.search("Marigold exhibition", as_of="2024-04-12")] == [MIDDLE]


def test_edit_after_explicit_end_does_not_invert_the_live_window(store):
    start, end = noon("2024-04-01"), noon("2024-04-10")
    nid, _ = store.add(ORIGINAL, kind="decision", created_at=start, valid_to=end)

    assert store.update(nid, MIDDLE, now=noon("2024-04-15"))

    note = store.get(nid)
    assert (note["content"], note["valid_to"]) == (MIDDLE, end)
    assert (note["valid_from"] or note["created_at"]) < end
    assert not store.search("Marigold exhibition", as_of="2024-04-15")
