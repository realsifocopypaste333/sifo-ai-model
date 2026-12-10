"""Import the selected OLMo 3 1B Stage 4 Instruct Safetensors checkpoint.

This importer is deliberately separate from the legacy hf_olmo importer.
It validates the OLMo 3 architecture, streams tensor slices into SQLite,
and preserves tokenizer/config/chat-template assets and provenance.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Iterator

from sifo.storage.model_store import SQLiteModelStore

MODEL_REPO = "ArchSpace-Collection/OLMo3-1B-stage4-instruct"
MODEL_ID = "olmo3-1b-stage4-instruct"
_REVISION_RE = re.compile(r"^[0-9a-f]{40}$")
_LAYER_RE = re.compile(r"(?:layers|blocks)\.(\d+)\.")
_ASSET_NAMES = (
    "config.json", "generation_config.json", "tokenizer.json",
    "tokenizer_config.json", "special_tokens_map.json", "chat_template.jinja",
    "vocab.json", "merges.txt", "added_tokens.json",
)
_DTYPE_BYTES = {
    "BOOL": 1, "U8": 1, "I8": 1, "F16": 2, "BF16": 2, "I16": 2,
    "F32": 4, "I32": 4, "F64": 8, "I64": 8,
}


class OLMo3ImportError(RuntimeError):
    """Raised when a checkpoint is incompatible, incomplete or malformed."""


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
        raise OLMo3ImportError(f"unsupported Safetensors dtype {dtype!r} in {tensor_name}")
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
            raise OLMo3ImportError("invalid model.safetensors.index.json: weight_map is empty")
        shards = sorted({source_dir / str(name) for name in weight_map.values()})
        missing = [str(path) for path in shards if not path.is_file()]
        if missing:
            raise OLMo3ImportError(f"checkpoint shard(s) missing: {', '.join(missing)}")
        return {str(k): str(v) for k, v in weight_map.items()}, shards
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
) -> dict[str, int | str]:
    """Import a pinned local OLMo 3 1B Stage 4 Instruct SFT snapshot."""
    if not _REVISION_RE.fullmatch(upstream_revision):
        raise ValueError("upstream_revision must be an immutable 40-character commit SHA")
    if read_bytes < 1:
        raise ValueError("read_bytes must be positive")

    root = Path(source_dir)
    config_path = root / "config.json"
    if not config_path.is_file():
        raise OLMo3ImportError("config.json is missing from the checkpoint directory")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if "Olmo3ForCausalLM" not in config.get("architectures", []):
        raise OLMo3ImportError("checkpoint architecture must be Olmo3ForCausalLM")
    if config.get("model_type") != "olmo3":
        raise OLMo3ImportError("expected model_type=olmo3; refusing legacy OLMo checkpoints")

    weight_map, shard_paths = _checkpoint_layout(root)
    store.register_model(
        model_id,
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
        raise OLMo3ImportError(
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
        raise OLMo3ImportError("checkpoint contains no tensors")
    return {
        "model_id": model_id,
        "model": MODEL_REPO,
        "tensor_count": tensor_count,
        "asset_count": asset_count,
        "weight_bytes": total_bytes,
        "revision": upstream_revision,
    }
