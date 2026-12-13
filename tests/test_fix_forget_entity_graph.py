def test_related_removes_only_co_mentions_from_the_forgotten_note(store):
    target = "print studio"
    shared = "paper supplier"
    obsolete = "mauve finch"
    store.add("The studio orders paper weekly.", "decision", entities=[target, shared])
    forgotten = store.add("The studio bought backing boards for the exhibit.", "decision",
                          entities=[target, shared, obsolete])[0]
    merged = store.add("The studio ordered backing boards for the exhibit.", "decision",
                       entities=[target, shared, obsolete])[0]
    assert store.fold_notes(merged, forgotten, "merged")

    def neighbours():
        return {row["name"]: row["weight"] for row in store.related(target)["related_entities"]}

    assert neighbours() == {shared: 3, obsolete: 2}
    assert store.forget(forgotten)
    assert store.related(target)["mentions"] == 1
    assert neighbours() == {shared: 1}
