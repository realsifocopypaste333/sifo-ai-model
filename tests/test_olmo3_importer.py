import hashlib
import json
import struct

import pytest

safetensors = pytest.importorskip("safetensors.numpy")
np = pytest.importorskip("numpy")

from sifo.importers.olmo3_safetensors import OLMo3ImportError, import_olmo3_stage4_sft
from sifo.storage.model_store import SQLiteModelStore

def _import_fixture(*args, **kwargs):
    """Import intentionally incomplete synthetic fixtures without native qualification."""
    kwargs.setdefault("require_complete", False)
    return import_olmo3_stage4_sft(*args, **kwargs)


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
        "num_hidden_layers": 16, "hidden_size": 2048, "intermediate_size": 8192,
        "num_attention_heads": 16, "num_key_value_heads": 16,
        "max_position_embeddings": 65536, "sliding_window": 4096,
        "padded_vocab_size": 100352, "true_vocab_size": 100278,
        "layer_types": [kind for _ in range(4) for kind in (
            "sliding_attention", "sliding_attention", "sliding_attention", "full_attention"
        )],
        "rope_scaling": {"rope_type": "yarn", "factor": 8.0},
        "rope_theta": 500000.0, "qk_norm": True,
        "qk_norm_mode": "full_projection", "rms_norm_eps": 1e-6,
    }


def test_imports_olmo3_stage4_tensors_and_assets(tmp_path):
    source = tmp_path / "snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps(_config()))
    (source / "tokenizer.json").write_text('{"model": {}}')
    (source / "chat_template.jinja").write_text("{{ messages }}")
    (source / "README.md").write_text("Pinned model snapshot")
    (source / "metadata").mkdir()
    (source / "metadata" / "license.txt").write_text("license text")
    expected = np.arange(48, dtype=np.float16).reshape(6, 8)
    _write_safetensors(source / "model.safetensors", {
        "model.layers.0.self_attn.q_proj.weight": ("F16", (6, 8), expected.tobytes()),
        "model.norm.weight": ("F32", (8,), np.ones((8,), dtype=np.float32).tobytes()),
    })
    store = SQLiteModelStore(tmp_path / "models.sqlite3", chunk_bytes=32)
    store.register_model(
        "olmo3-1b-stage4-instruct", upstream_name="old-checkpoint",
        upstream_revision=REVISION, manifest={"model_type": "olmo3", "architecture": "Olmo3ForCausalLM"},
    )
    store.put_tensor(
        "olmo3-1b-stage4-instruct", "stale.old.weight", b"stale",
        dtype="U8", shape=(5,), compression=False,
    )
    result = _import_fixture(
        store, source, upstream_revision=REVISION, read_bytes=32, replace=True,
    )
    assert result["model_id"] == "olmo3-1b-stage4-instruct"
    assert result["tensor_count"] == 2
    assert result["asset_count"] == 5
    assert result["source_file_count"] == 6
    manifest = store.model_info("olmo3-1b-stage4-instruct")["manifest"]
    assert manifest["integrity_manifest_version"] == 1
    assert any(item["path"] == "model.safetensors" and item["role"] == "weight_shard" for item in manifest["source_files"])
    assert store.get_asset_bytes("olmo3-1b-stage4-instruct", "metadata/license.txt") == b"license text"
    imported_names = {item["tensor_name"] for item in store.list_tensors("olmo3-1b-stage4-instruct")}
    assert "stale.old.weight" not in imported_names
    assert not store.model_info("olmo3-1b-stage4-instruct")["upstream_name"] == "old-checkpoint"
    with store._connect() as conn:
        staged = conn.execute(
            "SELECT model_id FROM models WHERE model_id LIKE ?",
            ("olmo3-1b-stage4-instruct.__import_staging__.%",),
        ).fetchall()
    assert staged == []
    assert result["verification"]["complete"] is False
    assert store.tensor_info(
        "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"
    )["layer_index"] == 0
    assert store.get_tensor_bytes(
        "olmo3-1b-stage4-instruct", "model.layers.0.self_attn.q_proj.weight"
    ) == expected.tobytes()
    assert store.get_asset_bytes(
        "olmo3-1b-stage4-instruct", "chat_template.jinja"
    ) == b"{{ messages }}"
    assert store.get_asset_bytes(
        "olmo3-1b-stage4-instruct", "README.md"
    ) == b"Pinned model snapshot"
    with pytest.raises(ValueError, match="traverse"):
        store.get_asset_bytes("olmo3-1b-stage4-instruct", "../outside.txt")
    with pytest.raises(ValueError, match="POSIX-relative"):
        store.get_asset_bytes("olmo3-1b-stage4-instruct", "metadata\\\\license.txt")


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
    result = _import_fixture(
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


def test_rejects_wrong_olmo3_attention_or_rope_profile(tmp_path):
    config = _config()
    config["layer_types"] = ["full_attention"] * 16
    (tmp_path / "config.json").write_text(json.dumps(config))
    with pytest.raises(OLMo3ImportError, match="3:1 sliding/full"):
        import_olmo3_stage4_sft(
            SQLiteModelStore(tmp_path / "bad-profile.sqlite3"), tmp_path,
            upstream_revision=REVISION,
        )


def test_rejects_conversion_manifest_tensor_hash_mismatch(tmp_path):
    source = tmp_path / "manifest-snapshot"
    source.mkdir()
    (source / "config.json").write_text(json.dumps(_config()))
    raw = np.arange(8, dtype=np.uint16).tobytes()
    name = "model.layers.0.self_attn.q_proj.weight"
    _write_safetensors(source / "model.safetensors", {name: ("BF16", (2, 4), raw)})
    manifest = {
        "schema": "olmo3.base.hf_export/v1",
        "target": {
            "format": "huggingface_olmo3_safetensors", "tensor_count": 1,
            "parameter_count": 8, "padded_vocab_size": 100352,
            "tensor_sha256": {name: hashlib.sha256(raw).hexdigest()},
        },
    }
    (source / "conversion_manifest.json").write_text(json.dumps(manifest))
    valid = _import_fixture(
        SQLiteModelStore(tmp_path / "manifest-valid.sqlite3"), source,
        upstream_revision=REVISION, read_bytes=16,
    )
    assert valid["tensor_count"] == 1

    manifest["target"]["tensor_sha256"][name] = "0" * 64
    (source / "conversion_manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(OLMo3ImportError, match="tensor SHA256"):
        import_olmo3_stage4_sft(
            SQLiteModelStore(tmp_path / "manifest-invalid.sqlite3"), source,
            upstream_revision=REVISION, read_bytes=16,
        )


def test_import_refuses_existing_model_without_explicit_replace(tmp_path):
    store = SQLiteModelStore(tmp_path / "no-replace.sqlite3")
    store.register_model(
        "olmo3-1b-stage4-instruct",
        upstream_name="preserved-source",
        upstream_revision=REVISION,
        manifest={"preserve": True},
    )
    store.put_tensor(
        "olmo3-1b-stage4-instruct", "preserved.weight",
        b"keep-this-model", dtype="U8", shape=(15,), compression=False,
    )

    with pytest.raises(OLMo3ImportError, match="pass replace=True"):
        import_olmo3_stage4_sft(
            store, tmp_path / "does-not-need-to-exist",
            upstream_revision=REVISION,
        )

    assert store.model_info("olmo3-1b-stage4-instruct")["upstream_name"] == "preserved-source"
    assert store.get_tensor_bytes("olmo3-1b-stage4-instruct", "preserved.weight") == b"keep-this-model"


def test_import_rejects_upstream_sha256sum_mismatch(tmp_path):
    source = tmp_path / "bad-sums"
    source.mkdir()
    (source / "config.json").write_text(json.dumps(_config()))
    tensor_name = "model.layers.0.self_attn.q_proj.weight"
    raw = np.arange(8, dtype=np.uint16).tobytes()
    _write_safetensors(source / "model.safetensors", {
        tensor_name: ("BF16", (2, 4), raw),
    })
    (source / "tokenizer.json").write_text('{"model": {}}')
    (source / "SHA256SUMS").write_text(
        "0" * 64 + "  model.safetensors\n"
    )

    with pytest.raises(OLMo3ImportError, match="SHA256SUMS mismatch"):
        _import_fixture(
            SQLiteModelStore(tmp_path / "bad-sums.sqlite3"),
            source,
            upstream_revision=REVISION,
            read_bytes=16,
        )


def test_complete_import_requires_upstream_sha256sums(tmp_path):
    source = tmp_path / "missing-sums"
    source.mkdir()
    (source / "config.json").write_text(json.dumps(_config()))
    _write_safetensors(source / "model.safetensors", {
        "model.layers.0.self_attn.q_proj.weight": (
            "BF16", (2, 4), np.arange(8, dtype=np.uint16).tobytes()
        ),
    })
    store = SQLiteModelStore(tmp_path / "missing-sums.sqlite3")

    with pytest.raises(OLMo3ImportError, match="require the upstream SHA256SUMS"):
        import_olmo3_stage4_sft(
            store, source, upstream_revision=REVISION, require_complete=True,
        )

    with store._connect() as conn:
        staged = conn.execute(
            "SELECT model_id FROM models WHERE model_id LIKE ?",
            ("olmo3-1b-stage4-instruct.__import_staging__.%",),
        ).fetchall()
    assert staged == []
