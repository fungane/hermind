def test_forget_superseder_keeps_a_separate_notes_edit_history_hidden(store):
    old = "The orchid display uses a felt backing."
    corrected = "The orchid display uses a linen backing."
    previous = store.add(old, "state")[0]
    assert store.update(previous, corrected)
    version = store.history(previous)[0]["id"]
    newer = store.add("The orchid display uses a plywood backing.", "state")[0]
    assert store.fold_notes(previous, newer, "superseded")
    assert {row["id"] for row in store.history(newer)} == {previous, version}

    assert store.forget(newer)
    assert store.get(previous)["status"] == "active"
    assert store.get(previous)["content"] == corrected
    assert not store.is_forgotten(old)
    assert [row["id"] for row in store.search("felt backing")] == [previous]
    assert [(r["status"], r["canonical_id"], r["rel"]) for r in store.history(previous)] == [
        ("superseded", previous, "version_of")
    ]


def test_forget_hidden_superseder_detaches_its_predecessor_family(store):
    oldest = store.add("The orchid display had a felt backing.", "state")[0]
    previous = store.add("The orchid display has a linen backing.", "state")[0]
    target = store.add("The orchid display has a plywood backing.", "state")[0]
    newest = store.add("The orchid display has a birch backing.", "state")[0]
    assert store.fold_notes(oldest, previous, "superseded")
    assert store.fold_notes(previous, target, "superseded")
    assert store.fold_notes(target, newest, "superseded")
    assert store.get(oldest)["canonical_id"] == newest

    assert store.forget(target)
    assert store.get(previous)["status"] == "active"
    assert store.get(previous)["canonical_id"] is None
    assert store.get(oldest)["status"] == "superseded"
    assert store.get(oldest)["canonical_id"] == previous
    assert store.get(newest)["status"] == "active"


def test_forget_after_restore_keeps_the_restored_notes_history_hidden(store):
    restored = store.add("The exhibit originally opened in the morning.", "decision")[0]
    assert store.update(restored, "The exhibit now opens after lunch.")
    version = store.history(restored)[0]["id"]
    target = store.add("The exhibit opens after lunch on Tuesdays.", "decision")[0]
    assert store.fold_notes(restored, target, "merged")
    assert store.restore(restored)

    assert store.forget(target)
    assert store.get(restored)["status"] == "active"
    assert store.get(version)["status"] == "superseded"
    assert store.get(version)["canonical_id"] == restored
