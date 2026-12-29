"""Portable .sifomodel directory packages backed by independently verifiable SQLite shards.

Package export/import is streaming at tensor-chunk granularity. Import is staged
under a temporary model id and promoted only after every tensor and asset passes
its manifest, chunk and whole-tensor integrity checks.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import uuid
import zlib
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

from sifo.storage.model_store import ModelStoreError, SQLiteModelStore

SCHEMA = "sifo.model-package/v1"
MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DTYPE_BYTES = {
    "BOOL": 1, "BYTES": 1, "U8": 1, "I8": 1, "F8_E4M3": 1, "F8_E5M2": 1,
    "F16": 2, "BF16": 2, "I16": 2, "U16": 2,
    "F32": 4, "I32": 4, "U32": 4, "F64": 8, "I64": 8, "U64": 8,
}
SHARD_SCHEMA = """
CREATE TABLE tensors (
 tensor_name TEXT PRIMARY KEY, dtype TEXT NOT NULL, shape_json TEXT NOT NULL,
 layer_index INTEGER, byte_length INTEGER NOT NULL, chunk_count INTEGER NOT NULL,
 sha256 TEXT NOT NULL
);
CREATE TABLE tensor_chunks (
 tensor_name TEXT NOT NULL, chunk_index INTEGER NOT NULL, raw_size INTEGER NOT NULL,
 codec TEXT NOT NULL, checksum TEXT NOT NULL, payload BLOB NOT NULL,
 PRIMARY KEY(tensor_name, chunk_index),
 FOREIGN KEY(tensor_name) REFERENCES tensors(tensor_name)
);
"""


class ModelPackageError(RuntimeError):
    """Invalid, incomplete, or incompatible SIFO model package."""


def _safe_relative(value: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ModelPackageError("package paths must be non-empty POSIX-relative paths")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ModelPackageError(f"unsafe package path: {value!r}")
    return path.as_posix()


def _hash_file(path: Path, block_bytes: int = 1024 * 1024) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as handle:
        while True:
            block = handle.read(block_bytes)
            if not block:
                break
            digest.update(block)
            total += len(block)
    return digest.hexdigest(), total


def _package_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    resolved_root = root.resolve()
    for item in root.rglob("*"):
        if item.is_symlink():
            raise ModelPackageError(f"symbolic links are not permitted in packages: {item}")
        if not item.is_file():
            continue
        relative = _safe_relative(item.relative_to(root).as_posix())
        try:
            item.resolve().relative_to(resolved_root)
        except ValueError as exc:
            raise ModelPackageError(f"package file escapes root: {relative}") from exc
        files[relative] = item
    return files


def export_sifomodel(
    store: SQLiteModelStore,
    model_id: str,
    destination: str | Path,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Export one registered model to a directory ending in .sifomodel."""
    if not MODEL_ID_RE.fullmatch(model_id):
        raise ValueError("invalid model_id")
    target = Path(destination)
    if target.suffix != ".sifomodel":
        raise ValueError("destination must end with .sifomodel")
    # Validate the source completely before touching an existing destination.
    info = store.model_info(model_id)
    tensors = store.list_tensors(model_id)
    if not tensors:
        raise ModelPackageError("cannot export a model with no tensors or assets")
    for tensor in tensors:
        store.verify_tensor(model_id, tensor["tensor_name"])
    if target.exists():
        if not overwrite:
            raise FileExistsError(target)
        if not target.is_dir() or target.is_symlink():
            raise ModelPackageError("overwrite target must be a real directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    package_dir = Path(tempfile.mkdtemp(
        prefix=f".{target.name}.staging-", dir=target.parent
    ))
    try:
        (package_dir / "tensors").mkdir()
        (package_dir / "integrity").mkdir()
    except Exception:
        shutil.rmtree(package_dir, ignore_errors=True)
        raise
    shard_rel = "tensors/shard-00000.sqlite"
    shard_path = package_dir / shard_rel
    inventory = []
    try:
        with sqlite3.connect(shard_path) as out:
            out.execute("PRAGMA journal_mode=DELETE")
            out.executescript(SHARD_SCHEMA)
            out.execute("PRAGMA foreign_keys=ON")
            with store._connect() as source:
                for tensor in tensors:
                    name = tensor["tensor_name"]
                    row = source.execute(
                        "SELECT dtype, shape_json, layer_index, byte_length, chunk_count, sha256 "
                        "FROM tensors WHERE model_id=? AND tensor_name=?",
                        (model_id, name),
                    ).fetchone()
                    if row is None:
                        raise ModelPackageError(f"tensor disappeared during export: {name}")
                    out.execute(
                        "INSERT INTO tensors VALUES(?,?,?,?,?,?,?)",
                        (name, *row),
                    )
                    tensor_id = source.execute(
                        "SELECT tensor_id FROM tensors WHERE model_id=? AND tensor_name=?",
                        (model_id, name),
                    ).fetchone()[0]
                    for chunk in source.execute(
                        "SELECT chunk_index, raw_size, codec, checksum, payload "
                        "FROM tensor_chunks WHERE tensor_id=? ORDER BY chunk_index",
                        (tensor_id,),
                    ):
                        out.execute(
                            "INSERT INTO tensor_chunks VALUES(?,?,?,?,?,?)",
                            (name, *chunk),
                        )
                    inventory.append({
                        "name": name, "dtype": row[0], "shape": json.loads(row[1]),
                        "layer_index": row[2], "byte_length": row[3],
                        "chunk_count": row[4], "sha256": row[5], "shard": shard_rel,
                    })
            out.commit()
        shard_hash, shard_size = _hash_file(shard_path)
        manifest = {
            "schema": SCHEMA,
            "model": {
                "id": model_id,
                "upstream_name": info["upstream_name"],
                "upstream_revision": info["upstream_revision"],
                "license": info["license"],
                "metadata": info["manifest"],
            },
            "tensors": inventory,
            "shards": [{"path": shard_rel, "size_bytes": shard_size, "sha256": shard_hash}],
        }
        manifest_path = package_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        manifest_hash, _ = _hash_file(manifest_path)
        sums = f"{manifest_hash}  manifest.json\n{shard_hash}  {shard_rel}\n"
        (package_dir / "integrity" / "SHA256SUMS").write_text(sums, encoding="ascii")
        manifest_size = manifest_path.stat().st_size
        backup = None
        if target.exists():
            backup = target.parent / f".{target.name}.backup-{uuid.uuid4().hex}"
            os.replace(target, backup)
        try:
            os.replace(package_dir, target)
        except Exception:
            if backup is not None and backup.exists() and not target.exists():
                os.replace(backup, target)
            raise
        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)
        return {
            "package": str(target), "model_id": model_id,
            "tensor_count": len(inventory), "shard_count": 1,
            "package_bytes": manifest_size + shard_size,
            "verified": True,
        }
    except Exception:
        shutil.rmtree(package_dir, ignore_errors=True)
        raise


def _decode_package_chunk(codec: str, payload: bytes, raw_size: int, tensor_name: str, index: int) -> bytes:
    if raw_size < 0:
        raise ModelPackageError(f"negative raw chunk size: {tensor_name}[{index}]")
    if codec == "none":
        raw = bytes(payload)
    elif codec == "zlib":
        decoder = zlib.decompressobj()
        raw = decoder.decompress(payload, raw_size + 1)
        if decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
            raise ModelPackageError(f"invalid zlib chunk: {tensor_name}[{index}]")
    elif codec == "zstd":
        try:
            import zstandard
        except ImportError as exc:
            raise ModelPackageError("install sifo-ai-model[import] to read Zstandard shards") from exc
        raw = zstandard.ZstdDecompressor().decompress(payload, max_output_size=raw_size)
    else:
        raise ModelPackageError(f"unsupported package chunk codec: {codec}")
    if len(raw) != raw_size:
        raise ModelPackageError(f"chunk size mismatch: {tensor_name}[{index}]")
    return raw


def import_sifomodel(
    store: SQLiteModelStore,
    package: str | Path,
    *,
    model_id: str | None = None,
    replace: bool = False,
) -> dict[str, Any]:
    """Validate and stream a .sifomodel package into SQLite before atomic promotion."""
    root = Path(package)
    if not root.is_dir() or root.is_symlink() or root.suffix != ".sifomodel":
        raise ModelPackageError("package must be a real .sifomodel directory")
    files = _package_files(root)
    if "manifest.json" not in files or "integrity/SHA256SUMS" not in files:
        raise ModelPackageError("package manifest or SHA256SUMS is missing")
    try:
        manifest = json.loads(files["manifest.json"].read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ModelPackageError(f"invalid package manifest: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        raise ModelPackageError(f"unsupported package schema; expected {SCHEMA}")
    model = manifest.get("model")
    tensors = manifest.get("tensors")
    shards = manifest.get("shards")
    if not isinstance(model, dict) or not isinstance(tensors, list) or not tensors or not isinstance(shards, list) or not shards:
        raise ModelPackageError("manifest model, tensor inventory, or shard inventory is invalid")
    source_id = model.get("id")
    if not isinstance(source_id, str) or not MODEL_ID_RE.fullmatch(source_id):
        raise ModelPackageError("manifest model.id is invalid")
    target_id = model_id or source_id
    if not MODEL_ID_RE.fullmatch(target_id):
        raise ValueError("invalid target model_id")

    expected_files = {"manifest.json", "integrity/SHA256SUMS"}
    shard_paths: dict[str, Path] = {}
    for shard in shards:
        if not isinstance(shard, dict):
            raise ModelPackageError("shard inventory entries must be objects")
        rel = _safe_relative(shard.get("path"))
        if rel in shard_paths or rel not in files:
            raise ModelPackageError(f"missing or duplicate shard: {rel}")
        digest, size = _hash_file(files[rel])
        if digest != shard.get("sha256") or size != shard.get("size_bytes"):
            raise ModelPackageError(f"shard hash/size mismatch: {rel}")
        shard_paths[rel] = files[rel]
        expected_files.add(rel)
    if set(files) != expected_files:
        extras = sorted(set(files) - expected_files)
        missing = sorted(expected_files - set(files))
        raise ModelPackageError(f"package file inventory mismatch; extra={extras}, missing={missing}")

    sums_lines = files["integrity/SHA256SUMS"].read_text(encoding="ascii").splitlines()
    sums = {}
    for line in sums_lines:
        parts = line.split("  ", 1)
        if len(parts) != 2 or not SHA256_RE.fullmatch(parts[0]):
            raise ModelPackageError("malformed SHA256SUMS entry")
        rel = _safe_relative(parts[1])
        if rel in sums:
            raise ModelPackageError(f"duplicate SHA256SUMS path: {rel}")
        sums[rel] = parts[0]
    manifest_hash, _ = _hash_file(files["manifest.json"])
    if sums.get("manifest.json") != manifest_hash:
        raise ModelPackageError("manifest checksum mismatch")
    for rel, path in shard_paths.items():
        digest, _ = _hash_file(path)
        if sums.get(rel) != digest:
            raise ModelPackageError(f"SHA256SUMS mismatch: {rel}")
    if set(sums) != {"manifest.json", *shard_paths}:
        raise ModelPackageError("SHA256SUMS contains missing or unexpected entries")

    tensor_names = set()
    tensor_records = {}
    for item in tensors:
        if not isinstance(item, dict):
            raise ModelPackageError("tensor inventory entries must be objects")
        name = item.get("name")
        if not isinstance(name, str) or not name or name in tensor_names:
            raise ModelPackageError("tensor names must be non-empty and unique")
        tensor_names.add(name)
        rel = _safe_relative(item.get("shard"))
        if rel not in shard_paths:
            raise ModelPackageError(f"tensor references unknown shard: {rel}")
        if not isinstance(item.get("dtype"), str) or item["dtype"] not in DTYPE_BYTES:
            raise ModelPackageError(f"unsupported tensor dtype: {name}")
        if not isinstance(item.get("shape"), list):
            raise ModelPackageError(f"invalid tensor shape: {name}")
        if any(not isinstance(dim, int) or isinstance(dim, bool) or dim < 0 for dim in item["shape"]):
            raise ModelPackageError(f"invalid tensor shape: {name}")
        if not isinstance(item.get("byte_length"), int) or item["byte_length"] < 0:
            raise ModelPackageError(f"invalid tensor byte length: {name}")
        elements = 1
        for dimension in item["shape"]:
            elements *= dimension
        if elements * DTYPE_BYTES[item["dtype"]] != item["byte_length"]:
            raise ModelPackageError(f"tensor shape/dtype/byte length mismatch: {name}")
        if not isinstance(item.get("chunk_count"), int) or item["chunk_count"] < 0:
            raise ModelPackageError(f"invalid tensor chunk count: {name}")
        if item.get("layer_index") is not None and (
            not isinstance(item["layer_index"], int) or item["layer_index"] < 0
        ):
            raise ModelPackageError(f"invalid tensor layer index: {name}")
        if name.startswith("__asset__/"):
            _safe_relative(name[len("__asset__/"):])
        if not isinstance(item.get("sha256"), str) or not SHA256_RE.fullmatch(item["sha256"]):
            raise ModelPackageError(f"invalid tensor digest: {name}")
        tensor_records[name] = item

    staging_id = f"sifo-package-staging-{uuid.uuid4().hex}"
    store.delete_model(staging_id)
    store.register_model(
        staging_id,
        upstream_name=str(model.get("upstream_name") or "unknown"),
        upstream_revision=str(model.get("upstream_revision") or "unknown"),
        license=model.get("license"),
        manifest=model.get("metadata") if isinstance(model.get("metadata"), dict) else {},
    )
    imported = 0
    try:
        by_shard: dict[str, list[dict[str, Any]]] = {}
        for item in tensors:
            by_shard.setdefault(item["shard"], []).append(item)
        for rel, records in by_shard.items():
            uri = shard_paths[rel].resolve().as_uri() + "?mode=ro"
            with sqlite3.connect(uri, uri=True) as shard_db:
                shard_db.execute("PRAGMA query_only=ON")
                shard_db.execute("PRAGMA foreign_keys=ON")
                integrity = shard_db.execute("PRAGMA integrity_check").fetchone()
                if not integrity or integrity[0] != "ok":
                    raise ModelPackageError(f"SQLite shard integrity check failed: {rel}")
                foreign_key_errors = shard_db.execute("PRAGMA foreign_key_check").fetchall()
                if foreign_key_errors:
                    raise ModelPackageError(f"SQLite shard foreign-key check failed: {rel}")
                rows = {
                    row[0]: row[1:]
                    for row in shard_db.execute(
                        "SELECT tensor_name,dtype,shape_json,layer_index,byte_length,chunk_count,sha256 FROM tensors"
                    )
                }
                if set(rows) != {item["name"] for item in records}:
                    raise ModelPackageError(f"SQLite shard tensor inventory mismatch: {rel}")
                for item in records:
                    name = item["name"]
                    dtype, shape_json, layer_index, byte_length, chunk_count, digest = rows[name]
                    if (dtype != item["dtype"] or json.loads(shape_json) != item["shape"]
                        or layer_index != item.get("layer_index") or byte_length != item.get("byte_length")
                        or chunk_count != item.get("chunk_count") or digest != item["sha256"]):
                        raise ModelPackageError(f"tensor metadata mismatch: {name}")
                    whole = hashlib.sha256()
                    total = 0
                    expected_index = 0

                    def raw_chunks():
                        nonlocal total, expected_index
                        cursor = shard_db.execute(
                            "SELECT chunk_index,raw_size,codec,checksum,payload FROM tensor_chunks "
                            "WHERE tensor_name=? ORDER BY chunk_index", (name,)
                        )
                        for index, raw_size, codec, checksum, payload in cursor:
                            if index != expected_index:
                                raise ModelPackageError(f"missing chunk {expected_index}: {name}")
                            raw = _decode_package_chunk(codec, payload, raw_size, name, index)
                            if hashlib.sha256(raw).hexdigest() != checksum:
                                raise ModelPackageError(f"chunk checksum mismatch: {name}[{index}]")
                            whole.update(raw)
                            total += len(raw)
                            expected_index += 1
                            yield raw

                    store.put_tensor_stream(
                        staging_id, name, raw_chunks(), dtype=dtype, shape=json.loads(shape_json),
                        layer_index=layer_index, compression=True, compression_codec="zlib",
                    )
                    if expected_index != chunk_count or total != byte_length or whole.hexdigest() != digest:
                        raise ModelPackageError(f"whole tensor integrity mismatch: {name}")
                    imported += 1
        if imported != len(tensors):
            raise ModelPackageError("not all manifest tensors were imported")
        if replace:
            store.promote_model(staging_id, target_id, replace=True)
        else:
            if target_id != staging_id:
                existing = True
                try:
                    store.model_info(target_id)
                except KeyError:
                    existing = False
                if existing:
                    raise ModelPackageError(f"target model already exists: {target_id}; pass replace=True")
            store.promote_model(staging_id, target_id, replace=False)
        return {"model_id": target_id, "tensor_count": imported, "verified": True,
                "upstream_revision": model.get("upstream_revision")}
    except Exception:
        store.delete_model(staging_id)
        raise
