import json
import sqlite3

import pytest

from sifo.exporters.ollama_safetensors import OllamaExportError, export_olmo3_to_safetensors
from sifo.storage.model_store import SQLiteModelStore


def test_export_refuses_full_tensor_checksum_mismatch(tmp_path):
    db = tmp_path / "models.sqlite3"
    store = SQLiteModelStore(db, chunk_bytes=4)
    store.register_model(
        "olmo3-test",
        upstream_name="test/model",
        upstream_revision="0123456789abcdef0123456789abcdef01234567",
        manifest={"model_type": "olmo3", "architecture": "Olmo3ForCausalLM"},
    )
    for filename, data in (
        ("config.json", json.dumps({"model_type": "olmo3"}).encode()),
        ("tokenizer.json", b'{"model":{}}'),
    ):
        store.put_tensor(
            "olmo3-test", f"__asset__/{filename}", data,
            dtype="BYTES", shape=(len(data),), compression=False,
        )
    store.put_tensor(
        "olmo3-test", "model.layers.0.weight", b"valid-weight-payload",
        dtype="U8", shape=(20,), compression=False,
    )
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE tensors SET sha256=? WHERE model_id=? AND tensor_name=?",
            ("0" * 64, "olmo3-test", "model.layers.0.weight"),
        )

    with pytest.raises(OllamaExportError, match="full tensor checksum mismatch"):
        export_olmo3_to_safetensors(
            store, tmp_path / "export", model_id="olmo3-test"
        )


def test_export_excludes_derived_virtual_gguf_records(tmp_path):
    store = SQLiteModelStore(tmp_path / "derived.sqlite3", chunk_bytes=8)
    store.register_model(
        "olmo3-test", upstream_name="test/model",
        upstream_revision="0123456789abcdef0123456789abcdef01234567",
        manifest={
            "model_type": "olmo3", "architecture": "Olmo3ForCausalLM",
            "asset_files": [
                {"path": "config.json", "size_bytes": 20, "sha256": "unused"},
                {"path": "tokenizer.json", "size_bytes": 14, "sha256": "unused"},
            ],
            "virtual_gguf": {"metadata_asset": "gguf/metadata.bin"},
        },
    )
    for name, data in (
        ("config.json", b'{"model_type":"olmo3"}'),
        ("tokenizer.json", b'{"model":{}}'),
        ("gguf/metadata.bin", b"derived-gguf-metadata"),
    ):
        store.put_tensor(
            "olmo3-test", f"__asset__/{name}", data,
            dtype="BYTES", shape=(len(data),), compression=False,
        )
    store.put_tensor(
        "olmo3-test", "model.layers.0.weight", b"canonical-weight",
        dtype="U8", shape=(16,), compression=False,
    )
    store.put_tensor(
        "olmo3-test", "__gguf_tensor__/00000000", b"derived-gguf-weight",
        dtype="BYTES", shape=(19,), compression=False,
    )

    result = export_olmo3_to_safetensors(
        store, tmp_path / "export", model_id="olmo3-test"
    )
    exported = (tmp_path / "export" / "model.safetensors").read_bytes()
    header_size = int.from_bytes(exported[:8], "little")
    header = json.loads(exported[8:8 + header_size])
    assert result["tensor_count"] == 1
    assert set(header) == {"model.layers.0.weight", "__metadata__"}
    assert not (tmp_path / "export" / "gguf" / "metadata.bin").exists()
    assert exported[8 + header_size:] == b"canonical-weight"
