"""OLMo 3 SQLite-native model contract and out-of-core tensor access.

Small normalization vectors use a byte-bounded LRU. Large projection matrices
are read from SQLite in bounded row tiles and never materialized as whole
arrays during token execution.
"""
from __future__ import annotations

from collections import OrderedDict
import os
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable, Iterable, Mapping

import numpy as np


_MIB = 1024 * 1024


def _recommended_cache_budgets() -> tuple[int, int]:
    """Bound small vector staging; keep dense weights solely in SQLite."""
    try:
        from sifo.runtime.adaptive import read_linux_ram
        _, available = read_linux_ram()
    except Exception:
        available = 0
    if available <= 0:
        return 8 * _MIB, 0
    tensor_cache = min(32 * _MIB, max(1 * _MIB, available // 96))
    # Dense weights are not copied into a second host cache or sidecar file.
    # Vulkan VRAM residency is managed independently by the compute backend.
    return tensor_cache, 0


class NativeRuntimeError(RuntimeError):
    """The SQLite checkpoint cannot be used by the native OLMo 3 runtime."""


@dataclass(frozen=True)
class OLMo3Profile:
    layers: int
    hidden_size: int
    intermediate_size: int
    attention_heads: int
    kv_heads: int
    head_dim: int
    sliding_window: int
    max_context: int
    rms_norm_eps: float
    layer_types: tuple[str, ...]

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> "OLMo3Profile":
        if config.get("model_type") != "olmo3":
            raise NativeRuntimeError("native runtime accepts only model_type=olmo3")
        if "Olmo3ForCausalLM" not in config.get("architectures", []):
            raise NativeRuntimeError("checkpoint architecture must be Olmo3ForCausalLM")
        required = (
            "num_hidden_layers", "hidden_size", "intermediate_size",
            "num_attention_heads", "num_key_value_heads", "sliding_window",
        )
        missing = [key for key in required if config.get(key) is None]
        if missing:
            raise NativeRuntimeError(f"OLMo 3 config is missing fields: {', '.join(missing)}")
        layers = int(config["num_hidden_layers"])
        hidden = int(config["hidden_size"])
        heads = int(config["num_attention_heads"])
        kv_heads = int(config["num_key_value_heads"])
        head_dim = int(config.get("head_dim") or hidden // heads)
        max_context = int(config.get("max_position_embeddings") or config.get("max_sequence_length") or 0)
        eps = float(config.get("rms_norm_eps", 0.0))
        layer_types = tuple(config.get("layer_types") or ())
        if min(layers, hidden, int(config["intermediate_size"]), heads, kv_heads,
               head_dim, int(config["sliding_window"]), max_context) <= 0:
            raise NativeRuntimeError("OLMo 3 dimensions and context limits must be positive")
        if hidden != heads * head_dim or heads % kv_heads:
            raise NativeRuntimeError("inconsistent OLMo 3 attention dimensions")
        if len(layer_types) != layers:
            raise NativeRuntimeError("layer_types must describe every transformer layer")
        expected = tuple(
            "full_attention" if (index + 1) % 4 == 0 else "sliding_attention"
            for index in range(layers)
        )
        if layer_types != expected:
            raise NativeRuntimeError("unsupported OLMo 3 attention schedule; expected 3:1 SWA/full")
        if eps <= 0:
            raise NativeRuntimeError("rms_norm_eps must be positive")
        if config.get("qk_norm") is not True:
            raise NativeRuntimeError("native profile requires the checkpoint's Q/K RMS normalization")
        return cls(
            layers=layers,
            hidden_size=hidden,
            intermediate_size=int(config["intermediate_size"]),
            attention_heads=heads,
            kv_heads=kv_heads,
            head_dim=head_dim,
            sliding_window=int(config["sliding_window"]),
            max_context=max_context,
            rms_norm_eps=eps,
            layer_types=layer_types,
        )


def expected_tensor_names(profile: OLMo3Profile, *, attention_bias: bool = False,
                          tie_word_embeddings: bool = False) -> set[str]:
    """Return parameter names defined by the official OLMo3 Transformers graph."""
    names = {"model.embed_tokens.weight", "model.norm.weight"}
    if not tie_word_embeddings:
        names.add("lm_head.weight")
    for index in range(profile.layers):
        prefix = f"model.layers.{index}."
        names.update({
            prefix + "self_attn.q_proj.weight",
            prefix + "self_attn.k_proj.weight",
            prefix + "self_attn.v_proj.weight",
            prefix + "self_attn.o_proj.weight",
            prefix + "self_attn.q_norm.weight",
            prefix + "self_attn.k_norm.weight",
            prefix + "post_attention_layernorm.weight",
            prefix + "post_feedforward_layernorm.weight",
            prefix + "mlp.gate_proj.weight",
            prefix + "mlp.up_proj.weight",
            prefix + "mlp.down_proj.weight",
        })
        if attention_bias:
            names.update(prefix + f"self_attn.{name}.bias"
                         for name in ("q_proj", "k_proj", "v_proj", "o_proj"))
    return names


def expected_tensor_shapes(
    profile: OLMo3Profile,
    vocab_size: int,
    *,
    attention_bias: bool = False,
    tie_word_embeddings: bool = False,
) -> dict[str, tuple[int, ...]]:
    """Return exact tensor shapes for the selected OLMo 3 architecture."""
    if vocab_size < 1:
        raise NativeRuntimeError("OLMo 3 vocabulary size must be positive")
    hidden = profile.hidden_size
    intermediate = profile.intermediate_size
    attention_width = profile.attention_heads * profile.head_dim
    kv_width = profile.kv_heads * profile.head_dim
    shapes: dict[str, tuple[int, ...]] = {
        "model.embed_tokens.weight": (vocab_size, hidden),
        "model.norm.weight": (hidden,),
    }
    if not tie_word_embeddings:
        shapes["lm_head.weight"] = (vocab_size, hidden)
    for index in range(profile.layers):
        prefix = f"model.layers.{index}."
        shapes.update({
            prefix + "self_attn.q_proj.weight": (attention_width, hidden),
            prefix + "self_attn.k_proj.weight": (kv_width, hidden),
            prefix + "self_attn.v_proj.weight": (kv_width, hidden),
            prefix + "self_attn.o_proj.weight": (hidden, attention_width),
            prefix + "self_attn.q_norm.weight": (attention_width,),
            prefix + "self_attn.k_norm.weight": (kv_width,),
            prefix + "post_attention_layernorm.weight": (hidden,),
            prefix + "post_feedforward_layernorm.weight": (hidden,),
            prefix + "mlp.gate_proj.weight": (intermediate, hidden),
            prefix + "mlp.up_proj.weight": (intermediate, hidden),
            prefix + "mlp.down_proj.weight": (hidden, intermediate),
        })
        if attention_bias:
            shapes.update({
                prefix + "self_attn.q_proj.bias": (attention_width,),
                prefix + "self_attn.k_proj.bias": (kv_width,),
                prefix + "self_attn.v_proj.bias": (kv_width,),
                prefix + "self_attn.o_proj.bias": (hidden,),
            })
    return shapes


class SQLiteTensorStager:
    """Byte-bounded LRU for decoded tensors; never eagerly loads the full model."""

    def __init__(self, checkpoint: Any, *, max_bytes: int = 128 * 1024 * 1024,
                 output_dtype: str = "float32"):
        if max_bytes < 0:
            raise ValueError("max_bytes cannot be negative")
        if output_dtype not in {"float16", "float32"}:
            raise ValueError("output_dtype must be float16 or float32")
        self.checkpoint = checkpoint
        self.max_bytes = int(max_bytes)
        self.output_dtype = output_dtype
        self._cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._bytes = 0
        self.loads = 0
        self.evictions = 0

    @property
    def cached_bytes(self) -> int:
        return self._bytes

    def get(self, tensor_name: str) -> np.ndarray:
        cached = self._cache.pop(tensor_name, None)
        if cached is not None:
            self._cache[tensor_name] = cached
            return cached
        array = self.checkpoint.tensor_array(tensor_name, output_dtype=self.output_dtype)
        if not isinstance(array, np.ndarray):
            raise NativeRuntimeError(f"checkpoint returned a non-array tensor: {tensor_name}")
        self.loads += 1
        size = int(array.nbytes)
        if size <= self.max_bytes:
            while self._cache and self._bytes + size > self.max_bytes:
                _, evicted = self._cache.popitem(last=False)
                self._bytes -= int(evicted.nbytes)
                self.evictions += 1
            self._cache[tensor_name] = array
            self._bytes += size
        return array

    def get_layer(self, layer_index: int) -> dict[str, np.ndarray]:
        tensors = self.checkpoint.layer_tensors(layer_index)
        result = {}
        for item in tensors:
            name = item["tensor_name"]
            result[name] = self.get(name)
        return result

    def clear(self) -> None:
        self._cache.clear()
        self._bytes = 0


class SQLiteNativeOLMo3Model:
    """Validated OLMo 3 checkpoint facade for native CPU/Vulkan graph operators."""

    def __init__(
        self,
        checkpoint: Any,
        *,
        tensor_cache_bytes: int | None = None,
        projection_cache_bytes: int | None = None,
        projection_tile_bytes: int = 8 * _MIB,
    ):
        if projection_tile_bytes < 1:
            raise ValueError("projection_tile_bytes must be positive")
        recommended_tensor_cache, recommended_projection_cache = _recommended_cache_budgets()
        if tensor_cache_bytes is None:
            tensor_cache_bytes = recommended_tensor_cache
        if projection_cache_bytes is None:
            projection_cache_bytes = recommended_projection_cache
        if tensor_cache_bytes < 0 or projection_cache_bytes < 0:
            raise ValueError("tensor and projection cache budgets cannot be negative")

        self.checkpoint = checkpoint
        self.profile = OLMo3Profile.from_config(checkpoint.config)
        self.stager = SQLiteTensorStager(
            checkpoint, max_bytes=tensor_cache_bytes, output_dtype="float32"
        )
        self.projection_tile_bytes = int(projection_tile_bytes)
        self.projection_cache_limit = 0
        self.projection_tile_dtype = (
            "bfloat16" if getattr(checkpoint, "supports_bfloat16_tiles", False)
            else "float32"
        )
        self.projection_source_itemsize = 2 if self.projection_tile_dtype == "bfloat16" else 4
        self._projection_cache: OrderedDict[tuple[str, int, int], np.ndarray] = OrderedDict()
        self._projection_cache_bytes = 0
        self.projection_cache_hits = 0
        self.projection_cache_misses = 0
        self.projection_cache_evictions = 0
        tensor_rows = {
            item["tensor_name"]: item
            for item in checkpoint.store.list_tensors(checkpoint.model_id)
            if not item["tensor_name"].startswith("__asset__/")
        }
        self.tensor_names = set(tensor_rows)
        prime_tensor_info = getattr(checkpoint, "prime_tensor_info_cache", None)
        if callable(prime_tensor_info):
            prime_tensor_info(tensor_rows.values())
        # Cache tensor shapes from the validated inventory: avoid a SQLite
        # metadata query on every projection call during autoregressive decode.
        self._tensor_shapes = {
            name: tuple(int(value) for value in item["shape"])
            for name, item in tensor_rows.items()
        }
        attention_bias = bool(checkpoint.config.get("attention_bias", False))
        # Layer tensor inventory is immutable for this checkpoint. Build the
        # small per-layer metadata index once instead of querying SQLite on
        # every generated token.
        selected_suffixes = (
            "self_attn.q_norm.weight",
            "self_attn.k_norm.weight",
            "post_attention_layernorm.weight",
            "post_feedforward_layernorm.weight",
        )
        self._layer_parameter_names = {}
        for index in range(self.profile.layers):
            prefix = f"model.layers.{index}."
            self._layer_parameter_names[index] = tuple(sorted(
                name for name in tensor_rows
                if name.startswith(prefix)
                and (
                    name.removeprefix(prefix) in selected_suffixes
                    or (
                        attention_bias
                        and name.startswith(prefix + "self_attn.")
                        and name.endswith(".bias")
                    )
                )
            ))
        tie_word_embeddings = bool(checkpoint.config.get("tie_word_embeddings", False))
        vocab_size = int(
            checkpoint.config.get("true_vocab_size")
            or checkpoint.config.get("vocab_size")
            or 0
        )
        expected_shapes = expected_tensor_shapes(
            self.profile,
            vocab_size,
            attention_bias=attention_bias,
            tie_word_embeddings=tie_word_embeddings,
        )
        missing = sorted(set(expected_shapes) - self.tensor_names)
        if missing:
            raise NativeRuntimeError(
                "SQLite checkpoint is missing OLMo 3 graph parameters: " + ", ".join(missing[:12])
            )
        wrong_shapes = [
            f"{name}: expected {expected}, found {tuple(tensor_rows[name]['shape'])}"
            for name, expected in expected_shapes.items()
            if tuple(tensor_rows[name]["shape"]) != expected
        ]
        if wrong_shapes:
            raise NativeRuntimeError(
                "SQLite OLMo 3 tensor shape mismatch: " + "; ".join(wrong_shapes[:8])
            )
        non_bf16 = [
            f"{name}: {tensor_rows[name]['dtype']}"
            for name in expected_shapes
            if str(tensor_rows[name]["dtype"]).upper() != "BF16"
        ]
        if non_bf16:
            raise NativeRuntimeError(
                "native OLMo 3 checkpoint requires BF16 weights: " + "; ".join(non_bf16[:8])
            )
        projection_shapes = [
            shape for name, shape in expected_shapes.items()
            if name.startswith("model.layers.") and len(shape) == 2
        ]
        projection_elements = sum(
            int(np.prod(shape, dtype=np.int64)) for shape in projection_shapes
        )
        self.device_projection_bytes = projection_elements * 4
        self.device_projection_bytes_bf16 = projection_elements * 2
        # Symmetric per-output-channel INT8 storage: one signed byte per weight
        # plus one FP32 scale per output channel. Include each tensor's padding.
        self.device_projection_bytes_int8 = sum(
            ((int(np.prod(shape, dtype=np.int64)) + 3) // 4) * 4
            + int(shape[0]) * 4
            for shape in projection_shapes
        )
        # Keep source BF16 weights lossless and let Vulkan shaders decode
        # them on-device. INT8 is an explicit opt-in because quantizing source
        # weights before upload would otherwise add CPU-side model processing.
        self.projection_weight_format = os.environ.get(
            "SIFO_VULKAN_WEIGHT_FORMAT", "bfloat16"
        ).strip().lower()
        if self.projection_weight_format not in {"int8", "bfloat16"}:
            raise NativeRuntimeError(
                "SIFO_VULKAN_WEIGHT_FORMAT must be 'int8' or 'bfloat16'"
            )
        self.output_vocab_tensor_name = (
            "model.embed_tokens.weight"
            if tie_word_embeddings else "lm_head.weight"
        )
        output_vocab_shape = expected_shapes[self.output_vocab_tensor_name]
        self.output_vocab_projection_bytes_bf16 = (
            int(np.prod(output_vocab_shape, dtype=np.int64)) * 2
        )
        self.device_projection_cache_bytes_bf16 = (
            self.device_projection_bytes_bf16
            + self.output_vocab_projection_bytes_bf16
        )
        self.output_vocab_projection_bytes_int8 = (
            ((int(np.prod(output_vocab_shape, dtype=np.int64)) + 3) // 4) * 4
            + int(output_vocab_shape[0]) * 4
        )
        # Admission must cover the complete recurrent decode working set, including
        # the output head. Separate per-model policies otherwise over-admit both
        # caches and can evict hot transformer weights during every decode step.
        self.device_projection_cache_bytes_int8 = (
            self.device_projection_bytes_int8
            + self.output_vocab_projection_bytes_int8
        )
        self.projection_cache_source_bytes = (
            self.device_projection_bytes_bf16
            if self.projection_tile_dtype == "bfloat16"
            else self.device_projection_bytes
        )
        # A partial LRU cannot produce cross-token hits when the full
        # autoregressive projection working set exceeds RAM cache capacity.
        self.projection_cache_admitted = False
        self.projection_cache_bypasses = 0

        # SQLite remains the only persistent dense-weight store.
        self._projection_file_cache = None
        self._projection_file_cache_error = "disabled: SQLite is the only weight store"

    def layer(self, index: int) -> dict[str, np.ndarray]:
        """Load only normalization vectors and optional attention biases.

        Dense matrices are excluded: graph projections stream bounded row
        ranges directly from SQLite.
        """
        if not 0 <= index < self.profile.layers:
            raise IndexError("OLMo 3 layer index out of range")
        prefix = f"model.layers.{index}."
        selected_suffixes = (
            "self_attn.q_norm.weight",
            "self_attn.k_norm.weight",
            "post_attention_layernorm.weight",
            "post_feedforward_layernorm.weight",
        )
        names = self._layer_parameter_names[index]
        result = {name: self.stager.get(name) for name in names}
        missing = [prefix + suffix for suffix in selected_suffixes if prefix + suffix not in result]
        if missing:
            raise NativeRuntimeError(
                "SQLite checkpoint is missing OLMo 3 normalization parameters: "
                + ", ".join(missing)
            )
        return result

    def _projection_tile(
        self, tensor_name: str, start: int, stop: int, *, max_read_bytes: int
    ) -> np.ndarray:
        """Read one bounded dense-weight tile from SQLite; retain no host LRU."""
        self.projection_cache_misses = int(
            getattr(self, "projection_cache_misses", 0)
        ) + 1
        self.projection_cache_bypasses = int(
            getattr(self, "projection_cache_bypasses", 0)
        ) + 1
        return self.checkpoint.tensor_array_range(
            tensor_name, start, stop,
            output_dtype=getattr(self, "projection_tile_dtype", "float32"),
            max_bytes=max_read_bytes,
        )

    def cache_stats(self) -> dict[str, Any]:
        """Expose RAM, SQLite projection, and disposable file-cache telemetry."""
        stager = getattr(self, "stager", None)
        admitted = bool(getattr(self, "projection_cache_admitted", True))
        configured_limit = int(getattr(self, "projection_cache_limit", 0))
        file_cache_stats = {
            "enabled": False,
            "reason": "disabled: SQLite is the only weight store",
            "required_bytes": 0,
            "existing_bytes": 0,
            "available_bytes_at_start": 0,
            "cached_file_bytes": 0,
            "hits": 0,
            "misses": 0,
            "writes": 0,
            "bytes_written": 0,
            "corruptions": 0,
            "errors": 0,
        }
        return {
            "tensor_cache_bytes": int(getattr(stager, "cached_bytes", 0)),
            "projection_cache_bytes": int(getattr(self, "_projection_cache_bytes", 0)),
            "projection_cache_limit_bytes": 0,
            "projection_cache_configured_limit_bytes": 0,
            "projection_cache_hits": int(getattr(self, "projection_cache_hits", 0)),
            "projection_cache_misses": int(getattr(self, "projection_cache_misses", 0)),
            "projection_cache_evictions": int(getattr(self, "projection_cache_evictions", 0)),
            "projection_cache_admitted": 0,
            "projection_cache_bypasses": int(getattr(self, "projection_cache_bypasses", 0)),
            "device_projection_bytes": int(getattr(self, "device_projection_bytes", 0)),
            "device_projection_bytes_bf16": int(getattr(self, "device_projection_bytes_bf16", 0)),
            "device_projection_bytes_int8": int(getattr(self, "device_projection_bytes_int8", 0)),
            "projection_weight_format": str(getattr(self, "projection_weight_format", "bfloat16")),
            "output_vocab_projection_bytes_int8": int(getattr(self, "output_vocab_projection_bytes_int8", 0)),
            "device_projection_cache_bytes_int8": int(getattr(self, "device_projection_cache_bytes_int8", 0)),
            "projection_cache_source_bytes": int(getattr(self, "projection_cache_source_bytes", 0)),
            "projection_tile_itemsize": int(getattr(self, "projection_source_itemsize", 4)),
            "output_vocab_projection_bytes_bf16": int(
                getattr(self, "output_vocab_projection_bytes_bf16", 0)
            ),
            "device_projection_cache_bytes_bf16": int(
                getattr(self, "device_projection_cache_bytes_bf16", 0)
            ),
            "projection_file_cache": file_cache_stats,
        }

    def linear(
        self,
        tensor_name: str,
        inputs: np.ndarray,
        *,
        backend: Any | None = None,
    ) -> np.ndarray:
        """Compute inputs @ W.T from bounded, reusable SQLite projection tiles."""
        shape = getattr(self, "_tensor_shapes", {}).get(tensor_name)
        if shape is None:
            info = self.checkpoint.store.tensor_info(self.checkpoint.model_id, tensor_name)
            shape = tuple(int(value) for value in info["shape"])
        if len(shape) != 2:
            raise NativeRuntimeError(f"projection weight must be a matrix: {tensor_name}")
        output_rows, input_columns = shape
        values = np.asarray(inputs, dtype=np.float32)
        if values.ndim < 1 or values.shape[-1] != input_columns:
            raise NativeRuntimeError(
                f"projection input shape {values.shape} does not match {tensor_name} {shape}"
            )
        flattened = values.reshape(-1, input_columns)
        output = np.empty((flattened.shape[0], output_rows), dtype=np.float32)
        itemsize = int(getattr(self, "projection_source_itemsize", 4))
        bytes_per_row = input_columns * itemsize
        tile_rows = self.projection_tile_bytes // max(1, bytes_per_row)
        if tile_rows < 1:
            raise NativeRuntimeError(
                f"one decoded row of {tensor_name} exceeds the projection tile memory budget"
            )
        max_read_bytes = tile_rows * bytes_per_row
        for start in range(0, output_rows, tile_rows):
            stop = min(output_rows, start + tile_rows)
            cache_key = (self.checkpoint.model_id, tensor_name, start, stop)
            int8_backend = (
                getattr(backend, "matmul_int8_cached", None)
                if backend is not None and getattr(self, "projection_weight_format", "bfloat16") == "int8"
                else None
            )
            has_cached = getattr(backend, "has_cached_int8_weight", None) if int8_backend else None
            if callable(has_cached) and has_cached(
                cache_key, (input_columns, stop - start), left_rows=flattened.shape[0]
            ):
                product = int8_backend(
                    flattened, (input_columns, stop - start), cache_key=cache_key
                )
                # A competing request may evict an optimistic hit before the
                # backend acquires its lock. In that case, reload the source tile.
                if product is not None:
                    output[:, start:stop] = product
                    continue
            if (
                backend is not None
                and getattr(self, "projection_tile_dtype", "float32") == "bfloat16"
                and getattr(self, "projection_weight_format", "bfloat16") == "bfloat16"
            ):
                has_cached = getattr(backend, "has_cached_bf16_weight", None)
                cached_matmul = getattr(backend, "matmul_bf16_cached", None)
                if callable(has_cached) and callable(cached_matmul) and has_cached(
                    cache_key, (input_columns, stop - start),
                    left_rows=flattened.shape[0],
                ):
                    product = cached_matmul(
                        flattened, (input_columns, stop - start),
                        cache_key=cache_key,
                    )
                    if product is not None:
                        output[:, start:stop] = product
                        continue
            tile = self._projection_tile(
                tensor_name, start, stop, max_read_bytes=max_read_bytes,
            )
            if tile.shape != (stop - start, input_columns):
                raise NativeRuntimeError(
                    f"SQLite returned an invalid projection tile for {tensor_name}: {tile.shape}"
                )
            is_bfloat16 = tile.dtype == np.uint16
            cache_key = (self.checkpoint.model_id, tensor_name, start, stop)
            int8_matmul = (
                getattr(backend, "matmul_int8_weighted", None)
                if is_bfloat16 and backend is not None
                and getattr(self, "projection_weight_format", "bfloat16") == "int8"
                else None
            )
            bf16_matmul = (
                getattr(backend, "matmul_bf16_weighted", None)
                if is_bfloat16 and backend is not None else None
            )
            if callable(int8_matmul):
                product = int8_matmul(
                    flattened, tile.T, cache_key=cache_key,
                    cache_model_bytes=int(getattr(
                        self, "device_projection_cache_bytes_int8",
                        self.device_projection_bytes_bf16,
                    )),
                )
            elif callable(bf16_matmul):
                product = bf16_matmul(
                    flattened, tile.T, cache_key=cache_key,
                    cache_model_bytes=int(getattr(
                        self, "device_projection_cache_bytes_bf16",
                        self.device_projection_bytes,
                    )),
                )
            else:
                tile32 = (
                    (tile.astype(np.uint32, copy=False) << 16).view(np.float32)
                    if is_bfloat16 else tile
                )
                weighted_matmul = (
                    getattr(backend, "matmul_weighted", None)
                    if backend is not None else None
                )
                if callable(weighted_matmul):
                    product = weighted_matmul(
                        flattened, tile32.T,
                        cache_key=(self.checkpoint.model_id, tensor_name, start, stop),
                        cache_model_bytes=int(getattr(self, "device_projection_bytes", 0)),
                    )
                elif backend is None:
                    product = np.matmul(flattened, tile32.T)
                else:
                    product = backend.matmul(flattened, tile32.T)
            output[:, start:stop] = product
        return output.reshape(*values.shape[:-1], output_rows)

    def linear_device(
        self,
        tensor_name: str,
        inputs: Any,
        *,
        backend: Any,
    ) -> Any:
        """Project a resident activation using bounded SQLite weight tiles.

        Weight tiles cross the host/device boundary once per tile. Activations
        and projection outputs remain resident; output shards are copied into
        their final row-major allocation without a host readback.
        """
        from .device_tensor import DeviceTensor

        if not isinstance(inputs, DeviceTensor):
            raise TypeError("linear_device inputs must be a DeviceTensor")
        inputs.require_device(backend.device)
        if inputs.dtype != np.dtype(np.float32) or inputs.ndim != 2:
            raise NativeRuntimeError("resident projection input must be FP32 [tokens,hidden]")
        shape = getattr(self, "_tensor_shapes", {}).get(tensor_name)
        if shape is None:
            info = self.checkpoint.store.tensor_info(self.checkpoint.model_id, tensor_name)
            shape = tuple(int(value) for value in info["shape"])
        if len(shape) != 2:
            raise NativeRuntimeError(f"projection weight must be a matrix: {tensor_name}")
        output_rows, input_columns = map(int, shape)
        if inputs.shape[1] != input_columns:
            raise NativeRuntimeError(
                f"resident input shape {inputs.shape} does not match {tensor_name} {shape}"
            )
        source_itemsize = int(getattr(self, "projection_source_itemsize", 4))
        bytes_per_row = input_columns * source_itemsize
        tile_rows = int(self.projection_tile_bytes) // max(1, bytes_per_row)
        if tile_rows < 1:
            raise NativeRuntimeError(
                f"one source row of {tensor_name} exceeds the projection tile budget"
            )
        output = backend._tensor_factory.empty(
            (inputs.shape[0], output_rows), np.float32,
            label=f"sifo-projection-{tensor_name.rsplit('.', 1)[0]}",
        )
        # Retain the complete model working set only when it fits inside the
        # backend's guarded persistent-weight budget. A partial cyclic cache
        # would thrash on every autoregressive token and is deliberately avoided.
        cache_entire_projection_set = (
            int(getattr(backend, "weight_cache_limit_bytes", 0))
            >= int(getattr(self, "device_projection_cache_bytes_bf16", 0))
        )
        try:
            for start in range(0, output_rows, tile_rows):
                stop = min(output_rows, start + tile_rows)
                cache_key = (
                    (self.checkpoint.model_id, tensor_name, start, stop)
                    if cache_entire_projection_set else None
                )
                weight_shape = (input_columns, stop - start)
                has_cached_tile = getattr(
                    backend, "has_cached_bf16_weight_tile", None,
                )
                cached_bf16 = bool(
                    cache_key is not None
                    and getattr(self, "projection_tile_dtype", "float32") == "bfloat16"
                    and callable(has_cached_tile)
                    and has_cached_tile(cache_key, weight_shape)
                )
                if cached_bf16:
                    # The exact BF16 tile is already resident on Vulkan. Pass a
                    # shape-only view so matmul_device binds the cached buffer;
                    # do not reread gigabytes of unchanged weights from SQLite
                    # on every autoregressive token.
                    weight_values = np.broadcast_to(
                        np.zeros(1, dtype=np.uint16), weight_shape,
                    )
                    weight_format = "bfloat16"
                else:
                    tile = self._projection_tile(
                        tensor_name, start, stop,
                        max_read_bytes=(stop - start) * bytes_per_row,
                    )
                    if tile.shape != (stop - start, input_columns):
                        raise NativeRuntimeError(
                            f"SQLite returned invalid resident projection tile for {tensor_name}: {tile.shape}"
                        )
                    if tile.dtype == np.uint16:
                        # Keep source BF16 compressed on Vulkan whenever the
                        # packed storage words are aligned.
                        if (input_columns * (stop - start)) % 2 == 0:
                            weight_values = np.ascontiguousarray(tile.T)
                            weight_format = "bfloat16"
                        else:
                            tile32 = (tile.astype(np.uint32) << 16).view(np.float32)
                            weight_values = np.ascontiguousarray(tile32.T)
                            weight_format = "float32"
                    else:
                        weight_values = np.ascontiguousarray(tile.T, dtype=np.float32)
                        weight_format = "float32"
                shard = None
                try:
                    shard = backend.matmul_device(
                        inputs, weight_values, weight_format=weight_format,
                        cache_key=cache_key,
                    )
                    row_bytes = (stop - start) * np.dtype(np.float32).itemsize
                    for row in range(inputs.shape[0]):
                        backend.copy_device_tensor_range(
                            shard, output,
                            source_offset_bytes=row * row_bytes,
                            destination_offset_bytes=(
                                row * output_rows + start
                            ) * np.dtype(np.float32).itemsize,
                            size_bytes=row_bytes,
                        )
                finally:
                    if shard is not None:
                        shard.close()
            return output
        except Exception:
            output.close()
            raise


    def linear_many_device(
        self,
        tensor_names: Iterable[str],
        inputs: Any,
        *,
        backend: Any,
    ) -> tuple[Any, ...]:
        """Fuse projections sharing one resident activation into bounded Vulkan matmuls.

        Weights remain SQLite-backed BF16 tiles. Exact resident tile lookup
        avoids rereading SQLite once the complete guarded working set is cached.
        Fused outputs are split by GPU-to-GPU copies; no result is read back.
        """
        from .device_tensor import DeviceTensor

        names = tuple(tensor_names)
        if not names or any(not isinstance(name, str) or not name for name in names):
            raise ValueError("linear_many_device requires non-empty tensor names")
        if len(set(names)) != len(names):
            raise ValueError("linear_many_device tensor names must be unique")
        if not isinstance(inputs, DeviceTensor):
            raise TypeError("linear_many_device inputs must be a DeviceTensor")
        inputs.require_device(backend.device)
        if inputs.dtype != np.dtype(np.float32) or inputs.ndim != 2:
            raise NativeRuntimeError("fused resident projection input must be FP32 [tokens,hidden]")

        shapes: list[tuple[int, int]] = []
        for name in names:
            shape = getattr(self, "_tensor_shapes", {}).get(name)
            if shape is None:
                info = self.checkpoint.tensor_info(name)
                shape = tuple(int(value) for value in info["shape"])
            if len(shape) != 2:
                raise NativeRuntimeError(f"projection weight must be a matrix: {name}")
            shapes.append((int(shape[0]), int(shape[1])))
        input_columns = shapes[0][1]
        if inputs.shape[1] != input_columns or any(columns != input_columns for _, columns in shapes):
            raise NativeRuntimeError("fused resident projections must share the input width")

        source_dtype = getattr(self, "projection_tile_dtype", "float32")
        if source_dtype not in {"bfloat16", "float32"}:
            raise NativeRuntimeError(f"unsupported fused projection source dtype: {source_dtype}")
        source_itemsize = int(getattr(
            self, "projection_source_itemsize",
            2 if source_dtype == "bfloat16" else 4,
        ))
        source_numpy_dtype = np.uint16 if source_dtype == "bfloat16" else np.float32
        if source_itemsize != np.dtype(source_numpy_dtype).itemsize:
            raise NativeRuntimeError("fused projection source item size does not match its dtype")
        row_bytes = input_columns * source_itemsize
        tile_rows = int(self.projection_tile_bytes) // max(1, row_bytes)
        if tile_rows < 1:
            raise NativeRuntimeError("one fused projection row exceeds the SQLite tile budget")
        # A fused tile must fit one storage binding, output binding, and
        # dispatch dimension. Respect the selected adapter's actual limits;
        # if even one fused row cannot fit, retain the original per-projection
        # Vulkan path rather than failing a model that can run unfused.
        safe_binding = int(getattr(backend, "safe_binding_bytes", 1 << 60))
        max_workgroups = int(getattr(backend, "_max_workgroups", 1 << 30))
        fused_group = len(names)
        tile_rows = min(
            tile_rows,
            safe_binding // max(1, fused_group * row_bytes),
            safe_binding // max(1, inputs.shape[0] * fused_group * 4),
            (max_workgroups * 16) // fused_group,
        )
        if tile_rows < 1:
            return tuple(
                self.linear_device(name, inputs, backend=backend)
                for name in names
            )

        cache_bytes = int(getattr(
            self,
            "device_projection_cache_bytes_bf16" if source_dtype == "bfloat16"
            else "device_projection_bytes",
            0,
        ))
        cache_enabled = (
            cache_bytes > 0
            and int(getattr(backend, "weight_cache_limit_bytes", 0)) >= cache_bytes
        )
        model_id = str(getattr(self.checkpoint, "model_id", "native-model"))
        max_output_rows = max(rows for rows, _ in shapes)
        outputs = [
            backend._tensor_factory.empty(
                (inputs.shape[0], rows), np.float32,
                label=f"sifo-fused-projection-{name.rsplit('.', 1)[0]}",
            )
            for name, (rows, _) in zip(names, shapes)
        ]
        try:
            for start in range(0, max_output_rows, tile_rows):
                parts: list[tuple[int, int]] = []
                total_rows = 0
                for index, (rows, _) in enumerate(shapes):
                    if start < rows:
                        stop = min(rows, start + tile_rows)
                        parts.append((index, stop))
                        total_rows += stop - start
                stops = tuple(stop for _, stop in parts)
                cache_key = (
                    (model_id, "fused-device-projections", *names, start, stops)
                    if cache_enabled else None
                )
                weight_shape = (input_columns, total_rows)
                has_cached = getattr(backend, "has_cached_bf16_weight_tile", None)
                cached = bool(
                    cache_key is not None and source_dtype == "bfloat16"
                    and callable(has_cached) and has_cached(cache_key, weight_shape)
                )
                if cached:
                    weight_values = np.broadcast_to(
                        np.zeros(1, dtype=np.uint16), weight_shape,
                    )
                    weight_format = "bfloat16"
                else:
                    combined = np.empty(
                        (total_rows, input_columns), dtype=source_numpy_dtype,
                    )
                    cursor = 0
                    for index, stop in parts:
                        name = names[index]
                        tile = self._projection_tile(
                            name, start, stop,
                            max_read_bytes=(stop - start) * row_bytes,
                        )
                        if tile.shape != (stop - start, input_columns) or tile.dtype != source_numpy_dtype:
                            raise NativeRuntimeError(
                                f"SQLite returned an invalid fused projection tile for {name}: "
                                f"{tile.shape}/{tile.dtype}"
                            )
                        count = stop - start
                        combined[cursor:cursor + count] = tile
                        cursor += count
                    weight_values = np.ascontiguousarray(combined.T)
                    weight_format = source_dtype
                shard = None
                try:
                    shard = backend.matmul_device(
                        inputs, weight_values, weight_format=weight_format,
                        cache_key=cache_key,
                    )
                    if not isinstance(shard, DeviceTensor):
                        raise NativeRuntimeError("fused Vulkan matmul returned a non-device tensor")
                    shard.require_device(backend.device)
                    if shard.dtype != np.dtype(np.float32) or shard.shape != (inputs.shape[0], total_rows):
                        raise NativeRuntimeError("fused Vulkan matmul returned an invalid output shape")
                    cursor = 0
                    for index, stop in parts:
                        count = stop - start
                        row_bytes_out = count * np.dtype(np.float32).itemsize
                        for row in range(inputs.shape[0]):
                            backend.copy_device_tensor_range(
                                shard, outputs[index],
                                source_offset_bytes=(row * total_rows + cursor) * 4,
                                destination_offset_bytes=(row * shapes[index][0] + start) * 4,
                                size_bytes=row_bytes_out,
                            )
                        cursor += count
                finally:
                    if shard is not None and not shard.closed:
                        shard.close()
            return tuple(outputs)
        except Exception:
            for output in outputs:
                if not output.closed:
                    output.close()
            raise

    def linear_many(
        self,
        tensor_names: Iterable[str],
        inputs: np.ndarray,
        *,
        backend: Any | None = None,
    ) -> tuple[np.ndarray, ...]:
        """Fuse projections sharing one input into a single matrix dispatch.

        Each tensor may have a different output-row count. Corresponding row
        tiles from every tensor are packed into one combined weight matrix,
        multiplied once, then split back into the original projection outputs.
        The combined tile remains within the configured host projection budget.
        """
        names = tuple(tensor_names)
        if not names or any(not isinstance(name, str) or not name for name in names):
            raise ValueError("linear_many requires non-empty tensor names")
        if len(set(names)) != len(names):
            raise ValueError("linear_many tensor names must be unique")

        shapes: list[tuple[int, int]] = []
        for name in names:
            shape = getattr(self, "_tensor_shapes", {}).get(name)
            if shape is None:
                info = self.checkpoint.tensor_info(name)
                shape = tuple(int(value) for value in info["shape"])
            if len(shape) != 2:
                raise NativeRuntimeError(f"projection weight must be a matrix: {name}")
            shapes.append((int(shape[0]), int(shape[1])))

        input_columns = shapes[0][1]
        if any(columns != input_columns for _, columns in shapes):
            raise NativeRuntimeError("fused projections must share the same input width")
        values = np.asarray(inputs, dtype=np.float32)
        if values.ndim < 1 or values.shape[-1] != input_columns:
            raise NativeRuntimeError(
                f"fused projection input shape {values.shape} does not match {input_columns}"
            )
        flattened = values.reshape(-1, input_columns)
        source_dtype = getattr(self, "projection_tile_dtype", "float32")
        weight_format = getattr(self, "projection_weight_format", "bfloat16")
        cache_has_name = (
            "has_cached_int8_weight" if weight_format == "int8"
            else "has_cached_bf16_weight" if weight_format == "bfloat16"
            else ""
        )
        cache_matmul_name = (
            "matmul_int8_cached" if weight_format == "int8"
            else "matmul_bf16_cached" if weight_format == "bfloat16"
            else ""
        )
        if backend is not None and source_dtype == "bfloat16" and cache_has_name:
            has_cached = getattr(backend, cache_has_name, None)
            cached_matmul = getattr(backend, cache_matmul_name, None)
            tile_rows = int(self.projection_tile_bytes) // max(1, input_columns * 2)
            if tile_rows >= 1 and callable(has_cached) and callable(cached_matmul):
                planned_tiles = []
                all_resident = True
                max_output_rows = max(output_rows for output_rows, _ in shapes)
                model_id = self.checkpoint.model_id
                for start in range(0, max_output_rows, tile_rows):
                    part_specs: list[tuple[int, int]] = []
                    total_rows = 0
                    for projection_index, (output_rows, _) in enumerate(shapes):
                        if start >= output_rows:
                            continue
                        stop = min(output_rows, start + tile_rows)
                        part_specs.append((projection_index, stop))
                        total_rows += stop - start
                    cache_key = (
                        model_id, "fused-projections", *names, start,
                        tuple(stop for _, stop in part_specs),
                    )
                    weight_shape = (input_columns, total_rows)
                    if not has_cached(
                        cache_key, weight_shape, left_rows=flattened.shape[0]
                    ):
                        all_resident = False
                        break
                    planned_tiles.append((start, part_specs, cache_key, weight_shape))
                if all_resident and planned_tiles:
                    cached_outputs = [
                        np.empty((flattened.shape[0], output_rows), dtype=np.float32)
                        for output_rows, _ in shapes
                    ]
                    cache_hit = True
                    for start, part_specs, cache_key, weight_shape in planned_tiles:
                        product = cached_matmul(
                            flattened, weight_shape, cache_key=cache_key
                        )
                        if product is None:
                            cache_hit = False
                            break
                        cursor = 0
                        for projection_index, stop in part_specs:
                            count = stop - start
                            cached_outputs[projection_index][:, start:stop] = (
                                product[:, cursor:cursor + count]
                            )
                            cursor += count
                    if cache_hit:
                        return tuple(
                            output.reshape(*values.shape[:-1], output.shape[-1])
                            for output in cached_outputs
                        )

        itemsize = int(getattr(
            self, "projection_source_itemsize",
            2 if source_dtype == "bfloat16" else 4,
        ))
        row_bytes = input_columns * itemsize
        # Keep the existing per-projection tile size. The fused host tile
        # is bounded by len(names) * projection_tile_bytes; dividing the
        # budget by the group size would create smaller tiles and more GPU
        # dispatches than the unfused path.
        tile_rows = int(self.projection_tile_bytes) // max(1, row_bytes)
        if tile_rows < 1:
            raise NativeRuntimeError(
                "one projection row exceeds the projection tile memory budget"
            )

        outputs = [
            np.empty((flattened.shape[0], output_rows), dtype=np.float32)
            for output_rows, _ in shapes
        ]
        max_output_rows = max(output_rows for output_rows, _ in shapes)
        int8_mode = (
            backend is not None
            and source_dtype == "bfloat16"
            and getattr(self, "projection_weight_format", "bfloat16") == "int8"
            and callable(getattr(backend, "matmul_int8_weighted", None))
        )
        full_model_bytes = int(getattr(
            self,
            (
                "device_projection_cache_bytes_int8" if int8_mode else
                "device_projection_cache_bytes_bf16" if source_dtype == "bfloat16" else
                "device_projection_bytes"
            ),
            0,
        ))
        model_id = str(getattr(self.checkpoint, "model_id", "native-model"))

        for start in range(0, max_output_rows, tile_rows):
            parts: list[tuple[int, int, np.ndarray]] = []
            total_rows = 0
            for projection_index, (name, (output_rows, _)) in enumerate(zip(names, shapes)):
                if start >= output_rows:
                    continue
                stop = min(output_rows, start + tile_rows)
                max_read_bytes = (stop - start) * row_bytes
                tile = self._projection_tile(
                    name, start, stop, max_read_bytes=max_read_bytes,
                )
                if tile.shape != (stop - start, input_columns):
                    raise NativeRuntimeError(
                        f"SQLite returned an invalid projection tile for {name}: {tile.shape}"
                    )
                if source_dtype == "bfloat16" and tile.dtype != np.uint16:
                    raise NativeRuntimeError(f"expected a BF16 source tile for {name}")
                if source_dtype != "bfloat16" and tile.dtype == np.uint16:
                    raise NativeRuntimeError(f"unexpected BF16 source tile for {name}")
                parts.append((projection_index, stop, tile))
                total_rows += stop - start

            combined_dtype = np.uint16 if source_dtype == "bfloat16" else np.float32
            combined = np.empty((total_rows, input_columns), dtype=combined_dtype)
            cursor = 0
            for projection_index, stop, tile in parts:
                count = int(tile.shape[0])
                combined[cursor:cursor + count] = tile
                cursor += count

            if combined.dtype == np.uint16:
                bf16_matmul = (
                    getattr(backend, "matmul_bf16_weighted", None)
                    if backend is not None else None
                )
            else:
                bf16_matmul = None
            fused_key = (
                model_id, "fused-projections", *names, start,
                tuple(stop for _, stop, _ in parts),
            )
            int8_matmul = (
                getattr(backend, "matmul_int8_weighted", None)
                if int8_mode else None
            )
            if callable(int8_matmul):
                product = int8_matmul(
                    flattened, combined.T, cache_key=fused_key,
                    cache_model_bytes=full_model_bytes,
                )
            elif callable(bf16_matmul):
                product = bf16_matmul(
                    flattened, combined.T, cache_key=fused_key,
                    cache_model_bytes=full_model_bytes,
                )
            else:
                combined32 = (
                    (combined.astype(np.uint32, copy=False) << 16).view(np.float32)
                    if combined.dtype == np.uint16 else combined
                )
                weighted_matmul = (
                    getattr(backend, "matmul_weighted", None)
                    if backend is not None else None
                )
                if callable(weighted_matmul):
                    product = weighted_matmul(
                        flattened, combined32.T, cache_key=fused_key,
                        cache_model_bytes=int(getattr(self, "device_projection_bytes", 0)),
                    )
                elif backend is None:
                    product = np.matmul(flattened, combined32.T)
                else:
                    product = backend.matmul(flattened, combined32.T)

            cursor = 0
            for projection_index, stop, tile in parts:
                count = int(tile.shape[0])
                outputs[projection_index][:, start:stop] = product[:, cursor:cursor + count]
                cursor += count

        return tuple(
            output.reshape(*values.shape[:-1], output.shape[-1])
            for output in outputs
        )

    def embedding(self) -> np.ndarray:
        return self.stager.get("model.embed_tokens.weight")

    def embedding_rows(self, token_ids: Iterable[int]) -> np.ndarray:
        """Fetch prompt embedding rows with shared chunk reads where possible."""
        ids = tuple(int(token_id) for token_id in token_ids)
        if not ids:
            return np.empty((0, self.profile.hidden_size), dtype=np.float32)
        gather = getattr(self.checkpoint, "tensor_array_rows", None)
        if callable(gather):
            return gather(
                "model.embed_tokens.weight", ids, output_dtype="float32",
                max_bytes=max(64 * _MIB, len(ids) * self.profile.hidden_size * 4),
            )
        return np.stack([self.embedding_row(token_id) for token_id in ids]).astype(
            np.float32, copy=False
        )

    def embedding_row(self, token_id: int) -> np.ndarray:
        """Fetch one embedding row directly from SQLite."""
        info = self.checkpoint.tensor_info("model.embed_tokens.weight")
        if not 0 <= token_id < int(info["shape"][0]):
            raise NativeRuntimeError(f"token id {token_id} is outside embedding table")
        return self.checkpoint.tensor_array_range(
            "model.embed_tokens.weight", token_id, token_id + 1,
            output_dtype="float32",
        )[0]

    @property
    def output_vocab_size(self) -> int:
        name = getattr(self, "output_vocab_tensor_name", None) or (
            "model.embed_tokens.weight"
            if self.checkpoint.config.get("tie_word_embeddings", False)
            else "lm_head.weight"
        )
        return int(self.checkpoint.tensor_info(name)["shape"][0])

    def output_rows(self, start: int, stop: int) -> np.ndarray:
        """Fetch a bounded vocabulary tile, retaining source BF16 when supported."""
        name = getattr(self, "output_vocab_tensor_name", None) or (
            "model.embed_tokens.weight"
            if self.checkpoint.config.get("tie_word_embeddings", False)
            else "lm_head.weight"
        )
        output_dtype = (
            "bfloat16" if getattr(self.checkpoint, "supports_bfloat16_tiles", False)
            else "float32"
        )
        if output_dtype == "bfloat16":
            columns = int(getattr(self, "_tensor_shapes", {})[name][1])
            tile_bytes = (stop - start) * columns * 2
            return self._projection_tile(
                name, start, stop, max_read_bytes=max(16 * _MIB, tile_bytes),
            )
        return self.checkpoint.tensor_array_range(
            name, start, stop, output_dtype=output_dtype,
        )

    def final_norm(self) -> np.ndarray:
        return self.stager.get("model.norm.weight")

    def create_device_graph(self, backend: Any, *, context_tokens: int) -> Any:
        """Create a resident OLMo 3 graph with bounded SQLite projection streaming.

        Only small per-layer normalization/bias vectors and RoPE frequencies
        are uploaded persistently. Dense matrices are fetched one bounded tile
        at a time by linear_device().
        """
        from .olmo3_device_graph import OLMo3DeviceGraph
        from .olmo3_graph import rope_parameters

        owned = []
        layer_weights: dict[int, dict[str, Any]] = {}
        frequencies: dict[str, Any] = {}
        factors: dict[str, float] = {}
        try:
            for index in range(self.profile.layers):
                layer_weights[index] = {}
                for name, array in self.layer(index).items():
                    tensor = backend.upload_tensor(
                        np.asarray(array, dtype=np.float32),
                        label=f"olmo3-layer-{index}-" + name.rsplit(".", 2)[-2],
                    )
                    owned.append(tensor)
                    layer_weights[index][name] = tensor
            for kind in set(self.profile.layer_types):
                inv_freq, factor = rope_parameters(self.checkpoint.config, kind)
                frequencies[kind] = backend.upload_tensor(
                    inv_freq, label=f"olmo3-rope-{kind}",
                )
                owned.append(frequencies[kind])
                factors[kind] = float(factor)
            final_norm = backend.upload_tensor(
                np.asarray(self.final_norm(), dtype=np.float32),
                label="olmo3-final-norm",
            )
            owned.append(final_norm)
            graph = OLMo3DeviceGraph(
                backend, self.profile,
                projector=lambda name, hidden: self.linear_device(
                    name, hidden, backend=backend,
                ),
                projector_many=lambda names, hidden: self.linear_many_device(
                    names, hidden, backend=backend,
                ),
                layer_weights=layer_weights,
                final_norm_weight=final_norm,
                rope_frequencies=frequencies,
                rope_attention_factors=factors,
                context_tokens=context_tokens,
                owned_tensors=owned,
            )
            return graph
        except Exception:
            for tensor in reversed(owned):
                try:
                    tensor.close()
                except Exception:
                    pass
            raise


    def generate_device(
        self,
        token_ids: Iterable[int],
        *,
        backend: Any,
        max_new_tokens: int,
        context_tokens: int | None = None,
        temperature: float = 0.0,
        top_k: int = 0,
        top_p: float = 1.0,
        repeat_penalty: float = 1.0,
        repeat_last_n: int = 64,
        eos_token_id: int | None = None,
        rng: np.random.Generator | None = None,
        cancel_event: Any | None = None,
        telemetry_callback: Callable[[Mapping[str, Any]], None] | None = None,
    ) -> list[int]:
        """Generate token IDs through the resident P5 Vulkan path.

        SQLite supplies bounded embedding rows and output-head weight tiles.
        Hidden states, KV state, logits, and sampling remain on Vulkan. The
        only tensor readback is the selected scalar token ID per decode step.
        Cancellation is checked between bounded SQLite reads and GPU dispatches;
        in-flight work is retired by the graph/backend before owned buffers close.
        """
        from .olmo3_graph import GenerationCancelledError

        if cancel_event is not None and not callable(getattr(cancel_event, "is_set", None)):
            raise TypeError("cancel_event must expose an is_set() method")

        def check_cancelled() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise GenerationCancelledError("Vulkan generation cancelled")

        check_cancelled()
        prompt = tuple(int(value) for value in token_ids)
        if not prompt:
            raise ValueError("device generation requires at least one prompt token")
        if any(value < 0 or value >= self.output_vocab_size for value in prompt):
            raise ValueError("prompt token ID is outside the model vocabulary")
        if (
            isinstance(max_new_tokens, bool) or not isinstance(max_new_tokens, int)
            or max_new_tokens < 0
        ):
            raise ValueError("max_new_tokens must be a non-negative integer")
        if (
            isinstance(repeat_last_n, bool) or not isinstance(repeat_last_n, int)
            or repeat_last_n < 0
        ):
            raise ValueError("repeat_last_n must be a non-negative integer")
        if max_new_tokens == 0:
            return []
        selected_context = self.profile.max_context if context_tokens is None else int(context_tokens)
        if selected_context < len(prompt) + max_new_tokens or selected_context > self.profile.max_context:
            raise ValueError("context_tokens must fit prompt plus requested generation")
        if eos_token_id is not None and not 0 <= int(eos_token_id) < self.output_vocab_size:
            raise ValueError("eos_token_id is outside the model vocabulary")
        random_source = rng if rng is not None else np.random.default_rng()
        if not isinstance(random_source, np.random.Generator):
            raise TypeError("rng must be a numpy.random.Generator")
        true_vocab = int(
            self.checkpoint.config.get("true_vocab_size")
            or self.checkpoint.config.get("vocab_size")
            or self.output_vocab_size
        )
        vocabulary_size = min(true_vocab, self.output_vocab_size)
        graph = None
        input_tensor = hidden = None
        generated: list[int] = []
        history = list(prompt)
        generation_started = perf_counter()
        first_visible_character_seconds: float | None = None
        last_visible_character_seconds: float | None = None
        last_visible_character_count = 0

        def stats_snapshot() -> dict[str, Any]:
            if telemetry_callback is None:
                return {}
            snapshot = {
                "dispatches": 0,
                "upload_bytes": 0,
                "readback_bytes": 0,
                "queue_wait_calls": 0,
                "queue_wait_us": 0,
                "resident_tensor_bytes": 0,
                "device_buffer_bytes": 0,
            }
            cache_stats = getattr(backend, "cache_stats", None)
            if callable(cache_stats):
                snapshot.update(cache_stats())
            return snapshot

        def emit_timing(
            operation: str, started: float, before_stats: Mapping[str, Any],
            *, token_index: int | None = None,
        ) -> None:
            if telemetry_callback is None:
                return
            after_stats = stats_snapshot()

            def delta(key: str) -> int:
                return int(after_stats.get(key, 0)) - int(before_stats.get(key, 0))

            queue_calls = sum(
                delta(key) for key in after_stats
                if key.startswith("queue_wait_") and key.endswith("_calls")
            )
            queue_microseconds = sum(
                delta(key) for key in after_stats
                if key.startswith("queue_wait_") and key.endswith("_us")
            )
            event = {
                "operation": operation,
                "elapsed_seconds": max(0.0, perf_counter() - started),
                "dispatches_delta": delta("dispatches"),
                "upload_bytes_delta": delta("upload_bytes"),
                "readback_bytes_delta": delta("readback_bytes"),
                "queue_wait_calls_delta": queue_calls,
                "queue_wait_microseconds_delta": queue_microseconds,
                "resident_tensor_bytes_after": int(
                    after_stats.get("resident_tensor_bytes", 0)
                ),
                "device_buffer_bytes_after": int(
                    after_stats.get("device_buffer_bytes", 0)
                ),
            }
            if token_index is not None:
                event["token_index"] = int(token_index)
            telemetry_callback(event)

        try:
            setup_before = stats_snapshot()
            started = perf_counter()
            graph = self.create_device_graph(backend, context_tokens=selected_context)
            emit_timing("session_setup", started, setup_before)
            check_cancelled()
            embeddings = np.asarray(self.embedding_rows(prompt), dtype=np.float32)
            check_cancelled()
            if embeddings.shape != (len(prompt), self.profile.hidden_size):
                raise NativeRuntimeError("SQLite prompt embeddings have an invalid shape")
            upload_before = stats_snapshot()
            started = perf_counter()
            input_tensor = backend.upload_tensor(embeddings, label="olmo3-p5-prompt-embeddings")
            emit_timing("prefill_embedding_upload", started, upload_before)
            prefill_before = stats_snapshot()
            started = perf_counter()
            hidden = graph.forward(input_tensor, cancel_event=cancel_event)
            emit_timing("prefill", started, prefill_before)
            input_tensor.close()
            input_tensor = None

            for index in range(max_new_tokens):
                check_cancelled()
                sampling_before = stats_snapshot()
                started = perf_counter()
                token_id = graph.sample_next_token(
                    hidden, output_head_name=self.output_vocab_tensor_name,
                    temperature=temperature, top_k=top_k, top_p=top_p,
                    repeat_token_ids=history[-repeat_last_n:] if repeat_last_n else (),
                    repeat_penalty=repeat_penalty,
                    random_value=float(random_source.random()),
                    vocabulary_size=vocabulary_size,
                )
                emit_timing(
                    "sampling", started, sampling_before, token_index=index,
                )
                check_cancelled()
                generated.append(token_id)
                history.append(token_id)
                visible_text = self.checkpoint.decode(
                    generated, skip_special_tokens=True
                )
                visible_count = len(visible_text)
                if visible_count > 0 and first_visible_character_seconds is None:
                    first_visible_character_seconds = max(
                        0.0, perf_counter() - generation_started
                    )
                    if telemetry_callback is not None:
                        telemetry_callback({
                            "operation": "first_visible_character",
                            "elapsed_seconds": first_visible_character_seconds,
                            "generated_characters": visible_count,
                            "token_index": index,
                        })
                if visible_count > last_visible_character_count:
                    last_visible_character_seconds = max(
                        0.0, perf_counter() - generation_started
                    )
                    last_visible_character_count = visible_count
                if eos_token_id is not None and token_id == int(eos_token_id):
                    break
                if index + 1 >= max_new_tokens:
                    break

                hidden.close()
                hidden = None
                embedding = np.asarray(self.embedding_row(token_id), dtype=np.float32)
                if embedding.shape != (self.profile.hidden_size,):
                    raise NativeRuntimeError("SQLite decode embedding has an invalid shape")
                upload_before = stats_snapshot()
                started = perf_counter()
                input_tensor = backend.upload_tensor(
                    embedding.reshape(1, -1), label=f"olmo3-p5-decode-embedding-{index}",
                )
                emit_timing(
                    "decode_embedding_upload", started, upload_before,
                    token_index=index,
                )
                decode_before = stats_snapshot()
                started = perf_counter()
                hidden = graph.forward(input_tensor, cancel_event=cancel_event)
                emit_timing(
                    "decode_forward", started, decode_before, token_index=index,
                )
                input_tensor.close()
                input_tensor = None
            if (
                telemetry_callback is not None
                and last_visible_character_seconds is not None
            ):
                telemetry_callback({
                    "operation": "last_visible_character",
                    "elapsed_seconds": last_visible_character_seconds,
                    "generated_characters": last_visible_character_count,
                    "token_index": max(0, len(generated) - 1),
                })
            return generated
        finally:
            if hidden is not None and not hidden.closed:
                hidden.close()
            if input_tensor is not None and not input_tensor.closed:
                input_tensor.close()
            if graph is not None:
                graph.close()

    def close(self) -> None:
        self.stager.clear()
        cache = getattr(self, "_projection_cache", None)
        if cache is not None:
            cache.clear()
        file_cache = getattr(self, "_projection_file_cache", None)
        if file_cache is not None:
            file_cache.close()
        self._projection_cache_bytes = 0
