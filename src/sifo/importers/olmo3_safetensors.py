"""Import the selected OLMo 3 1B Stage 4 Instruct Safetensors checkpoint.

BF16 payloads are copied as opaque little-endian bytes. The NumPy Safetensors
backend is used only for validated metadata; no BF16-to-NumPy conversion occurs.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

from sifo.storage.model_store import SQLiteModelStore

MODEL_REPO = "ArchSpace-Collection/OLMo3-1B-stage4-instruct"
MODEL_ID = "olmo3-1b-stage4-instruct"
_REVISION_RE = re.compile(r"^[0-9a-f]{40}$")
_LAYER_RE = re.compile(r"(?:layers|blocks)\.(\d+)\.")
def _sha256_file(path: Path, read_bytes: int) -> str:
    """Hash a source file incrementally without loading it into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            part = handle.read(read_bytes)
            if not part:
                break
            digest.update(part)
    return digest.hexdigest()


def _source_inventory(root: Path, shard_paths: list[Path], read_bytes: int):
    """Return every snapshot file, distinguishing weight shards from model assets."""
    shard_names = {path.relative_to(root).as_posix() for path in shard_paths}
    inventory = []
    assets = []
    root_resolved = root.resolve()
    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".cache" in path.relative_to(root).parts:
            continue
        resolved = path.resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError as exc:
            raise OLMo3ImportError(f"source file escapes checkpoint directory: {path}") from exc
        relative = path.relative_to(root).as_posix()
        size = path.stat().st_size
        digest = _sha256_file(path, read_bytes)
        role = "weight_shard" if relative in shard_names else "asset"
        record = {"path": relative, "role": role, "size_bytes": size, "sha256": digest}
        inventory.append(record)
        if role == "asset":
            assets.append((relative, path, size, digest))
    return inventory, assets


def _verify_source_sha256sums(
    root: Path,
    source_files: list[dict[str, Any]],
    *,
    required: bool,
) -> dict[str, str]:
    """Verify the upstream SHA256SUMS file against the streamed source inventory."""
    sums_path = root / "SHA256SUMS"
    if not sums_path.is_file():
        if required:
            raise OLMo3ImportError(
                "complete OLMo 3 imports require the upstream SHA256SUMS file"
            )
        return {}

    actual_hashes = {item["path"]: item["sha256"] for item in source_files}
    verified: dict[str, str] = {}
    try:
        lines = sums_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise OLMo3ImportError(f"cannot read upstream SHA256SUMS: {exc}") from exc

    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        parts = line.split(maxsplit=1)
        if len(parts) != 2:
            raise OLMo3ImportError(
                f"malformed SHA256SUMS entry at line {line_number}"
            )
        digest, filename = parts
        filename = filename.strip()
        if filename.startswith("*"):
            filename = filename[1:]
        if (
            not re.fullmatch(r"[0-9a-fA-F]{64}", digest)
            or not filename
            or "\\" in filename
        ):
            raise OLMo3ImportError(
                f"invalid SHA256SUMS entry at line {line_number}"
            )
        relative = PurePosixPath(filename)
        if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
            raise OLMo3ImportError(
                f"unsafe path in SHA256SUMS entry at line {line_number}: {filename}"
            )
        if filename in verified:
            raise OLMo3ImportError(f"duplicate SHA256SUMS path: {filename}")
        candidate = (root / relative.as_posix()).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError as exc:
            raise OLMo3ImportError(
                f"SHA256SUMS path escapes checkpoint directory: {filename}"
            ) from exc
        if not candidate.is_file():
            raise OLMo3ImportError(f"SHA256SUMS file is missing: {filename}")
        expected = digest.lower()
        actual = actual_hashes.get(filename)
        if actual is None or actual != expected:
            raise OLMo3ImportError(
                f"SHA256SUMS mismatch for {filename}: expected {expected}, found {actual}"
            )
        verified[filename] = expected

    if not verified:
        raise OLMo3ImportError("upstream SHA256SUMS contains no file entries")
    if required:
        required_files = {"config.json", "model.safetensors", "tokenizer.json"}
        missing = sorted(required_files - set(verified))
        if missing:
            raise OLMo3ImportError(
                "upstream SHA256SUMS does not cover required checkpoint files: "
                + ", ".join(missing)
            )
    return verified


_DTYPE_BYTES = {
    "BOOL": 1, "U8": 1, "I8": 1, "F8_E4M3": 1, "F8_E5M2": 1,
    "F16": 2, "BF16": 2, "I16": 2, "U16": 2,
    "F32": 4, "I32": 4, "U32": 4, "F64": 8, "I64": 8, "U64": 8,
}


class OLMo3ImportError(RuntimeError):
    """Raised when a checkpoint is incompatible, incomplete or malformed."""


def _layer_index(name: str) -> int | None:
    match = _LAYER_RE.search(name)
    return int(match.group(1)) if match else None


def _safe_shard_path(root: Path, relative_name: str) -> Path:
    candidate = (root / relative_name).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise OLMo3ImportError(f"shard path escapes checkpoint directory: {relative_name}") from exc
    if not candidate.is_file():
        raise OLMo3ImportError(f"checkpoint shard is missing: {relative_name}")
    return candidate


def _read_header(path: Path) -> tuple[dict[str, dict], int, int]:
    """Read and validate the Safetensors header without loading tensor payloads."""
    file_size = path.stat().st_size
    with path.open("rb") as handle:
        prefix = handle.read(8)
        if len(prefix) != 8:
            raise OLMo3ImportError(f"truncated Safetensors header: {path.name}")
        header_size = int.from_bytes(prefix, "little", signed=False)
        if header_size < 2 or header_size > min(file_size - 8, 100 * 1024 * 1024):
            raise OLMo3ImportError(f"invalid Safetensors header length in {path.name}")
        raw_header = handle.read(header_size)
        if len(raw_header) != header_size:
            raise OLMo3ImportError(f"truncated Safetensors header JSON: {path.name}")

    def no_duplicate_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise OLMo3ImportError(f"duplicate Safetensors header key: {key}")
            result[key] = value
        return result

    try:
        header = json.loads(raw_header.decode("utf-8"), object_pairs_hook=no_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OLMo3ImportError(f"invalid Safetensors header JSON in {path.name}: {exc}") from exc
    if not isinstance(header, dict):
        raise OLMo3ImportError(f"Safetensors header must be an object: {path.name}")

    data_start = 8 + header_size
    data_size = file_size - data_start
    tensors = {key: value for key, value in header.items() if key != "__metadata__"}
    if not tensors:
        raise OLMo3ImportError(f"no tensors found in Safetensors shard: {path.name}")

    ranges = []
    for name, spec in tensors.items():
        if not isinstance(spec, dict):
            raise OLMo3ImportError(f"invalid tensor metadata for {name}")
        dtype = spec.get("dtype")
        shape = spec.get("shape")
        offsets = spec.get("data_offsets")
        if dtype not in _DTYPE_BYTES or not isinstance(shape, list) or not isinstance(offsets, list) or len(offsets) != 2:
            raise OLMo3ImportError(f"unsupported or malformed tensor metadata for {name}")
        if any(not isinstance(dim, int) or dim < 0 for dim in shape):
            raise OLMo3ImportError(f"invalid tensor shape for {name}")
        start, end = offsets
        if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end < start or end > data_size:
            raise OLMo3ImportError(f"invalid data offsets for tensor {name}")
        expected = math.prod(shape) * _DTYPE_BYTES[dtype]
        if end - start != expected:
            raise OLMo3ImportError(
                f"tensor byte length mismatch for {name}: header={end - start}, expected={expected}"
            )
        ranges.append((start, end, name))

    ranges.sort()
    previous_end = 0
    for start, end, name in ranges:
        if start < previous_end:
            raise OLMo3ImportError(f"overlapping Safetensors data range at tensor {name}")
        previous_end = end
    if previous_end != data_size:
        raise OLMo3ImportError(f"unreferenced or truncated data region in {path.name}")
    return tensors, data_start, file_size


def _tensor_byte_stream(path: Path, data_start: int, offsets: list[int], target_bytes: int) -> Iterator[bytes]:
    start, end = offsets
    with path.open("rb") as handle:
        handle.seek(data_start + start)
        remaining = end - start
        while remaining:
            part = handle.read(min(target_bytes, remaining))
            if not part:
                raise OLMo3ImportError(f"unexpected EOF while streaming tensor from {path.name}")
            remaining -= len(part)
            yield part


def _checkpoint_layout(source_dir: Path) -> tuple[dict[str, str], list[Path]]:
    index_path = source_dir / "model.safetensors.index.json"
    if index_path.exists():
        try:
            index = json.loads(index_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OLMo3ImportError(f"invalid model.safetensors.index.json: {exc}") from exc
        weight_map = index.get("weight_map") if isinstance(index, dict) else None
        if not isinstance(weight_map, dict) or not weight_map:
            raise OLMo3ImportError("invalid model.safetensors.index.json: weight_map is empty")
        if any(not isinstance(k, str) or not isinstance(v, str) for k, v in weight_map.items()):
            raise OLMo3ImportError("invalid tensor name or shard path in weight_map")
        shard_names = sorted(set(weight_map.values()))
        shards = [_safe_shard_path(source_dir, name) for name in shard_names]
        return dict(weight_map), shards

    files = sorted(source_dir.glob("*.safetensors"))
    if len(files) != 1:
        raise OLMo3ImportError(
            "expected one model.safetensors or model.safetensors.index.json with shards"
        )
    return {}, files


def import_olmo3_stage4_sft(
    store: SQLiteModelStore,
    source_dir: str | Path,
    *,
    model_id: str = MODEL_ID,
    upstream_revision: str,
    license_id: str | None = None,
    read_bytes: int = 4 * 1024 * 1024,
    replace: bool = False,
    require_complete: bool = True,
) -> dict[str, Any]:
    """Import a pinned local OLMo 3 1B Stage 4 Instruct SFT snapshot."""
    if not _REVISION_RE.fullmatch(upstream_revision):
        raise ValueError("upstream_revision must be an immutable 40-character HF commit SHA")
    if read_bytes < 1:
        raise ValueError("read_bytes must be positive")
    if not isinstance(replace, bool) or not isinstance(require_complete, bool):
        raise TypeError("replace and require_complete must be boolean values")
    try:
        store.model_info(model_id)
    except KeyError:
        canonical_exists = False
    else:
        canonical_exists = True
    if canonical_exists and not replace:
        raise OLMo3ImportError(
            f"model already exists in SQLite: {model_id}; pass replace=True to replace it"
        )

    root = Path(source_dir).resolve()
    config_path = root / "config.json"
    if not config_path.is_file():
        raise OLMo3ImportError("config.json is missing from the checkpoint directory")
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OLMo3ImportError(f"invalid config.json: {exc}") from exc
    if not isinstance(config, dict):
        raise OLMo3ImportError("config.json must contain a JSON object")
    if "Olmo3ForCausalLM" not in config.get("architectures", []):
        raise OLMo3ImportError("checkpoint architecture must be Olmo3ForCausalLM")
    if config.get("model_type") != "olmo3":
        raise OLMo3ImportError("expected model_type=olmo3; refusing legacy OLMo checkpoints")
    if (
        config.get("num_hidden_layers") != 16
        or config.get("hidden_size") != 2048
        or config.get("intermediate_size") != 8192
        or config.get("num_attention_heads") != 16
        or config.get("num_key_value_heads") != 16
    ):
        raise OLMo3ImportError("checkpoint dimensions do not match the selected OLMo 3 1B profile")
    if config.get("sliding_window") != 4096:
        raise OLMo3ImportError("checkpoint sliding_window does not match the selected OLMo 3 profile")
    expected_layer_types = [
        kind for _ in range(4)
        for kind in ("sliding_attention", "sliding_attention", "sliding_attention", "full_attention")
    ]
    if config.get("layer_types") != expected_layer_types:
        raise OLMo3ImportError("checkpoint layer_types must use the OLMo 3 3:1 sliding/full attention schedule")
    rope = config.get("rope_scaling")
    rope_factor = rope.get("factor") if isinstance(rope, dict) else None
    rope_theta = config.get("rope_theta")
    if (
        not isinstance(rope, dict)
        or rope.get("rope_type", rope.get("type")) != "yarn"
        or not isinstance(rope_factor, (int, float))
        or rope_factor != 8.0
        or not isinstance(rope_theta, (int, float))
        or rope_theta != 500000.0
    ):
        raise OLMo3ImportError("checkpoint RoPE/YaRN configuration does not match the OLMo 3 Stage 4 profile")
    if config.get("qk_norm") is not True or config.get("qk_norm_mode") != "full_projection":
        raise OLMo3ImportError("checkpoint Q/K normalization configuration is not supported by this profile")
    norm_epsilon = config.get("rms_norm_eps")
    if not isinstance(norm_epsilon, (int, float)) or abs(norm_epsilon - 1e-6) > 1e-12:
        raise OLMo3ImportError("checkpoint RMSNorm epsilon does not match the OLMo 3 Stage 4 profile")

    weight_map, shard_paths = _checkpoint_layout(root)
    shard_metadata = {}
    seen_names = set()
    for shard in shard_paths:
        metadata, data_start, _ = _read_header(shard)
        relative = shard.relative_to(root).as_posix()
        shard_metadata[relative] = (metadata, data_start)
        for name in metadata:
            if name in seen_names:
                raise OLMo3ImportError(f"duplicate tensor across Safetensors shards: {name}")
            seen_names.add(name)
    if weight_map:
        if set(weight_map) != seen_names:
            missing = sorted(set(weight_map) - seen_names)
            unexpected = sorted(seen_names - set(weight_map))
            raise OLMo3ImportError(
                f"Safetensors index/header mismatch; missing={missing[:5]}, unexpected={unexpected[:5]}"
            )
        for name, shard_name in weight_map.items():
            if name not in shard_metadata.get(shard_name, ({}, 0))[0]:
                raise OLMo3ImportError(f"weight_map points tensor {name} to the wrong shard")

    # The published baseline includes per-tensor SHA256 values. Verify the
    # imported payloads against this independent manifest, not only the shard.
    expected_tensor_sha256 = None
    conversion_manifest_path = root / "conversion_manifest.json"
    if conversion_manifest_path.is_file():
        try:
            conversion_manifest = json.loads(conversion_manifest_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OLMo3ImportError(f"invalid conversion_manifest.json: {exc}") from exc
        if not isinstance(conversion_manifest, dict):
            raise OLMo3ImportError("conversion_manifest.json must contain a JSON object")
        target = conversion_manifest.get("target")
        expected_tensor_sha256 = target.get("tensor_sha256") if isinstance(target, dict) else None
        actual_parameter_count = sum(
            math.prod(spec["shape"])
            for metadata, _data_start in shard_metadata.values()
            for spec in metadata.values()
        )
        if (
            conversion_manifest.get("schema") != "olmo3.base.hf_export/v1"
            or not isinstance(target, dict)
            or target.get("format") != "huggingface_olmo3_safetensors"
            or target.get("tensor_count") != len(seen_names)
            or target.get("parameter_count") != actual_parameter_count
            or target.get("padded_vocab_size") != config.get("padded_vocab_size")
            or not isinstance(expected_tensor_sha256, dict)
            or set(expected_tensor_sha256) != seen_names
            or any(spec["dtype"] != "BF16" for metadata, _start in shard_metadata.values() for spec in metadata.values())
        ):
            raise OLMo3ImportError(
                "conversion_manifest.json tensor inventory, dtype or parameter count does not match the Safetensors checkpoint"
            )
        if any(
            not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            for digest in expected_tensor_sha256.values()
        ):
            raise OLMo3ImportError("conversion_manifest.json contains an invalid tensor SHA256")

    source_files, asset_paths = _source_inventory(root, shard_paths, read_bytes)
    if not source_files:
        raise OLMo3ImportError("checkpoint snapshot contains no source files")
    source_checksums = _verify_source_sha256sums(
        root, source_files, required=require_complete,
    )
    staging_model_id = f"{model_id}.__import_staging__.{uuid.uuid4().hex}"
    store.register_model(
        staging_model_id,
        upstream_name=MODEL_REPO,
        upstream_revision=upstream_revision,
        license=license_id,
        manifest={
            "format": "safetensors",
            "architecture": "Olmo3ForCausalLM",
            "model_type": "olmo3",
            "variant": "OLMo 3 1B Baseline — Stage 4 Instruct SFT",
            "parameter_scale": "1B",
            "weight_dtype": "BF16",
            "num_hidden_layers": config.get("num_hidden_layers"),
            "hidden_size": config.get("hidden_size"),
            "num_attention_heads": config.get("num_attention_heads"),
            "max_position_embeddings": config.get("max_position_embeddings"),
            "sliding_window": config.get("sliding_window"),
            "source_directory": root.name,
            "importer": "sifo.olmo3_stage4_sft",
        },
    )

    asset_count = 0
    asset_manifest = []
    for filename, path, asset_size, asset_sha256 in asset_paths:
        def asset_stream(asset_path: Path = path) -> Iterator[bytes]:
            with asset_path.open("rb") as handle:
                while True:
                    part = handle.read(read_bytes)
                    if not part:
                        break
                    yield part

        stored = store.put_tensor_stream(
            staging_model_id, f"__asset__/{filename}", asset_stream(),
            dtype="BYTES", shape=(asset_size,), layer_index=None,
            compression=True, compression_codec="zstd",
        )
        if stored["sha256"] != asset_sha256:
            raise OLMo3ImportError(f"asset changed while importing: {filename}")
        asset_manifest.append({
            "path": filename, "size_bytes": asset_size, "sha256": asset_sha256,
        })
        asset_count += 1

    tensor_count = 0
    total_bytes = 0
    for shard in shard_paths:
        relative = shard.relative_to(root).as_posix()
        metadata, data_start = shard_metadata[relative]
        for name in sorted(metadata):
            spec = metadata[name]
            dtype = spec["dtype"]
            shape = tuple(spec["shape"])
            result = store.put_tensor_stream(
                staging_model_id, name,
                _tensor_byte_stream(shard, data_start, spec["data_offsets"], read_bytes),
                dtype=dtype, shape=shape, layer_index=_layer_index(name),
                compression=True, compression_codec="zstd",
            )
            if expected_tensor_sha256 is not None and result["sha256"] != expected_tensor_sha256[name]:
                raise OLMo3ImportError(f"tensor SHA256 does not match conversion_manifest.json: {name}")
            tensor_count += 1
            total_bytes += int(result["byte_length"])

    if tensor_count == 0:
        raise OLMo3ImportError("checkpoint contains no tensors")
    # Re-hash every weight shard after streaming its tensors so the source cannot
    # change between the initial inventory and the completed SQLite import.
    for source_file in source_files:
        if source_file["role"] != "weight_shard":
            continue
        shard = _safe_shard_path(root, source_file["path"])
        if _sha256_file(shard, read_bytes) != source_file["sha256"]:
            raise OLMo3ImportError(
                f"weight shard changed during import: {source_file['path']}"
            )
    staged_info = store.model_info(staging_model_id)
    manifest = staged_info["manifest"]
    manifest.update({
        "source_files": source_files,
        "asset_files": asset_manifest,
        "source_file_count": len(source_files),
        "source_bytes": sum(item["size_bytes"] for item in source_files),
        "tensor_count": tensor_count,
        "asset_count": asset_count,
        "weight_bytes": total_bytes,
        "integrity_manifest_version": 1,
        "verified_upstream_sha256sum_count": len(source_checksums),
    })
    store.register_model(
        staging_model_id, upstream_name=MODEL_REPO,
        upstream_revision=upstream_revision, license=license_id, manifest=manifest,
    )

    verification: dict[str, Any] = {
        "complete": False,
        "native_parameter_contract": False,
    }
    if require_complete:
        # Validate before promotion so a partial or incompatible import can
        # never replace an existing canonical checkpoint.
        from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint

        staged_checkpoint = SQLiteOLMo3Checkpoint(store, staging_model_id)
        integrity = staged_checkpoint.verify_integrity(require_all_layers=True)
        staged_model = SQLiteNativeOLMo3Model(staged_checkpoint)
        staged_model.close()
        verification = {
            "complete": True,
            "integrity": integrity,
            "native_parameter_contract": True,
        }

    store.promote_model(staging_model_id, model_id, replace=replace)
    return {
        "model_id": model_id,
        "verification": verification,
        "model": MODEL_REPO,
        "tensor_count": tensor_count,
        "asset_count": asset_count,
        "weight_bytes": total_bytes,
        "source_file_count": len(source_files),
        "source_bytes": manifest["source_bytes"],
        "verified_upstream_sha256sum_count": len(source_checksums),
        "revision": upstream_revision,
    }
