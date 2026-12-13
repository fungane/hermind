import pytest


def test_review_restore_cannot_lift_an_explicit_forget_tombstone(store, store_mod):
    text = "The gallery labels use lavender card stock."
    reviewed = store.add(text, "decision", scope="gallery", review="pending")[0]
    independent = store.add(text, "decision", scope="printroom")[0]
    assert reviewed != independent and store.reject(reviewed)
    assert store.forget(independent)
    assert store.get(independent) is None and store.is_forgotten(text)

    assert store.restore_rejected(reviewed)
    assert store.get(reviewed)["review"] == "pending"
    assert store.is_forgotten(text)
    with pytest.raises(store_mod.RefusedWrite, match="forgotten"):
        store.add(text, "decision", scope="workshop")


def test_review_restore_lifts_a_soft_only_tombstone(store):
    text = "The display labels use speckled card stock."
    reviewed = store.add(text, "decision", review="pending")[0]
    assert store.reject(reviewed) and store.is_forgotten(text)
    assert store.restore_rejected(reviewed)
    assert not store.is_forgotten(text)
    assert store.add(text, "decision", scope="workshop")[1]
