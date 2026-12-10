"""Import pretrained OLMo-1B Safetensors checkpoints into SQLite incrementally.

Reads bounded axis-0 slices through the Safetensors slice API and streams
their bytes to SQLite. Each tensor is committed independently, allowing a
rerun after interruption without restarting completed tensor imports.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Iterator

from sifo.storage.model_store import SQLiteModelStore

_REVISION_RE = re.compile(r"^[0-9a-f]{40}$")
_LAYER_RE = re.compile(r"(?:layers|blocks)\.(\d+)\.")
_ASSET_NAMES = (
    "config.json", "tokenizer.json", "tokenizer_config.json",
    "special_tokens_map.json", "vocab.json", "merges.txt", "added_tokens.json",
)
_DTYPE_BYTES = {
    "BOOL": 1, "U8": 1, "I8": 1, "F16": 2, "BF16": 2, "I16": 2,
    "F32": 4, "I32": 4, "F64": 8, "I64": 8,
}


class OLMoImportError(RuntimeError):
    """Raised when a checkpoint is incompatible or incomplete."""


def _layer_index(name: str) -> int | None:
    match = _LAYER_RE.search(name)
    return int(match.group(1)) if match else None


def _tensor_byte_stream(safe_file, tensor_name: str, target_bytes: int) -> Iterator[bytes]:
    tensor_slice = safe_file.get_slice(tensor_name)
    shape = tuple(int(dim) for dim in tensor_slice.get_shape())
    dtype = tensor_slice.get_dtype()
    if not shape:
        yield safe_file.get_tensor(tensor_name).tobytes(order="C")
        return
    item_size = _DTYPE_BYTES.get(dtype)
    if item_size is None:
        raise OLMoImportError(f"unsupported Safetensors dtype {dtype!r} in {tensor_name}")
    row_bytes = item_size * math.prod(shape[1:])
    rows_per_read = max(1, target_bytes // max(1, row_bytes))
    for start in range(0, shape[0], rows_per_read):
        end = min(shape[0], start + rows_per_read)
        yield tensor_slice[start:end].tobytes(order="C")


def _checkpoint_layout(source_dir: Path) -> tuple[dict[str, str], list[Path]]:
    index_path = source_dir / "model.safetensors.index.json"
    if index_path.exists():
        index = json.loads(index_path.read_text(encoding="utf-8"))
        weight_map = index.get("weight_map")
        if not isinstance(weight_map, dict) or not weight_map:
            raise OLMoImportError("invalid model.safetensors.index.json: weight_map is empty")
        shards = sorted({source_dir / str(name) for name in weight_map.values()})
        missing = [str(path) for path in shards if not path.is_file()]
        if missing:
            raise OLMoImportError(f"checkpoint shard(s) missing: {', '.join(missing)}")
        return {str(k): str(v) for k, v in weight_map.items()}, shards
    files = sorted(source_dir.glob("*.safetensors"))
    if len(files) != 1:
        raise OLMoImportError(
            "expected one model.safetensors or model.safetensors.index.json with shards"
        )
    return {}, files


def import_olmo1b_safetensors(
    store: SQLiteModelStore,
    source_dir: str | Path,
    *,
    model_id: str = "olmo-1b",
    upstream_revision: str,
    license_id: str = "Apache-2.0",
    read_bytes: int = 4 * 1024 * 1024,
) -> dict[str, int | str]:
    """Import a locally downloaded, immutable OLMo-1B HF snapshot."""
    if not _REVISION_RE.fullmatch(upstream_revision):
        raise ValueError("upstream_revision must be an immutable 40-character commit SHA")
    if read_bytes < 1:
        raise ValueError("read_bytes must be positive")
    root = Path(source_dir)
    config_path = root / "config.json"
    if not config_path.is_file():
        raise OLMoImportError("config.json is missing from the checkpoint directory")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if "OLMoForCausalLM" not in config.get("architectures", []):
        raise OLMoImportError("checkpoint architecture is not OLMoForCausalLM")
    if config.get("model_type") != "hf_olmo":
        raise OLMoImportError("expected the original allenai/OLMo-1B hf_olmo checkpoint")

    weight_map, shard_paths = _checkpoint_layout(root)
    store.register_model(
        model_id,
        upstream_name="allenai/OLMo-1B",
        upstream_revision=upstream_revision,
        license=license_id,
        manifest={
            "format": "safetensors",
            "architecture": config["architectures"][0],
            "model_type": config["model_type"],
            "n_layers": config.get("n_layers"),
            "d_model": config.get("d_model"),
            "n_heads": config.get("n_heads"),
            "max_sequence_length": config.get("max_sequence_length"),
            "source_directory": root.name,
            "importer": "sifo.olmo_safetensors",
        },
    )

    asset_count = 0
    for filename in _ASSET_NAMES:
        path = root / filename
        if path.is_file():
            asset_size = path.stat().st_size
            def asset_stream(asset_path: Path = path) -> Iterator[bytes]:
                with asset_path.open("rb") as handle:
                    while True:
                        part = handle.read(read_bytes)
                        if not part:
                            break
                        yield part
            store.put_tensor_stream(
                model_id, f"__asset__/{filename}", asset_stream(),
                dtype="BYTES", shape=(asset_size,), layer_index=None,
                compression=True, compression_codec="zstd",
            )
            asset_count += 1

    try:
        from safetensors import safe_open
    except ImportError as exc:
        raise OLMoImportError(
            "Safetensors is required; install the optional dependency 'safetensors'"
        ) from exc

    tensor_count = 0
    total_bytes = 0
    for shard in shard_paths:
        with safe_open(str(shard), framework="np", device="cpu") as safe_file:
            names = (
                [name for name, shard_name in weight_map.items()
                 if Path(shard_name).as_posix() == shard.relative_to(root).as_posix()]
                if weight_map else list(safe_file.keys())
            )
            for name in sorted(names):
                info = safe_file.get_slice(name)
                shape = tuple(int(dim) for dim in info.get_shape())
                dtype = info.get_dtype()
                result = store.put_tensor_stream(
                    model_id, name,
                    _tensor_byte_stream(safe_file, name, read_bytes),
                    dtype=dtype, shape=shape, layer_index=_layer_index(name),
                    compression=True, compression_codec="zstd",
                )
                tensor_count += 1
                total_bytes += int(result["byte_length"])
    if tensor_count == 0:
        raise OLMoImportError("checkpoint contains no tensors")
    return {
        "model_id": model_id, "tensor_count": tensor_count,
        "asset_count": asset_count, "weight_bytes": total_bytes,
        "revision": upstream_revision,
    }
