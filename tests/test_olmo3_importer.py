import json
import struct

import pytest

safetensors = pytest.importorskip("safetensors.numpy")
np = pytest.importorskip("numpy")

from sifo.importers.olmo3_safetensors import OLMo3ImportError, import_olmo3_stage4_sft
from sifo.storage.model_store import SQLiteModelStore

REVISION = "0123456789abcdef0123456789abcdef01234567"


def _write_safetensors(path, tensors):
    """Write a tiny Safetensors fixture from raw dtype/shape/payload tuples."""
    header = {}
    payload = bytearray()
    for name, (dtype, shape, raw) in tensors.items():
        start = len(payload)
        payload.extend(raw)
        header[name] = {
            "dtype": dtype,
            "shape": list(shape),
            "data_offsets": [start, len(payload)],
        }
    encoded = json.dumps(header, separators=(",", ":")).encode("utf-8")
    path.write_bytes(struct.pack("<Q", len(encoded)) + encoded + payload)


def _config():
    return {
        "architectures": ["Olmo3ForCausalLM"], "model_type": "olmo3",
        "num_hidden_layers": 16, "hidden_size": 2048, "num_attention_heads": 16,
        "max_position_embeddings": 65536, "sliding_window": 4096,
    }


def test_imports_olmo3_stage4_tensors_and_assets(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps(_config()))
    (source / "tokenizer.json").write_text('{"model": {}}')
    (source / "chat_template.jinja").write_text("{{ messages }}")
    expected = np.arange(48, dtype=np.float16).reshape(6, 8)
    _write_safetensors(source / "model.safetensors", {
        "model.layers.0.self_attn.q_proj.weight": ("F16", (6, 8), expected.tobytes()),
        "model.norm.weight": ("F32", (8,), np.ones((8,), dtype=np.float32).tobytes()),
    })
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=32)
    result = import_olmo3_stage4_sft(
        store, source, upstream_revision=REVISION, read_bytes=32,
    )
    assert result["model_id"] == "olmo3-1b-stage4-instruct"
    assert result["tensor_count"] == 2
    assert result["asset_count"] == 3
    assert store.tensor_info(
        "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"
    )["layer_index"] == 0
    assert store.get_tensor_bytes(
        "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"
    ) == expected.tobytes()
    assert store.get_asset_bytes(
        "olmo3-1b-stage4-instruct", "chat_template.jinja"
    ) == b"{{ messages }}"


def test_imports_bfloat16_as_opaque_bytes_without_numpy_conversion(tmp_path):
    source = tmp_path / "bf16-snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps(_config()))
    # Two BF16 values represented by their exact 16-bit little-endian payload.
    expected = bytes.fromhex("803f00c0")
    _write_safetensors(source / "model.safetensors", {
        "model.layers.0.self_attn.q_proj.weight": ("BF16", (2,), expected),
    })
    store = SQLiteModelStore(tmp_path / "bf16.sqlite3", chunk_bytes=2)
    result = import_olmo3_stage4_sft(
        store, source, upstream_revision=REVISION, read_bytes=2,
    )
    assert result["tensor_count"] == 1
    assert store.tensor_info(
        "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"
    )["dtype"] == "BF16"
    assert store.get_tensor_bytes(
        "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"
    ) == expected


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


def test_rejects_shard_path_traversal(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps(_config()))
    (source / "model.safetensors.index.json").write_text(json.dumps({
        "weight_map": {"model.layers.0.weight": "../escape.safetensors"},
    }))
    with pytest.raises(OLMo3ImportError, match="escapes"):
        import_olmo3_stage4_sft(
            SQLiteModelStore(tmp_path / "db.sqlite"), source,
            upstream_revision=REVISION,
        )
