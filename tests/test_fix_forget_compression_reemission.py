import json

import pytest


@pytest.mark.parametrize("capture", [True, False], ids=["capturing", "capture-disabled"])
def test_compression_does_not_reemit_a_forgotten_candidate(provider, capture):
    forgotten = "We decided to wrap the ceramic tiles in mulberry paper."
    retained = "We decided to mount the prints on birch panels."
    messages = [{"role": "user", "content": forgotten}, {"role": "assistant", "content": retained}]
    first = provider.on_pre_compress(messages)
    assert forgotten in first and retained in first
    notes = json.loads(provider.handle_tool_call("memory_list", {"kind": "chat"}))["results"]
    note_id = next(row["id"] for row in notes if row["content"] == forgotten)
    assert json.loads(provider.handle_tool_call("memory_forget", {"id": note_id}))["deleted"]

    provider._config["auto_capture"] = capture
    block = provider.on_pre_compress(messages)
    notes = json.loads(provider.handle_tool_call("memory_list", {"kind": "chat"}))["results"]
    assert {row["content"] for row in notes} == {retained}
    assert retained in block
    assert forgotten not in block
