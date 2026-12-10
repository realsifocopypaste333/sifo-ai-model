import json

import pytest

safetensors = pytest.importorskip("safetensors.numpy")
np = pytest.importorskip("numpy")

from sifo.importers.olmo_safetensors import OLMoImportError, import_olmo1b_safetensors
from sifo.storage.model_store import SQLiteModelStore

REVISION = "0123456789abcdef0123456789abcdef01234567"


def test_imports_olmo_tensors_and_assets_in_bounded_slices(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps({
        "architectures": ["OLMoForCausalLM"], "model_type": "hf_olmo",
        "n_layers": 2, "d_model": 8, "n_heads": 2, "max_sequence_length": 32,
    }))
    (source / "tokenizer.json").write_text('{"model": {}}')
    expected = np.arange(48, dtype=np.float16).reshape(6, 8)
    safetensors.save_file({
        "transformer.blocks.0.attn.weight": expected,
        "transformer.final_norm.weight": np.ones((8,), dtype=np.float32),
    }, str(source / "model.safetensors"))
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=32)
    result = import_olmo1b_safetensors(
        store, source, upstream_revision=REVISION, read_bytes=32,
    )
    assert result["tensor_count"] == 2
    assert result["asset_count"] == 2
    assert store.tensor_info("olmo-1b", "transformer.blocks.0.attn.weight")["layer_index"] == 0
    assert store.get_tensor_bytes("olmo-1b", "transformer.blocks.0.attn.weight") == expected.tobytes()
    assert store.get_tensor_bytes("olmo-1b", "__asset__/tokenizer.json") == b'{"model": {}}'


def test_rejects_mutable_revision_and_wrong_architecture(tmp_path):
    with pytest.raises(ValueError, match="immutable"):
        import_olmo1b_safetensors(
            SQLiteModelStore(tmp_path / "db.sqlite"), tmp_path, upstream_revision="main"
        )
    (tmp_path / "config.json").write_text(json.dumps({
        "architectures": ["OtherModel"], "model_type": "other",
    }))
    with pytest.raises(OLMoImportError, match="architecture"):
        import_olmo1b_safetensors(
            SQLiteModelStore(tmp_path / "db2.sqlite"), tmp_path, upstream_revision=REVISION
        )
