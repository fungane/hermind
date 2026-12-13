"""Automatic extraction refreshes only the still-eligible row selected as a twin."""

import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest


FACT = "The greenhouse workshop meets on Wednesday beside the propagation tables."
DETAIL = " Bring gloves."
LONGER = " The propagation tables are beside the greenhouse doors."
ALIASES = "greenhouse gloves"


def _extract(provider, text):
    provider._llm = SimpleNamespace(extract_facts=lambda *_: [
        {"text": text, "aliases": ALIASES.split(), "kind": "decision"},
    ])
    provider._extract_and_store("question", "reply", "turn", "session")


def _note(db, nid):
    row = db.execute("SELECT * FROM notes WHERE id=?", (nid,)).fetchone()
    return dict(row) if row is not None else None


def _before_write(store, monkeypatch, selected_id, write):
    """Run the second writer before SQLite starts the refresh's write transaction."""
    write_check = store.write_check
    selected = []
    changes = []

    def check(*args, **kwargs):
        result = write_check(*args, **kwargs)
        selected.extend(note["id"] for note in result["similar"])
        return result

    def trace(sql):
        # The release used SQLite's implicit BEGIN, and later edits reserve the write explicitly.
        if selected and not changes and sql.startswith("BEGIN"):
            try:
                changes.append(write())
            except Exception as exc:  # SQLite otherwise drops exceptions from trace callbacks.
                changes.append(exc)

    monkeypatch.setattr(store, "write_check", check)
    store.conn.set_trace_callback(trace)

    def verify():
        store.conn.set_trace_callback(None)
        assert selected == [selected_id]
        assert len(changes) == 1
        if isinstance(changes[0], Exception):
            raise changes[0]
        return changes[0]

    return verify


@pytest.fixture
def capture(pkg, tmp_path):
    provider = pkg.HermindProvider(config={
        "db_path": str(tmp_path / "capture.db"), "scope": "workshop", "consolidate_on_init": False,
    })
    provider.initialize("session", hermes_home=str(tmp_path))
    try:
        yield provider
    finally:
        provider.shutdown()


@pytest.mark.parametrize("shorter", [False, True], ids=["content", "keywords"])
def test_consolidation_after_selection_leaves_both_twins_untouched(capture, store_mod, monkeypatch, shorter):
    store = capture._store
    old = FACT + LONGER if shorter else FACT
    new = FACT if shorter else FACT + DETAIL
    picked, _ = store.add(old, kind="decision", keywords="greenhouse", proof_count=2)
    with closing(store_mod.DecisionStore(store.db_path, scope="office")) as other:
        kept, _ = other.add(old + " Seed trays are provided.", kind="decision", pinned=True, proof_count=3)

        def consolidate():
            assert other.consolidate()["merged"] == 1
            folded, canonical = (_note(other.conn, nid) for nid in (picked, kept))
            assert (folded["status"], folded["canonical_id"], folded["proof_count"]) == ("merged", kept, 2)
            assert (canonical["scope"], canonical["pinned"], canonical["proof_count"]) == ("office", 1, 5)
            return {"folded": folded, "canonical": canonical}

        verify = _before_write(store, monkeypatch, picked, consolidate)
        _extract(capture, new)
        expected = verify()
        actual = {"folded": _note(other.conn, picked), "canonical": _note(other.conn, kept)}
        fields = ("content", "keywords", "proof_count")
        assert {role: tuple(note[f] for f in fields) for role, note in actual.items()} == {
            role: tuple(note[f] for f in fields) for role, note in expected.items()
        }
        assert actual == expected
        assert [h["id"] for h in other.history(kept)] == [picked]


@pytest.mark.parametrize("shorter", [False, True], ids=["content", "keywords"])
@pytest.mark.parametrize("change", ["deleted", "locked", "pinned", "rejected", "scope"])
def test_refresh_rechecks_selected_row(capture, store_mod, monkeypatch, shorter, change):
    store = capture._store
    old = FACT + LONGER if shorter else FACT
    new = FACT if shorter else FACT + DETAIL
    nid, _ = store.add(old, kind="decision", keywords="greenhouse", review="pending")
    with closing(store_mod.DecisionStore(store.db_path)) as other:
        def change_target():
            if change == "deleted":
                assert other.forget(nid)
            elif change == "rejected":
                assert other.reject(nid)
            else:
                sql = {"locked": "locked=1", "pinned": "pinned=1", "scope": "scope='office'"}[change]
                with other.conn:
                    other.conn.execute(f"UPDATE notes SET {sql} WHERE id=?", (nid,))
            return _note(other.conn, nid)

        verify = _before_write(store, monkeypatch, nid, change_target)
        refreshed = capture._merge_into_twin(new, ALIASES)
        expected = verify()
        assert _note(other.conn, nid) == expected
        assert not refreshed


def test_exact_match_fallback_does_not_touch_a_newly_pinned_twin(capture, store_mod, monkeypatch):
    store = capture._store
    nid, _ = store.add(FACT, kind="decision", keywords="greenhouse")
    with closing(store_mod.DecisionStore(store.db_path)) as other:
        def pin():
            with other.conn:
                other.conn.execute("UPDATE notes SET pinned=1 WHERE id=?", (nid,))
            return _note(other.conn, nid)

        verify = _before_write(store, monkeypatch, nid, pin)
        _extract(capture, FACT)
        expected = verify()
        assert _note(other.conn, nid) == expected
        assert not other.history(nid)


def test_shorter_forgotten_fact_does_not_refresh_keywords(capture):
    store = capture._store
    gone, _ = store.add(FACT, kind="decision")
    assert store.forget(gone)
    nid, _ = store.add(FACT + LONGER, kind="decision", keywords="greenhouse")
    before = _note(store.conn, nid)

    _extract(capture, FACT)

    assert _note(store.conn, nid) == before


@pytest.mark.parametrize("shorter", [False, True], ids=["content", "keywords"])
def test_refresh_rolls_back_if_proof_write_fails(capture, shorter):
    store = capture._store
    old = FACT + LONGER if shorter else FACT
    new = FACT if shorter else FACT + DETAIL
    nid, _ = store.add(old, kind="decision", keywords="greenhouse", review="pending")

    def state(db):
        return {table: db.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
                for table in ("notes", "postings", "note_links", "note_entities", "entities")}

    with closing(sqlite3.connect(store.db_path)) as db:
        before = state(db)
        with db:
            db.execute(f"""CREATE TRIGGER fail_proof BEFORE UPDATE OF proof_count ON notes
                           WHEN OLD.id = {nid}
                           BEGIN SELECT RAISE(ABORT, 'synthetic proof failure'); END""")

        with pytest.raises(sqlite3.IntegrityError, match="synthetic proof failure"):
            capture._merge_into_twin(new, ALIASES)

        assert not store.conn.in_transaction
        assert state(db) == before


@pytest.mark.parametrize("shorter", [False, True], ids=["content", "keywords"])
@pytest.mark.parametrize("review", ["active", "pending"])
def test_eligible_twin_refresh_keeps_review_and_adds_one_proof(capture, shorter, review):
    store = capture._store
    old = FACT + LONGER if shorter else FACT
    new = FACT if shorter else FACT + DETAIL
    nid, _ = store.add(old, kind="decision", keywords="greenhouse", review=review, proof_count=3)

    _extract(capture, new)

    note = _note(store.conn, nid)
    assert (note["content"], note["keywords"], note["proof_count"], note["review"]) == (
        old if shorter else new, ALIASES, 4, review,
    )
    assert [h["content"] for h in store.history(nid)] == ([] if shorter else [old])
    assert [r[0] for r in store.conn.execute("SELECT id FROM notes WHERE status='active'")] == [nid]
