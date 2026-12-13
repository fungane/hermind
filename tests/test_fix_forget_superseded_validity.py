from datetime import datetime

import pytest


@pytest.mark.parametrize("valid_to", [None, "2022-02-15", "2022-02-01"],
                         ids=["generated-end", "explicit-end", "explicit-end-matches-superseder"])
def test_forget_superseder_preserves_the_previous_states_own_validity(store, valid_to):
    previous = store.add("The greenhouse thermostat is set to 18 degrees.", "state",
                         created_at=datetime(2022, 1, 1).timestamp(), valid_to=valid_to, never_expires=True)[0]
    newer = store.add("The greenhouse thermostat is set to 22 degrees.", "state",
                      created_at=datetime(2022, 2, 1).timestamp(), never_expires=True)[0]
    assert store.fold_notes(previous, newer, "superseded")
    assert [row["id"] for row in store.search("greenhouse thermostat", as_of="2022-01-15")] == [previous]
    assert store.forget(newer)
    assert store.get(previous)["status"] == "active"
    for day in ("2022-02-10", "2022-03-01"):
        expected = [] if valid_to and day >= valid_to else [previous]
        assert [row["id"] for row in store.search("greenhouse thermostat", as_of=day)] == expected


@pytest.mark.parametrize("set_after_fold", [False, True])
def test_restore_preserves_explicit_validity_matching_supersession(store, set_after_fold):
    cutoff = "2022-02-01"
    previous = store.add("The greenhouse thermostat is set to 18 degrees.", "state",
                         created_at=datetime(2022, 1, 1).timestamp(),
                         valid_to=None if set_after_fold else cutoff, never_expires=True)[0]
    newer = store.add("The greenhouse thermostat is set to 22 degrees.", "state",
                      created_at=datetime(2022, 2, 1).timestamp(), never_expires=True)[0]
    assert store.fold_notes(previous, newer, "superseded")
    end = store.get(previous)["valid_to"]
    if set_after_fold:
        assert store.set_fields(previous, valid_to=cutoff)
    assert store.restore(previous)
    assert store.get(previous)["valid_to"] == end
