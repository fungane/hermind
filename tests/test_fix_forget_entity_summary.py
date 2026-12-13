def test_forget_removes_only_summaries_derived_from_the_forgotten_note(store):
    from hermind.export_notes import run_export

    forgotten = "The archive cabinet contains a celadon seal."
    retained = "The archive cabinet uses brass hinges."
    source = store.add(forgotten, "decision", entities=["archive cabinet"])[0]
    kept = store.add(retained, "decision", entities=["archive cabinet"])[0]
    dependent = "A celadon seal is stored in the archive cabinet."
    independent = "Brass hinges are fitted to the archive cabinet."
    derived, other = store.replace_summaries("archive cabinet", [(dependent, [source, kept]), (independent, [kept])])
    assert derived in {row["id"] for row in store.search("celadon", kind="summary")}
    assert dependent in run_export(store)["text"]
    nested = store.replace_summaries("exhibit inventory", [("The celadon seal is in the inventory.", [derived])])[0]
    manual = store.add(f"The cabinet has a numbered label. (綜合 #{source})", "summary")[0]

    assert store.forget(source)
    assert store.get(derived) is None and store.get(nested) is None
    assert store.get(manual) is not None
    assert store.get(kept)["content"] == retained
    assert store.get(other)["content"].startswith(independent)
    assert derived not in {row["id"] for row in store.search("celadon", kind="summary")}
    output = run_export(store)["text"]
    assert independent in output
    assert dependent not in output


def test_mcp_forget_refuses_summary_cascade_outside_its_scope(store, store_mod, mcp_spawn):
    source = store.add("The archive cabinet uses brass hinges.", "decision", scope="shared")[0]
    writer = store_mod.DecisionStore(store.db_path, scope="other")
    try:
        summary = writer.replace_summaries("archive cabinet", [("The cabinet has brass hinges.", [source])])[0]
    finally:
        writer.close()

    client = mcp_spawn("--db", store.db_path, "--write", "--tools", "forget")
    result, error = client.call_json("memory_forget", id=source)
    assert error and "scope" in result["error"]
    assert store.get(source) is not None and store.get(summary) is not None
