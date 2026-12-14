import json

import pytest


def test_restore_middle_of_merge_chain_moves_its_branch_and_proofs(store):
    from hermind.export_notes import run_export

    first = store.add("An alexandrite bead was photographed.", "decision", proof_count=2)[0]
    middle = store.add("A celestite carving was cataloged.", "decision", proof_count=3)[0]
    top = store.add("A basalt relief was weighed.", "decision", proof_count=5)[0]
    root = store.add("A terracotta mask was inspected.", "decision", proof_count=7)[0]
    sibling = store.add("A jasper buckle was measured.", "decision", proof_count=11)[0]
    assert store.update(first, "The bead is stored with a cotton sleeve.")
    [version] = store.history(first)
    for drop, keep in ((first, middle), (middle, top), (top, root), (sibling, root)):
        assert store.fold_notes(drop, keep, "merged")
    assert [row["id"] for row in store.search("alexandrite")] == [root]

    assert store.restore(middle)

    assert store.get(first)["canonical_id"] == middle
    assert store.get(version["id"])["canonical_id"] == middle
    assert store.get(top)["canonical_id"] == root
    assert [store.get(i)["proof_count"] for i in (middle, top, root)] == [5, 5, 23]
    assert [row["id"] for row in store.search("alexandrite")] == [middle]
    assert {row["id"]: row["rel"] for row in store.history(middle)} == {
        first: "merged_into", version["id"]: "version_of"
    }
    assert {row["id"] for row in store.history(root)} == {top, sibling}
    exported = {row["id"]: row for row in json.loads(run_export(store)["text"])}
    assert exported[first]["canonical_id"] == exported[version["id"]]["canonical_id"] == middle
    assert store.update(first, "The carving is now boxed for travel.")
    assert store.get(middle)["content"] == "The carving is now boxed for travel."
    assert store.get(root)["content"] == "A terracotta mask was inspected."

    assert store.forget(root)
    assert all(store.get(i) is None for i in (root, top, sibling))
    assert [row["id"] for row in store.search("alexandrite")] == [middle]
    assert store.forget(middle)
    assert store.count() == 0


def test_existing_stale_pointer_uses_actual_edges_without_another_restore(store):
    first = store.add("The prop cabinet contains an astrolabe.", "decision")[0]
    middle = store.add("A glass globe is on the prop shelf.", "decision")[0]
    root = store.add("A cane chair is in the prop room.", "decision")[0]
    assert store.fold_notes(first, middle, "merged")
    assert store.fold_notes(middle, root, "merged")
    # Simulate a restore made by the earlier writer. The descendant's flattened pointer is stale.
    with store.conn:
        store.conn.execute("UPDATE notes SET status='active', canonical_id=NULL, locked=1 WHERE id=?", (middle,))
        store.conn.execute("DELETE FROM note_links WHERE src=? AND dst=? AND rel='merged_into'", (middle, root))
        store.conn.execute("UPDATE notes SET proof_count=1 WHERE id=?", (root,))

    assert store.get(first)["canonical_id"] == middle
    assert {row["id"]: row["canonical_id"] for row in store.list(include_hidden=True)}[first] == middle
    assert store.history(middle)[0]["canonical_id"] == middle
    assert [row["id"] for row in store.search("astrolabe")] == [middle]
    assert store.update(first, "The globe was moved for the rehearsal.")
    assert store.forget(root)
    assert store.get(middle)["content"] == "The globe was moved for the rehearsal."
    assert store.get(first)["status"] == "merged"
    assert store.conn.execute("SELECT canonical_id FROM notes WHERE id=?", (first,)).fetchone()[0] == middle
    assert store.forget(first)
    assert store.get(middle) is not None


@pytest.mark.parametrize("corruption", ["missing", "competing", "cycle"])
def test_ambiguous_history_refuses_wrong_target_operations(store, store_mod, corruption):
    from hermind.export_notes import run_export

    first = store.add("An orrery stands in the rehearsal room.", "decision")[0]
    middle = store.add("The wardrobe has a brass latch.", "decision")[0]
    root = store.add("The stage door has a painted handle.", "decision")[0]
    assert store.fold_notes(first, middle, "merged")
    assert store.fold_notes(middle, root, "merged")
    with store.conn:
        if corruption == "missing":
            store.conn.execute("DELETE FROM note_links WHERE src=?", (first,))
        elif corruption == "competing":
            store.conn.execute("INSERT INTO note_links VALUES (?,?,'merged_into',1)", (first, root))
        else:
            store.conn.execute("UPDATE note_links SET dst=? WHERE src=?", (first, middle))
    before = run_export(store)["text"]

    assert store.get(first)["canonical_id"] is None
    assert store.search("orrery") == []
    assert not store.update(first, "The stage will use a curtained doorway.")
    assert not store.restore(first)
    with pytest.raises(store_mod.RefusedWrite, match="history"):
        store.forget(root)
    assert run_export(store)["text"] == before


def test_scoped_routes_check_the_intermediate_and_restored_branch(store, store_mod):
    first = store.add("A malachite pendant is in the test collection.", "decision")[0]
    middle = store.add("A fabric banner is in the annex.", "decision", scope="annex")[0]
    root = store.add("A model ship is in the lobby.", "decision", scope="shared")[0]
    assert store.fold_notes(first, middle, "merged")
    assert store.fold_notes(middle, root, "merged")
    scopes = store._scopes(None)

    assert store.get(first)["canonical_id"] is None
    assert store.search("malachite") == []
    assert [row["id"] for row in store.search("malachite", scope="*")] == [root]
    with pytest.raises(ValueError, match="no note"):
        store._update_note(first, "A placard lists the display hours.", None, scopes=scopes)
    assert not store.restore(root, scopes=scopes)
    with pytest.raises(store_mod.RefusedWrite, match="scope"):
        store._forget_scoped(root, scopes=scopes)
    assert store.get(root)["locked"] == 0
    assert store.restore(middle)
    assert [row["id"] for row in store.search("malachite", scope="*")] == [middle]
    assert store.search("malachite") == []
    assert store._forget_scoped(root, scopes=scopes)
    assert store.get(first) is not None and store.get(middle) is not None


def test_restore_uses_direct_superseder_for_legacy_validity(store):
    old = store.add("The diorama uses a pewter backing.", "decision", created_at=10)[0]
    middle = store.add("The diorama uses a linen backing.", "decision", created_at=20)[0]
    root = store.add("The diorama uses a plywood backing.", "decision", created_at=30)[0]
    assert store.fold_notes(old, middle, "superseded")
    assert store.fold_notes(middle, root, "merged")
    assert store.get(old)["valid_to"] == 20
    with store.conn:
        store.conn.execute("DELETE FROM meta WHERE key=?", (f"supersession_end:{old}",))

    assert store.restore(old)
    assert store.get(old)["valid_to"] is None
    assert store.get(root)["proof_count"] == 2
    assert [row["id"] for row in store.search("pewter")] == [old]
