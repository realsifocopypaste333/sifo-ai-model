import pytest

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

 
def test_zstd_chunk_round_trip_when_available(tmp_path):
    import pytest
    pytest.importorskip("zstandard")
    store = SQLiteModelStore(tmp_path / "zstd.sqlite3", chunk_bytes=9)
    store.register_model("m", upstream_name="source", upstream_revision="rev")
    original = (b"OLMo-SQLite-Zstandard-" * 100)
    store.put_tensor_stream(
        "m", "compressed", (original[i:i + 13] for i in range(0, len(original), 13)),
        dtype="U8", shape=(len(original),), compression=True, compression_codec="zstd",
    )
    assert b"".join(store.iter_tensor_chunks("m", "compressed")) == original
    assert store.verify_tensor("m", "compressed")


def test_promote_model_atomically_replaces_old_tensor_payloads(tmp_path):
    store = SQLiteModelStore(tmp_path / "promote.sqlite3", chunk_bytes=2)
    store.register_model("canonical", upstream_name="old-source", upstream_revision="old")
    store.put_tensor(
        "canonical", "stale.weight", b"old", dtype="U8", shape=(3,), compression=False
    )
    store.register_model("staging", upstream_name="new-source", upstream_revision="new")
    store.put_tensor(
        "staging", "fresh.weight", b"new-model", dtype="U8", shape=(9,), compression=False
    )

    store.promote_model("staging", "canonical")

    assert store.model_info("canonical")["upstream_name"] == "new-source"
    assert store.get_tensor_bytes("canonical", "fresh.weight") == b"new-model"
    assert [item["tensor_name"] for item in store.list_tensors("canonical")] == ["fresh.weight"]
    with pytest.raises(KeyError, match="staging"):
        store.model_info("staging")


def test_promote_model_requires_existing_staging_model(tmp_path):
    store = SQLiteModelStore(tmp_path / "promote.sqlite3")
    with pytest.raises(ModelStoreError, match="staging model not found"):
        store.promote_model("missing-stage", "canonical")
