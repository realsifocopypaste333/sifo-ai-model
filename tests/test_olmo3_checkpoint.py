import json

import pytest

safetensors = pytest.importorskip("safetensors.numpy")
np = pytest.importorskip("numpy")

from sifo.importers.olmo3_safetensors import import_olmo3_stage4_sft
from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
from sifo.storage.model_store import SQLiteModelStore

REVISION = "0123456789abcdef0123456789abcdef01234567"


def test_olmo3_checkpoint_adapter_exposes_model_metadata_and_layers(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps({
        "architectures": ["Olmo3ForCausalLM"], "model_type": "olmo3",
        "num_hidden_layers": 16, "hidden_size": 2048, "num_attention_heads": 16,
        "max_position_embeddings": 65536, "sliding_window": 4096,
    }))
    (source / "tokenizer.json").write_text('{"version":"1.0","truncation":null,"padding":null,"added_tokens":[],"normalizer":null,"pre_tokenizer":null,"post_processor":null,"decoder":null,"model":{"type":"WordLevel","vocab":{"hello":0},"unk_token":"[UNK]"}}')
    safetensors.save_file({
        f"model.layers.{index}.self_attn.q_proj.weight": np.ones((8, 8), dtype=np.float16)
        for index in range(16)
    }, str(source / "model.safetensors"))
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=64)
    import_olmo3_stage4_sft(store, source, upstream_revision=REVISION, read_bytes=64)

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
    assert report["verified_tensor_count"] == 18
    assert report["verified_asset_count"] == 2
    assert report["source_file_count"] == 3
    assert report["layer_tensor_counts"]["15"] == 1
    assert report["tokenizer_vocab_size"] > 0


def test_olmo3_checkpoint_integrity_detects_corrupted_tensor(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps({
        "architectures": ["Olmo3ForCausalLM"], "model_type": "olmo3",
        "num_hidden_layers": 16, "hidden_size": 2048, "num_attention_heads": 16,
        "max_position_embeddings": 65536, "sliding_window": 4096,
    }))
    (source / "tokenizer.json").write_text('{"version":"1.0","truncation":null,"padding":null,"added_tokens":[],"normalizer":null,"pre_tokenizer":null,"post_processor":null,"decoder":null,"model":{"type":"WordLevel","vocab":{"hello":0},"unk_token":"[UNK]"}}')
    safetensors.save_file({
        f"model.layers.{index}.self_attn.q_proj.weight": np.ones((8, 8), dtype=np.float16)
        for index in range(16)
    }, str(source / "model.safetensors"))
    store = SQLiteModelStore(tmp_path / "corrupt.sqlite3", chunk_bytes=64)
    import_olmo3_stage4_sft(store, source, upstream_revision=REVISION, read_bytes=64)
    with store._connect() as conn:
        conn.execute(
            "UPDATE tensors SET sha256=? WHERE model_id=? AND tensor_name=?",
            ("0" * 64, "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"),
        )
    checkpoint = SQLiteOLMo3Checkpoint(store)
    with pytest.raises(Exception, match="tensor verification failed"):
        checkpoint.verify_integrity()
