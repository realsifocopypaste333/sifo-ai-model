from __future__ import annotations

import json
import shutil

import pytest

from sifo.model_package import ModelPackageError, export_sifomodel, import_sifomodel
from sifo.storage.model_store import SQLiteModelStore


def _model(store: SQLiteModelStore, model_id: str = "test-model") -> None:
    store.register_model(
        model_id,
        upstream_name="org/model",
        upstream_revision="a" * 40,
        license="Apache-2.0",
        manifest={"architecture": "fixture", "model_type": "fixture"},
    )
    store.put_tensor(
        model_id, "layer.0.weight",
        (b"0123456789abcdef" * 13),
        dtype="F16", shape=(52, 2), layer_index=0,
    )
    store.put_tensor(
        model_id, "__asset__/tokenizer.json",
        b'{"version":"1.0","model":{"type":"BPE"}}',
        dtype="U8", shape=(40,), compression=False,
    )


def test_sifomodel_round_trip_streams_tensors_and_assets(tmp_path):
    source = SQLiteModelStore(tmp_path / "source.sqlite3", chunk_bytes=17)
    _model(source)
    package = tmp_path / "fixture.sifomodel"

    exported = export_sifomodel(source, "test-model", package)
    assert exported["verified"] is True
    assert exported["tensor_count"] == 2
    assert (package / "manifest.json").is_file()
    assert (package / "tensors" / "shard-00000.sqlite").is_file()

    target = SQLiteModelStore(tmp_path / "target.sqlite3", chunk_bytes=11)
    imported = import_sifomodel(target, package)
    assert imported["verified"] is True
    assert imported["tensor_count"] == 2
    assert target.model_info("test-model")["upstream_revision"] == "a" * 40
    assert target.get_tensor_bytes("test-model", "layer.0.weight") == b"0123456789abcdef" * 13
    assert target.get_asset_bytes("test-model", "tokenizer.json") == b'{"version":"1.0","model":{"type":"BPE"}}'


def test_sifomodel_import_rejects_corrupt_shard_without_publishing(tmp_path):
    source = SQLiteModelStore(tmp_path / "source.sqlite3")
    _model(source)
    package = tmp_path / "fixture.sifomodel"
    export_sifomodel(source, "test-model", package)

    shard = package / "tensors" / "shard-00000.sqlite"
    with shard.open("ab") as handle:
        handle.write(b"corruption")
    target = SQLiteModelStore(tmp_path / "target.sqlite3")
    with pytest.raises(ModelPackageError, match="shard hash/size mismatch"):
        import_sifomodel(target, package)
    with pytest.raises(KeyError):
        target.model_info("test-model")


def test_sifomodel_import_requires_explicit_replace(tmp_path):
    source = SQLiteModelStore(tmp_path / "source.sqlite3")
    _model(source)
    package = tmp_path / "fixture.sifomodel"
    export_sifomodel(source, "test-model", package)

    target = SQLiteModelStore(tmp_path / "target.sqlite3")
    _model(target)
    with pytest.raises(ModelPackageError, match="already exists"):
        import_sifomodel(target, package)
    assert target.get_tensor_bytes("test-model", "layer.0.weight") == b"0123456789abcdef" * 13

    result = import_sifomodel(target, package, replace=True)
    assert result["verified"] is True


def test_sifomodel_rejects_unexpected_files_and_path_traversal(tmp_path):
    source = SQLiteModelStore(tmp_path / "source.sqlite3")
    _model(source)
    package = tmp_path / "fixture.sifomodel"
    export_sifomodel(source, "test-model", package)
    (package / "unexpected.txt").write_text("not part of manifest")
    target = SQLiteModelStore(tmp_path / "target.sqlite3")
    with pytest.raises(ModelPackageError, match="file inventory mismatch"):
        import_sifomodel(target, package)

    clean = tmp_path / "clean.sifomodel"
    shutil.copytree(package, clean)
    (clean / "unexpected.txt").unlink()
    manifest_path = clean / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["shards"][0]["path"] = "../escape.sqlite"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ModelPackageError, match="unsafe package path"):
        import_sifomodel(target, clean)


def test_sifomodel_overwrite_is_staged_and_preserves_previous_package_on_failure(tmp_path):
    source = SQLiteModelStore(tmp_path / "source.sqlite3")
    _model(source)
    package = tmp_path / "fixture.sifomodel"
    export_sifomodel(source, "test-model", package)
    original_manifest = (package / "manifest.json").read_bytes()
    sentinel = package / "keep-on-failure.txt"
    sentinel.write_text("old package remains intact")

    class FailingExportStore:
        def __getattr__(self, name):
            if name == "_connect":
                def fail_connect():
                    raise RuntimeError("simulated package write failure")
                return fail_connect
            return getattr(source, name)

    with pytest.raises(RuntimeError, match="simulated package write failure"):
        export_sifomodel(
            FailingExportStore(), "test-model", package, overwrite=True
        )
    assert (package / "manifest.json").read_bytes() == original_manifest
    assert sentinel.read_text() == "old package remains intact"
