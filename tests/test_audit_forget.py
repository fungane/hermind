import json

import pytest


@pytest.mark.parametrize("legacy", [False, True], ids=["tracked", "format-six-citations"])
def test_forget_source_removes_edited_summary_and_its_history(store, legacy):
    from hermind.export_notes import run_export

    source = store.add("The cabinet contains a moonstone seal.", "decision")[0]
    other = store.add("The cabinet has cedar hinges.", "decision")[0]
    summary, independent = store.replace_summaries("cabinet", [
        ("A moonstone seal is in the display cabinet.", [source, other]),
        ("Cedar hinges support the cabinet door.", [other]),
    ])
    original = store.get(summary)["content"]
    revised = "The moonstone seal rests behind a frosted panel."
    assert store.update(summary, revised)
    [version] = store.history(summary)
    if legacy:
        with store.conn:
            store.conn.execute("DELETE FROM note_links WHERE rel='summary_source'")
    assert summary in {row["id"] for row in store.search("moonstone", kind="summary")}
    assert revised in run_export(store)["text"]

    assert store.forget(source)

    assert {row["id"] for row in json.loads(run_export(store)["text"])} == {other, independent}
    assert store.search("moonstone", include_history=True) == []
    assert store.get(version["id"]) is None
    assert store.is_forgotten(original) and store.is_forgotten(revised)


def test_forget_walks_nested_pending_summaries_and_merged_sources(store):
    source = store.add("The cabinet contains a carnelian seal.", "decision")[0]
    kept = store.add("The display cabinet is inventoried on Fridays.", "decision")[0]
    summary = store.replace_summaries("cabinet", [("Carnelian seal on display.", [source])])[0]
    nested = store.replace_summaries("inventory", [("The collection includes a red seal.", [summary])])[0]
    assert store.update(summary, "The carnelian seal sits on a velvet mount.")
    assert store.update(nested, "The carnelian collection entry is under glass.")
    assert store.mark_pending(nested)
    assert store.fold_notes(source, kept, "merged")

    independent = store.add("An empty cabinet is available for the traveling exhibit.", "decision")[0]
    # A format-six database can contain a merged summary, for example after a summary was unlocked.
    with store.conn:
        store.conn.execute("UPDATE notes SET locked=0 WHERE id=?", (summary,))
    assert store.fold_notes(summary, independent, "merged")
    versions = {row["id"] for row in store.history(independent) + store.history(nested)}

    assert store.forget(kept)

    assert all(store.get(i) is None for i in {source, kept, summary, nested} | versions)
    assert store.get(independent)["status"] == "active"
    assert not store.history(independent)
    assert store.search("carnelian", include_history=True) == []


def test_forget_refuses_edited_summary_cascade_across_scopes(store, store_mod):
    from hermind.export_notes import run_export

    source = store.add("A garnet seal is on loan.", "decision", scope="shared")[0]
    writer = store_mod.DecisionStore(store.db_path, scope="annex")
    try:
        summary = writer.replace_summaries("cabinet", [("The annex displays a garnet seal.", [source])])[0]
        assert writer.update(summary, "The garnet seal is in a glass case.")
        assert writer.mark_pending(summary)
    finally:
        writer.close()
    before = run_export(store)["text"]
    with pytest.raises(store_mod.RefusedWrite, match="scope"):
        store._forget_scoped(source, scopes=store._scopes(None))
    assert run_export(store)["text"] == before
    assert not store.is_forgotten("A garnet seal is on loan.")
    assert store.forget(source)
    assert store.get(summary) is None


def test_forgetting_legacy_snapshot_keeps_provenance_of_current_summary(store):
    source = store.add("A violet enamel clasp is on display.", "decision")[0]
    summary = store.replace_summaries("cabinet", [("The cabinet displays an enamel clasp.", [source])])[0]
    assert store.update(summary, "The enamel clasp is displayed on a linen mount.")
    [version] = store.history(summary)
    with store.conn:
        store.conn.execute("DELETE FROM note_links WHERE rel='summary_source'")

    assert store.forget(version["id"])
    assert store.get(summary) is not None
    assert store.forget(source)
    assert store.get(summary) is None


def test_typed_citations_do_not_add_provenance(store):
    source = store.add("The catalog lists a rosewood stand.", "decision")[0]
    other = store.add("The catalog lists a birch chest.", "decision")[0]
    summary = store.replace_summaries("cabinet", [("A birch chest is in the catalog.", [other])])[0]
    typed = f"A typed citation in the curatorial notes. (綜合 #{source})"
    manual = store.add(typed, "summary", source_session="summary:cabinet", tags="summary")[0]
    assert store.restore(manual)
    assert store.update(summary, f"The birch chest has a curved lid. (綜合 #{source})")
    assert store.update(manual, "The curatorial notes use a handwritten heading.")
    [manual_version] = store.history(manual)

    assert store.forget(source)
    assert store.get(manual_version["id"])["content"] == typed
    assert store.get(manual) is not None and store.get(summary) is not None
    assert store.forget(other)
    assert store.get(summary) is None and store.get(manual) is not None


@pytest.mark.parametrize("legacy", [False, True], ids=["tracked", "format-six-citations"])
def test_forget_reaches_nested_summary_after_intermediate_summary_is_replaced(store, legacy):
    source = store.add("The exhibit includes an alabaster hinge.", "decision")[0]
    other = store.add("The exhibit also includes a painted frame.", "decision")[0]
    middle = store.replace_summaries("cabinet", [("The alabaster hinge is on display.", [source])])[0]
    nested = store.replace_summaries("inventory", [("The hinge is part of the alabaster collection.", [middle])])[0]
    if legacy:
        with store.conn:
            store.conn.execute("DELETE FROM note_links WHERE rel='summary_source'")
    replacement = store.replace_summaries("cabinet", [("The painted frame is on display.", [other])])[0]
    assert store.get(middle) is None and store.get(nested) is not None

    assert store.forget(source)
    assert store.get(nested) is None
    assert store.get(replacement) is not None and store.get(other) is not None
