import pytest


@pytest.mark.parametrize("forget_source", [False, True], ids=["source-present", "source-forgotten"])
def test_summary_write_respects_source_lifetime(store, store_mod, forget_source):
    entity = "archive cabinet"
    forgotten = store.add("The archive cabinet contains a celadon seal.", "decision", entities=[entity])[0]
    retained = store.add("The archive cabinet uses brass hinges.", "decision", entities=[entity])[0]
    source_ids = [row["id"] for row in store.entity_notes(entity)]
    assert set(source_ids) == {forgotten, retained}

    previous = store.replace_summaries(entity, [("The cabinet has brass hinges.", [retained])])[0]
    items = [("A celadon seal is stored in the archive cabinet.", source_ids)]
    if forget_source:
        writer = store_mod.DecisionStore(store.db_path)
        try:
            assert writer.forget(forgotten)
        finally:
            writer.close()
        with pytest.raises(store_mod.RefusedWrite, match="source"):
            store.replace_summaries(entity, items)
        assert [row["id"] for row in store.list(kind="summary")] == [previous]
    else:
        replacement = store.replace_summaries(entity, items)[0]
        assert [row["id"] for row in store.list(kind="summary")] == [replacement]
        assert items[0][0] in store.get(replacement)["content"]
    assert store.get(retained) is not None


def test_summary_replace_rolls_back_if_a_later_write_fails(store, store_mod, monkeypatch):
    entity = "archive cabinet"
    source = store.add("The archive cabinet uses brass hinges.", "decision", entities=[entity])[0]
    original = store.replace_summaries(entity, [("The cabinet has brass hinges.", [source])])[0]
    add = store.add

    def fail_second(text, *args, **kwargs):
        if text.startswith("Second"):
            raise store_mod.RefusedWrite("injected write failure")
        return add(text, *args, **kwargs)

    monkeypatch.setattr(store, "add", fail_second)
    with pytest.raises(store_mod.RefusedWrite, match="injected write failure"):
        store.replace_summaries(entity, [("First summary.", [source]), ("Second summary.", [source])])
    assert [row["id"] for row in store.list(kind="summary")] == [original]
