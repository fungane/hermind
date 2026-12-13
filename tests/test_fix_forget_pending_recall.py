import json
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("when", ["before-recall", "during-prefetch", "vector-timeout", "during-search"])
def test_active_provider_does_not_recall_a_deleted_note(provider, store_mod, monkeypatch, when):
    store = provider._store
    forgotten = "The jasmine bonsai uses a pumice tray."
    retained = "The jasmine bonsai gets afternoon shade."
    note_id = store.add(forgotten, "decision", pinned=True)[0]
    keep_id = store.add(retained, "decision", pinned=True)[0]
    hits = [(note_id, 1.0), (keep_id, 0.9)]
    monkeypatch.setattr(provider, "_vec", SimpleNamespace(available=lambda: True, index_missing=lambda *_: 0,
                                                         search=lambda *_, **__: hits, close=lambda: None))
    query = "jasmine bonsai"
    initial = provider.prefetch(query)
    assert forgotten in initial and retained in initial
    assert forgotten in provider.system_prompt_block()

    writer = store_mod.DecisionStore(store.db_path)
    deletions = []
    try:
        if when == "before-recall":
            deletions.append(writer.forget(note_id))
        else:
            def search(*args, **kwargs):
                deletions.append(writer.forget(note_id))
                return None if when == "vector-timeout" else hits

            provider._vec.search = search
        if when == "during-search":
            result = json.loads(provider.handle_tool_call("memory_search", {"query": query, "detail": "more"}))
            block = "\n".join(row["content"] for row in result["results"])
        else:
            block = provider.prefetch(query)
        assert deletions == [True]
        assert retained in block and forgotten not in block
        core = provider.system_prompt_block()
        assert retained in core and forgotten not in core
    finally:
        writer.close()
