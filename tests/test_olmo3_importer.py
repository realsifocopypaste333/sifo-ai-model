import json

import pytest

safetensors = pytest.importorskip("safetensors.numpy")
np = pytest.importorskip("numpy")

from sifo.importers.olmo3_safetensors import OLMo3ImportError, import_olmo3_stage4_sft
from sifo.storage.model_store import SQLiteModelStore

REVISION = "0123456789abcdef0123456789abcdef01234567"


def test_imports_olmo3_stage4_tensors_and_assets(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps({
        "architectures": ["Olmo3ForCausalLM"], "model_type": "olmo3",
        "num_hidden_layers": 2, "hidden_size": 8, "num_attention_heads": 2,
        "max_position_embeddings": 65536, "sliding_window": 4096,
    }))
    (source / "tokenizer.json").write_text('{"model": {}}')
    (source / "chat_template.jinja").write_text("{{ messages }}")
    expected = np.arange(48, dtype=np.float16).reshape(6, 8)
    safetensors.save_file({
        "model.layers.0.self_attn.q_proj.weight": expected,
        "model.norm.weight": np.ones((8,), dtype=np.float32),
    }, str(source / "model.safetensors"))
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=32)
    result = import_olmo3_stage4_sft(
        store, source, upstream_revision=REVISION, read_bytes=32,
    )
    assert result["model_id"] == "olmo3-1b-stage4-instruct"
    assert result["tensor_count"] == 2
    assert result["asset_count"] == 2
    assert store.tensor_info(
        "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"
    )["layer_index"] == 0
    assert store.get_tensor_bytes(
        "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"
    ) == expected.tobytes()
    assert store.get_asset_bytes(
        "olmo3-1b-stage4-instruct", "chat_template.jinja"
    ) == b"{{ messages }}"


def test_rejects_wrong_model_architecture(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({
        "architectures": ["OLMoForCausalLM"], "model_type": "hf_olmo",
    }))
    with pytest.raises(OLMo3ImportError, match="architecture"):
        import_olmo3_stage4_sft(
            SQLiteModelStore(tmp_path / "db.sqlite"), tmp_path,
            upstream_revision=REVISION,
        )


def test_requires_immutable_revision(tmp_path):
    with pytest.raises(ValueError, match="immutable"):
        import_olmo3_stage4_sft(
            SQLiteModelStore(tmp_path / "db.sqlite"), tmp_path,
            upstream_revision="main",
        )
