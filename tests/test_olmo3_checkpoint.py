import json
import sqlite3

import pytest

safetensors = pytest.importorskip("safetensors.numpy")
np = pytest.importorskip("numpy")

from sifo.importers.olmo3_safetensors import import_olmo3_stage4_sft
from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
from sifo.storage.model_store import SQLiteModelStore

def _import_fixture(*args, **kwargs):
    """Import intentionally incomplete synthetic fixtures without native qualification."""
    kwargs.setdefault("require_complete", False)
    return import_olmo3_stage4_sft(*args, **kwargs)


REVISION = "0123456789abcdef0123456789abcdef01234567"


def test_olmo3_checkpoint_adapter_exposes_model_metadata_and_layers(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps({
        "architectures": ["Olmo3ForCausalLM"], "model_type": "olmo3",
        "num_hidden_layers": 16, "hidden_size": 2048, "intermediate_size": 8192,
        "num_attention_heads": 16, "num_key_value_heads": 16,
        "max_position_embeddings": 65536, "sliding_window": 4096,
        "layer_types": [kind for _ in range(4) for kind in (
            "sliding_attention", "sliding_attention", "sliding_attention", "full_attention"
        )],
        "rope_scaling": {"rope_type": "yarn", "factor": 8.0},
        "rope_theta": 500000.0, "qk_norm": True,
        "qk_norm_mode": "full_projection", "rms_norm_eps": 1e-6,
    }))
    (source / "tokenizer.json").write_text('{"version":"1.0","truncation":null,"padding":null,"added_tokens":[],"normalizer":null,"pre_tokenizer":null,"post_processor":null,"decoder":null,"model":{"type":"WordLevel","vocab":{"hello":0,"[UNK]":1},"unk_token":"[UNK]"}}')
    (source / "tokenizer_config.json").write_text("{}")
    safetensors.save_file({
        f"model.layers.{index}.self_attn.q_proj.weight": np.ones((8, 8), dtype=np.float16)
        for index in range(16)
    }, str(source / "model.safetensors"))
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=64)
    _import_fixture(store, source, upstream_revision=REVISION, read_bytes=64)

    checkpoint = SQLiteOLMo3Checkpoint(store)
    assert checkpoint.num_layers == 16
    assert checkpoint.hidden_size == 2048
    assert checkpoint.max_context == 65536
    assert checkpoint.sliding_window == 4096
    assert len(checkpoint.layer_tensors(0)) == 1
    assert len(checkpoint.layer_tensors(15)) == 1
    assert checkpoint.config["model_type"] == "olmo3"
    report = checkpoint.verify_integrity()
    assert report["ok"] is True
    assert report["database_integrity"]["ok"] is True
    assert report["database_integrity"]["foreign_key_violations"] == 0
    assert report["verified_tensor_count"] == 19
    assert report["verified_storage_entry_count"] == 19
    assert report["source_weight_tensor_count"] == 16
    assert report["verified_upstream_sha256sum_count"] == 0
    assert report["verified_asset_count"] == 3
    assert report["source_file_count"] == 4
    assert report["layer_tensor_counts"]["15"] == 1
    assert report["tokenizer_vocab_size"] > 0

    # A derived virtual-GGUF asset must not invalidate the pinned HF inventory.
    store.put_tensor(
        "olmo3-1b-stage4-instruct", "__asset__/gguf/metadata.bin",
        b"derived-gguf-metadata", dtype="BYTES", shape=(21,), compression=False,
    )
    store.put_tensor(
        "olmo3-1b-stage4-instruct", "__gguf_tensor__/00000000",
        b"derived-gguf-tensor", dtype="BYTES", shape=(19,), compression=False,
    )
    info = store.model_info("olmo3-1b-stage4-instruct")
    manifest = dict(info["manifest"])
    manifest["virtual_gguf"] = {
        "format": "GGUF", "metadata_asset": "gguf/metadata.bin",
        "tensor_count": 1, "tensors": [],
    }
    store.register_model(
        "olmo3-1b-stage4-instruct", upstream_name=info["upstream_name"],
        upstream_revision=info["upstream_revision"], license=info["license"],
        manifest=manifest,
    )
    repeated_report = SQLiteOLMo3Checkpoint(store).verify_integrity()
    assert repeated_report["ok"] is True
    assert repeated_report["verified_tensor_count"] == 21
    assert repeated_report["verified_asset_count"] == 3


def test_olmo3_checkpoint_integrity_detects_corrupted_tensor(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps({
        "architectures": ["Olmo3ForCausalLM"], "model_type": "olmo3",
        "num_hidden_layers": 16, "hidden_size": 2048, "intermediate_size": 8192,
        "num_attention_heads": 16, "num_key_value_heads": 16,
        "max_position_embeddings": 65536, "sliding_window": 4096,
        "layer_types": [kind for _ in range(4) for kind in (
            "sliding_attention", "sliding_attention", "sliding_attention", "full_attention"
        )],
        "rope_scaling": {"rope_type": "yarn", "factor": 8.0},
        "rope_theta": 500000.0, "qk_norm": True,
        "qk_norm_mode": "full_projection", "rms_norm_eps": 1e-6,
    }))
    (source / "tokenizer.json").write_text('{"version":"1.0","truncation":null,"padding":null,"added_tokens":[],"normalizer":null,"pre_tokenizer":null,"post_processor":null,"decoder":null,"model":{"type":"WordLevel","vocab":{"hello":0},"unk_token":"[UNK]"}}')
    (source / "tokenizer_config.json").write_text("{}")
    safetensors.save_file({
        f"model.layers.{index}.self_attn.q_proj.weight": np.ones((8, 8), dtype=np.float16)
        for index in range(16)
    }, str(source / "model.safetensors"))
    store = SQLiteModelStore(tmp_path / "corrupt.sqlite3", chunk_bytes=64)
    _import_fixture(store, source, upstream_revision=REVISION, read_bytes=64)
    with store._connect() as conn:
        conn.execute(
            "UPDATE tensors SET sha256=? WHERE model_id=? AND tensor_name=?",
            ("0" * 64, "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"),
        )
    checkpoint = SQLiteOLMo3Checkpoint(store)
    with pytest.raises(Exception, match="tensor verification failed"):
        checkpoint.verify_integrity()


def test_olmo3_checkpoint_reads_bounded_tensor_row_ranges(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    config = {
        "architectures": ["Olmo3ForCausalLM"], "model_type": "olmo3",
        "num_hidden_layers": 16, "hidden_size": 2048, "intermediate_size": 8192,
        "num_attention_heads": 16, "num_key_value_heads": 16,
        "max_position_embeddings": 65536, "sliding_window": 4096,
        "layer_types": [kind for _ in range(4) for kind in (
            "sliding_attention", "sliding_attention", "sliding_attention", "full_attention"
        )],
        "rope_scaling": {"rope_type": "yarn", "factor": 8.0},
        "rope_theta": 500000.0, "qk_norm": True,
        "qk_norm_mode": "full_projection", "rms_norm_eps": 1e-6,
    }
    (source / "config.json").write_text(json.dumps(config))
    (source / "tokenizer.json").write_text('{"model": {}}')
    (source / "tokenizer_config.json").write_text("{}")
    safetensors.save_file({
        f"model.layers.{index}.self_attn.q_proj.weight": np.ones((8, 8), dtype=np.float16)
        for index in range(16)
    }, str(source / "model.safetensors"))
    store = SQLiteModelStore(tmp_path / "ranges.sqlite3", chunk_bytes=7)
    _import_fixture(store, source, upstream_revision=REVISION, read_bytes=64)
    matrix = np.arange(24, dtype=np.float16).reshape(6, 4)
    store.put_tensor(
        "olmo3-1b-stage4-instruct", "fixture.matrix", matrix.tobytes(),
        dtype="F16", shape=matrix.shape, compression=False,
    )
    checkpoint = SQLiteOLMo3Checkpoint(store)
    metadata_reads = []
    original_tensor_info = store.tensor_info

    def counted_tensor_info(model_id, tensor_name):
        metadata_reads.append((model_id, tensor_name))
        return original_tensor_info(model_id, tensor_name)

    store.tensor_info = counted_tensor_info
    result = checkpoint.tensor_array_range(
        "fixture.matrix", 2, 5, output_dtype="float32", max_bytes=128,
    )
    repeated = checkpoint.tensor_array_range(
        "fixture.matrix", 1, 3, output_dtype="float32", max_bytes=128,
    )
    np.testing.assert_array_equal(result, matrix[2:5].astype(np.float32))
    np.testing.assert_array_equal(repeated, matrix[1:3].astype(np.float32))
    assert metadata_reads == [("olmo3-1b-stage4-instruct", "fixture.matrix")]
    with pytest.raises(Exception, match="max_bytes"):
        checkpoint.tensor_array_range("fixture.matrix", 0, 6, max_bytes=16)

def test_sqlite_database_integrity_detects_foreign_key_orphans(tmp_path):
    from sifo.storage.model_store import ModelStoreError

    store = SQLiteModelStore(tmp_path / "orphan.sqlite3")
    with sqlite3.connect(store.path) as conn:
        conn.execute(
            "INSERT INTO tensor_chunks(tensor_id, chunk_index, raw_size, codec, checksum, payload) "
            "VALUES(999999, 0, 0, 'none', ?, ?)",
            ("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", b""),
        )
    with pytest.raises(ModelStoreError, match="foreign_key_check failed"):
        store.verify_database_integrity()
