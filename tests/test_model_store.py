from sifo.storage.model_store import ModelStoreError, SQLiteModelStore


def test_chunked_round_trip_and_integrity(tmp_path):
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=7)
    store.register_model(
        "olmo1b",
        upstream_name="allenai/OLMo-1B",
        upstream_revision="pinned-test-revision",
        manifest={"tokenizer": "upstream tokenizer"},
    )
    source = b"0123456789abcdefghijklmnopqrstuvwxyz"
    result = store.put_tensor(
        "olmo1b", "transformer.blocks.0.attn.q_proj.weight", source,
        dtype="F16", shape=(6, 3), layer_index=0,
    )
    assert result["chunk_count"] == 6
    assert store.get_tensor_bytes("olmo1b", "transformer.blocks.0.attn.q_proj.weight") == source
    assert store.verify_tensor("olmo1b", "transformer.blocks.0.attn.q_proj.weight")
    info = store.tensor_info("olmo1b", "transformer.blocks.0.attn.q_proj.weight")
    assert info["shape"] == [6, 3]
    assert info["layer_index"] == 0


def test_stream_input_is_chunked_without_joining_source(tmp_path):
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=4)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    parts = (part for part in (b"abc", b"defgh", b"ijk"))
    result = store.put_tensor_stream("m", "t", parts, dtype="U8", shape=(11,))
    assert result["chunk_count"] == 3
    assert b"".join(store.iter_tensor_chunks("m", "t")) == b"abcdefghijk"


def test_unknown_model_rejected(tmp_path):
    store = SQLiteModelStore(tmp_path / "models.sqlite3")
    try:
        store.put_tensor("missing", "t", b"x", dtype="U8", shape=(1,))
    except ModelStoreError as exc:
        assert "unknown model_id" in str(exc)
    else:
        raise AssertionError("expected ModelStoreError")
