"""Exercise automatic recall limits with real notes and a local vector stub."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest


QUERY = "bramblewick"


@pytest.fixture
def decision_ids(provider):
    ids = set()
    for content in (
        "Paint the observatory shutters blue to match the tiles along the eastern roof.",
        "Store the folded costumes in cedar drawers underneath the rehearsal platform.",
        "Leave the market fountains running through the midsummer lantern procession.",
        "Bake honey biscuits for the puppet troupe before the Saturday matinee starts.",
        "Assign the smallest greenhouse to the school gardening club for its fern trial.",
        "Repair the stone bridge with granite salvaged from the abandoned railway wall.",
        "Move the astronomy lessons indoors whenever fog obscures the northern hill.",
        "Print the festival maps on waterproof paper for visitors arriving by canoe.",
        "Keep a copper kettle on the lighthouse stove for the overnight watch keeper.",
        "Plant silver birches around the sculpture garden to screen the loading bay.",
    ):
        note_id, created = provider._store.add(content, kind="decision", keywords=QUERY)
        assert created
        ids.add(note_id)
    return ids


@pytest.mark.parametrize("limit", [*range(11), pytest.param(None, id="default")])
@pytest.mark.parametrize("with_vectors", [False, True], ids=["lexical", "hybrid"])
def test_prefetch_honors_note_limit(provider, decision_ids, limit, with_vectors):
    if limit is not None:
        provider._config["prefetch_limit"] = limit
    if with_vectors:
        vector_search = Mock(return_value=[(note_id, 0.9) for note_id in sorted(decision_ids)])
        provider._vec = SimpleNamespace(available=lambda: True, search=vector_search, close=lambda: None)

    block = provider.prefetch(QUERY)

    expected = 4 if limit is None else limit
    lines = block.splitlines()[2:-1]
    rendered = {int(line.split()[0][1:]) for line in lines}
    assert len(lines) == len(rendered) == expected
    assert rendered <= decision_ids
    if expected == 0:
        assert block == ""
        assert provider.recall_status() is None
    else:
        assert provider.recall_status().count == expected
    if with_vectors:
        assert vector_search.call_count == int(expected > 0)


def test_prefetch_note_limit_respects_character_budget(provider, decision_ids):
    provider._config.update(prefetch_limit=10, prefetch_chars=180)

    lines = provider.prefetch(QUERY).splitlines()[2:-1]

    assert len(lines) == 2
    assert sum(len(line) + 1 for line in lines) <= 180
    assert all(len(line.split("] ", 1)[1]) == 60 for line in lines)
    assert provider.recall_status().count == 2
