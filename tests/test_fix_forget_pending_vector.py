import struct


def test_vector_batch_finishing_after_forget_cannot_store_a_deleted_notes_vector(store, store_mod):
    model = "fixture-model"
    forgotten = store.add("The sundial sits beside the yew hedge.", "decision")[0]
    kept = store.add("The garden bench has new teak slats.", "decision")[0]
    pending = store.missing_vectors(model)
    assert {note_id for note_id, _ in pending} == {forgotten, kept}

    writer = store_mod.DecisionStore(store.db_path)
    try:
        assert writer.forget(forgotten)
    finally:
        writer.close()

    embedding = struct.pack("=f", 1.0)
    assert store.put_vectors(model, [(note_id, embedding) for note_id, _ in pending]) == 1
    assert store.missing_vectors(model) == []
    assert {row[0] for row in store.conn.execute("SELECT note_id FROM vectors WHERE model=?", (model,))} == {kept}
