"""An explicit forget and a repeat capture must serialize on the same database."""

import json
import sqlite3
from contextlib import closing

import pytest


TURN = [
    {"role": "user", "content": "The pottery class will use a speckled glaze."},
    {"role": "assistant", "content": "I will set out the sample tiles."},
]
NOTE = "The weaving class will use linen thread."


@pytest.mark.parametrize("forget_first", [True, False], ids=["forget-first", "capture-first"])
def test_session_end_cannot_recapture_forgotten_turn(provider, store_mod, forget_first):
    store = provider._store
    provider.sync_turn(TURN[0]["content"], TURN[1]["content"])
    (original,) = store.list(kind="chat")
    note_id, content = original["id"], original["content"]
    attempts = []

    with closing(store_mod.DecisionStore(store.db_path)) as peer:
        assert [hit["id"] for hit in peer.search("speckled glaze")] == [note_id]
        # The callback runs on the capturing thread. A busy writer must return immediately.
        peer.conn.execute("PRAGMA busy_timeout=0")

        def try_forget(sql):
            if not attempts and sql.startswith("SELECT id FROM notes WHERE content_hash="):
                try:
                    attempts.append(peer.forget(note_id))
                except Exception as exc:
                    attempts.append(exc)  # SQLite does not propagate exceptions from trace callbacks.

        if forget_first:
            assert peer.forget(note_id)
        else:
            store.conn.set_trace_callback(try_forget)
        try:
            provider.on_session_end(TURN)
        finally:
            store.conn.set_trace_callback(None)

        if not forget_first:
            (attempt,) = attempts
            if isinstance(attempt, sqlite3.OperationalError) and "locked" in str(attempt):
                assert peer.get(note_id)["proof_count"] == original["proof_count"] + 1
                assert peer.forget(note_id)
            elif isinstance(attempt, Exception):
                raise attempt
            else:
                assert attempt is True

    refused = json.loads(provider.handle_tool_call("memory_remember", {"content": content}))
    assert refused["refused"] and "forgotten" in refused["error"]
    db_path = store.db_path
    provider.shutdown()
    with closing(store_mod.DecisionStore(db_path)) as reopened:
        assert reopened.is_forgotten(content)
        assert reopened.search("speckled glaze") == []
        assert reopened.find_by_content(content) is None


def test_explicit_remember_works_when_automatic_capture_is_skipped(provider):
    provider.on_session_switch("cron_studio")
    provider.on_session_end(TURN)
    assert provider._store.count() == 0

    remembered = json.loads(provider.handle_tool_call("memory_remember", {"content": NOTE}))
    duplicate = json.loads(provider.handle_tool_call("memory_remember", {"content": NOTE}))
    assert remembered["created"]
    assert (duplicate["id"], duplicate["created"]) == (remembered["id"], False)
    assert [hit["id"] for hit in provider._store.search("linen thread")] == [remembered["id"]]


@pytest.mark.parametrize("commit", [False, True], ids=["batched", "default-commit"])
def test_add_leaves_caller_transaction_open(store, store_mod, commit):
    with closing(store_mod.DecisionStore(store.db_path)) as peer:
        store.conn.execute("BEGIN IMMEDIATE")
        note_id, created = store.add(NOTE, commit=commit)
        assert created and store.get(note_id) is not None
        assert store.conn.in_transaction
        assert peer.get(note_id) is None
        store.conn.rollback()
        assert store.get(note_id) is None
        assert peer.search("linen thread") == []


@pytest.mark.parametrize("in_batch", [False, True], ids=["standalone", "caller-transaction"])
def test_add_rolls_back_failed_insert(store, store_mod, in_batch):
    store.conn.execute("""CREATE TRIGGER fail_link BEFORE INSERT ON note_entities
                          BEGIN SELECT RAISE(ABORT, 'synthetic link failure'); END""")
    with closing(store_mod.DecisionStore(store.db_path)) as peer:
        if in_batch:
            store.conn.execute("BEGIN IMMEDIATE")
            store.conn.execute("INSERT INTO meta(key, value) VALUES ('sample', 'value')")

        with pytest.raises(sqlite3.IntegrityError, match="synthetic link failure"):
            store.add(NOTE, entities=["weaving class"])

        assert store.conn.in_transaction is in_batch
        assert store.get_meta("sample") == ("value" if in_batch else None)
        for table in ("notes", "postings", "entities"):
            assert store.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
        assert peer.search("linen thread") == []
        if in_batch:
            assert peer.get_meta("sample") is None
            store.conn.commit()
            assert peer.get_meta("sample") == "value"

        store.conn.execute("DROP TRIGGER fail_link")
        note_id, created = store.add(NOTE, entities=["weaving class"])
        assert created and [hit["id"] for hit in peer.search("linen thread")] == [note_id]
