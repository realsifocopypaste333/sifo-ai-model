"""NumPy CPU reference operators for the OLMo 3 decoder graph.

These operators implement the Hugging Face OLMo 3 block equations: Q/K RMSNorm
before head reshape, per-attention-type RoPE, GQA causal attention, post-attention
RMSNorm residual, SiLU-gated MLP, and post-feedforward RMSNorm residual.
They are a CPU reference layer, not yet a qualified end-to-end generator.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable, Iterable, Mapping

import numpy as np

from sifo.runtime.device_tensor import DeviceTensor


_ATTENTION_KV_TILE_TOKENS = 256
_STREAM_DECODE_INTERVAL = 4
_PREFILL_CHUNK_TOKENS = 128


class OLMo3OperatorError(RuntimeError):
    """Invalid tensor layout or unsupported OLMo 3 operator configuration."""


class GenerationCancelledError(RuntimeError):
    """Raised when a caller asks an active generation to stop."""


def rms_norm(
    x: np.ndarray | DeviceTensor, weight: np.ndarray | DeviceTensor,
    eps: float, backend: Any | None = None,
) -> np.ndarray | DeviceTensor:
    if isinstance(x, DeviceTensor) or isinstance(weight, DeviceTensor):
        if not isinstance(x, DeviceTensor) or not isinstance(weight, DeviceTensor):
            raise OLMo3OperatorError("GPU RMSNorm requires both activation and scale to be DeviceTensor")
        if backend is None:
            raise OLMo3OperatorError("GPU RMSNorm requires the owning Vulkan backend")
        operation = getattr(backend, "rms_norm_device", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement resident RMSNorm")
        if x.ndim < 1 or weight.ndim != 1 or x.shape[-1] != weight.shape[0] or eps <= 0:
            raise OLMo3OperatorError("RMSNorm input/weight dimensions or epsilon are invalid")
        return operation(x, weight, eps)
    x32 = np.asarray(x, dtype=np.float32)
    w32 = np.asarray(weight, dtype=np.float32)
    if x32.ndim < 1 or x32.shape[-1] != w32.shape[-1] or eps <= 0:
        raise OLMo3OperatorError("RMSNorm input/weight dimensions or epsilon are invalid")
    if backend is not None:
        operation = getattr(backend, "rms_norm", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement RMSNorm")
        return operation(x32, w32, eps)
    variance = np.mean(x32 * x32, axis=-1, keepdims=True)
    return (x32 * (1.0 / np.sqrt(variance + eps))) * w32


def rotate_half(x: np.ndarray) -> np.ndarray:
    if x.shape[-1] % 2:
        raise OLMo3OperatorError("RoPE head dimension must be even")
    half = x.shape[-1] // 2
    return np.concatenate((-x[..., half:], x[..., :half]), axis=-1)


def _yarn_mscale(factor: float, mscale: float = 1.0) -> float:
    return 1.0 if factor <= 1.0 else 0.1 * mscale * math.log(factor) + 1.0


def rope_parameters(config: Mapping[str, Any], layer_type: str) -> tuple[np.ndarray, float]:
    """Return HF-compatible inverse frequencies and attention scaling.

    OLMo 3 uses default RoPE for sliding-attention layers and YaRN for full
    attention layers in the selected Stage 4 profile.
    """
    if layer_type not in {"sliding_attention", "full_attention"}:
        raise OLMo3OperatorError(f"unsupported attention type: {layer_type}")
    hidden = int(config["hidden_size"])
    heads = int(config["num_attention_heads"])
    head_dim = int(config.get("head_dim") or hidden // heads)
    if hidden != heads * head_dim or head_dim % 2:
        raise OLMo3OperatorError("invalid OLMo 3 rotary dimensions")
    scaling = config.get("rope_scaling") or {}
    theta = float(config.get("rope_theta", 500000.0))
    dim = head_dim
    base_freqs = theta ** (np.arange(0, dim, 2, dtype=np.float32) / dim)
    inv_extrapolation = 1.0 / base_freqs
    if layer_type == "sliding_attention":
        return inv_extrapolation, 1.0
    rope_type = scaling.get("rope_type", scaling.get("type", "default"))
    if rope_type == "default":
        return inv_extrapolation, 1.0
    if rope_type != "yarn":
        raise OLMo3OperatorError(f"unsupported full-attention RoPE type: {rope_type}")
    factor = float(scaling.get("factor", 0.0))
    if factor <= 0:
        raise OLMo3OperatorError("YaRN factor must be positive")
    original = scaling.get("original_max_position_embeddings")
    if original is None:
        original = config.get("original_max_position_embeddings")
    if original is None:
        max_positions = int(config.get("max_position_embeddings", 0))
        if max_positions <= 0 or max_positions % factor:
            raise OLMo3OperatorError(
                "YaRN requires original_max_position_embeddings or an exact max_position_embeddings/factor ratio"
            )
        original = int(max_positions / factor)
    original = int(original)
    if original <= 0:
        raise OLMo3OperatorError("YaRN original context length must be positive")
    beta_fast = float(scaling.get("beta_fast") or 32.0)
    beta_slow = float(scaling.get("beta_slow") or 1.0)
    if beta_fast <= 0 or beta_slow <= 0:
        raise OLMo3OperatorError("YaRN beta values must be positive")

    def correction_dim(rotations: float) -> float:
        return dim * math.log(original / (rotations * 2.0 * math.pi)) / (2.0 * math.log(theta))

    low = max(math.floor(correction_dim(beta_fast)), 0)
    high = min(math.ceil(correction_dim(beta_slow)), dim - 1)
    if low == high:
        high += 0.001
    ramp = np.clip((np.arange(dim // 2, dtype=np.float32) - low) / (high - low), 0.0, 1.0)
    extrapolation_factor = 1.0 - ramp
    inv_interpolation = inv_extrapolation / factor
    inv_freq = inv_interpolation * (1.0 - extrapolation_factor) + inv_extrapolation * extrapolation_factor
    attention_factor = float(scaling.get("attention_factor") or _yarn_mscale(
        factor, float(scaling.get("mscale") or 1.0)
    ))
    return inv_freq.astype(np.float32), attention_factor


def apply_rope(
    q: np.ndarray | DeviceTensor, k: np.ndarray | DeviceTensor, position: int,
    inv_freq: np.ndarray | DeviceTensor, attention_factor: float = 1.0,
    backend: Any | None = None,
) -> tuple[np.ndarray | DeviceTensor, np.ndarray | DeviceTensor]:
    if isinstance(q, DeviceTensor) or isinstance(k, DeviceTensor) or isinstance(inv_freq, DeviceTensor):
        if not all(isinstance(value, DeviceTensor) for value in (q, k, inv_freq)):
            raise OLMo3OperatorError("GPU RoPE requires Q, K, and frequencies to be DeviceTensor")
        if backend is None:
            raise OLMo3OperatorError("GPU RoPE requires the owning Vulkan backend")
        operation = getattr(backend, "apply_rope_device", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement resident RoPE")
        if position < 0 or q.ndim != 3 or k.ndim != 3 or inv_freq.ndim != 1 or q.shape[-1] != k.shape[-1] or q.shape[-1] != 2 * inv_freq.shape[0]:
            raise OLMo3OperatorError("RoPE position or tensor dimensions are invalid")
        return operation(q, k, inv_freq, start_position=position, attention_factor=attention_factor)
    if position < 0 or q.shape[-1] != k.shape[-1] or q.shape[-1] != 2 * len(inv_freq):
        raise OLMo3OperatorError("RoPE position or tensor dimensions are invalid")
    if backend is not None:
        operation = getattr(backend, "apply_rope", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement RoPE")
        return operation(
            q, k, inv_freq, start_position=position,
            attention_factor=attention_factor,
        )
    angles = np.asarray(inv_freq, dtype=np.float32) * position
    phase = np.concatenate((angles, angles), axis=0)
    cos = np.cos(phase) * attention_factor
    sin = np.sin(phase) * attention_factor
    return (
        q * cos + rotate_half(q) * sin,
        k * cos + rotate_half(k) * sin,
    )



def apply_rope_sequence(
    q: np.ndarray,
    k: np.ndarray,
    inv_freq: np.ndarray,
    attention_factor: float = 1.0,
    *,
    start_position: int = 0,
    backend: Any | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Apply checkpoint RoPE to all positions in a prompt batch."""
    if isinstance(q, DeviceTensor) or isinstance(k, DeviceTensor) or isinstance(inv_freq, DeviceTensor):
        if not all(isinstance(value, DeviceTensor) for value in (q, k, inv_freq)):
            raise OLMo3OperatorError("GPU sequence RoPE requires Q, K, and frequencies to be DeviceTensor")
        if backend is None:
            raise OLMo3OperatorError("GPU sequence RoPE requires the owning Vulkan backend")
        operation = getattr(backend, "apply_rope_device", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement resident RoPE")
        if (q.ndim != 3 or k.ndim != 3 or q.shape[0] != k.shape[0]
                or q.shape[-1] != k.shape[-1] or inv_freq.ndim != 1
                or q.shape[-1] != 2 * inv_freq.shape[0] or start_position < 0):
            raise OLMo3OperatorError("batched RoPE position or tensor dimensions are invalid")
        return operation(q, k, inv_freq, start_position=start_position, attention_factor=attention_factor)
    if (
        q.ndim != 3 or k.ndim != 3 or q.shape[0] != k.shape[0]
        or q.shape[-1] != k.shape[-1] or q.shape[-1] != 2 * len(inv_freq)
        or start_position < 0
    ):
        raise OLMo3OperatorError("batched RoPE position or tensor dimensions are invalid")
    if backend is not None:
        operation = getattr(backend, "apply_rope", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement RoPE")
        return operation(
            q, k, inv_freq, start_position=start_position,
            attention_factor=attention_factor,
        )
    positions = np.arange(
        start_position, start_position + q.shape[0], dtype=np.float32
    )
    angles = positions[:, None] * np.asarray(inv_freq, dtype=np.float32)[None, :]
    phase = np.concatenate((angles, angles), axis=-1)
    cos = (np.cos(phase) * attention_factor)[:, None, :]
    sin = (np.sin(phase) * attention_factor)[:, None, :]
    return (
        q * cos + rotate_half(q) * sin,
        k * cos + rotate_half(k) * sin,
    )


def silu(x: np.ndarray | DeviceTensor, backend: Any | None = None) -> np.ndarray | DeviceTensor:
    if isinstance(x, DeviceTensor):
        if backend is None:
            raise OLMo3OperatorError("GPU SiLU requires the owning Vulkan backend")
        operation = getattr(backend, "silu_device", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement resident SiLU")
        return operation(x)
    x32 = np.asarray(x, dtype=np.float32)
    if backend is not None:
        operation = getattr(backend, "silu", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement SiLU")
        return operation(x32)
    return x32 / (1.0 + np.exp(-np.clip(x32, -80.0, 80.0)))


def _add(
    left: np.ndarray | DeviceTensor,
    right: np.ndarray | DeviceTensor,
    backend: Any | None = None,
) -> np.ndarray | DeviceTensor:
    if isinstance(left, DeviceTensor) or isinstance(right, DeviceTensor):
        if not isinstance(left, DeviceTensor) or not isinstance(right, DeviceTensor):
            raise OLMo3OperatorError("GPU residual addition requires both inputs to be DeviceTensor")
        if backend is None:
            raise OLMo3OperatorError("GPU residual addition requires the owning Vulkan backend")
        operation = getattr(backend, "add_device", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement resident addition")
        if left.shape != right.shape:
            raise OLMo3OperatorError("GPU residual addition requires identical tensor shapes")
        return operation(left, right)
    if backend is not None:
        operation = getattr(backend, "add", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement tensor addition")
        return operation(left, right)
    return np.add(left, right, dtype=np.float32)


def _multiply(
    left: np.ndarray | DeviceTensor,
    right: np.ndarray | DeviceTensor,
    backend: Any | None = None,
) -> np.ndarray | DeviceTensor:
    if isinstance(left, DeviceTensor) or isinstance(right, DeviceTensor):
        if not isinstance(left, DeviceTensor) or not isinstance(right, DeviceTensor):
            raise OLMo3OperatorError("GPU elementwise multiplication requires both inputs to be DeviceTensor")
        if backend is None:
            raise OLMo3OperatorError("GPU elementwise multiplication requires the owning Vulkan backend")
        operation = getattr(backend, "multiply_device", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement resident multiplication")
        if left.shape != right.shape:
            raise OLMo3OperatorError("GPU elementwise multiplication requires identical tensor shapes")
        return operation(left, right)
    if backend is not None:
        operation = getattr(backend, "multiply", None)
        if not callable(operation):
            raise OLMo3OperatorError("selected Vulkan backend does not implement tensor multiplication")
        return operation(left, right)
    return np.multiply(left, right, dtype=np.float32)


def _linear(x: np.ndarray, weight: np.ndarray, backend: Any | None = None) -> np.ndarray:
    matrix = np.asarray(weight, dtype=np.float32)
    inputs = np.asarray(x, dtype=np.float32)
    if matrix.ndim != 2 or inputs.shape[-1] != matrix.shape[1]:
        raise OLMo3OperatorError(f"linear shape mismatch: {inputs.shape} @ {matrix.shape}")
    if backend is not None:
        return backend.matmul(inputs, matrix.T)
    return np.matmul(inputs, matrix.T)


def grouped_causal_attention(
    query: np.ndarray,
    keys: np.ndarray,
    values: np.ndarray,
    *,
    num_query_heads: int,
    sliding_window: int | None = None,
    backend: Any | None = None,
    query_position: int | None = None,
    key_start_position: int = 0,
) -> np.ndarray:
    """Single-token GQA attention over one contiguous K/V span."""
    return grouped_causal_attention_parts(
        query, ((keys, values),),
        num_query_heads=num_query_heads,
        sliding_window=sliding_window,
        backend=backend,
        query_position=query_position,
        key_start_position=key_start_position,
    )


def grouped_causal_attention_parts(
    query: np.ndarray,
    key_value_parts: tuple[tuple[np.ndarray, np.ndarray], ...],
    *,
    num_query_heads: int,
    sliding_window: int | None = None,
    backend: Any | None = None,
    query_position: int | None = None,
    key_start_position: int = 0,
) -> np.ndarray:
    """GQA attention over chronological K/V spans without concatenating cache data.

    Only the comparatively small attention-score arrays are joined. K/V
    payloads remain in their ring-buffer storage and are consumed span by span.
    """
    parts = tuple(key_value_parts)
    if query.ndim != 2 or not parts:
        raise OLMo3OperatorError("attention requires a query and at least one K/V span")
    first_keys, first_values = parts[0]
    if first_keys.ndim != 3 or first_values.shape != first_keys.shape:
        raise OLMo3OperatorError("attention K/V spans must have [kv_heads,seq,head_dim] layout")
    kv_heads, _, head_dim = first_keys.shape
    if query.shape[1] != head_dim or num_query_heads < 1:
        raise OLMo3OperatorError("attention query/key dimensions do not match")
    if num_query_heads % kv_heads:
        raise OLMo3OperatorError("query heads must be divisible by key/value heads")
    if sliding_window is not None and sliding_window < 1:
        raise OLMo3OperatorError("sliding window must be positive")

    validated: list[tuple[np.ndarray, np.ndarray]] = []
    total_length = 0
    for keys, values in parts:
        if (keys.ndim != 3 or keys.shape != values.shape
                or keys.shape[0] != kv_heads or keys.shape[2] != head_dim):
            raise OLMo3OperatorError("attention K/V span shapes do not match")
        if keys.shape[1]:
            validated.append((keys, values))
            total_length += int(keys.shape[1])
    if total_length < 1:
        raise OLMo3OperatorError("attention requires at least one cached token")

    # The KV ring may expose two chronological spans. Keep the ring data
    # unchanged for the CPU reference; the Vulkan kernel consumes one packed
    # chronological upload and performs all score/softmax/value math on GPU.
    if backend is not None:
        excess = max(0, total_length - sliding_window) if sliding_window is not None else 0
        selected_parts = []
        drop = excess
        for keys_part, values_part in validated:
            length = int(keys_part.shape[1])
            if drop >= length:
                drop -= length
                continue
            if drop:
                keys_part = keys_part[:, drop:, :]
                values_part = values_part[:, drop:, :]
                drop = 0
            selected_parts.append((keys_part, values_part))
        if not selected_parts:
            raise OLMo3OperatorError("attention KV window contains no usable tokens")
        if len(selected_parts) == 1:
            gpu_keys, gpu_values = selected_parts[0]
        else:
            gpu_keys = np.concatenate([part[0] for part in selected_parts], axis=1)
            gpu_values = np.concatenate([part[1] for part in selected_parts], axis=1)
        absolute_key_start = int(key_start_position) + excess
        absolute_query = (
            int(query_position)
            if query_position is not None
            else absolute_key_start + int(gpu_keys.shape[1]) - 1
        )
        operation = getattr(backend, "grouped_attention", None)
        if not callable(operation):
            raise OLMo3OperatorError(
                "selected Vulkan backend does not implement grouped causal attention"
            )
        attended = operation(
            np.asarray(query, dtype=np.float32)[None, ...],
            gpu_keys, gpu_values,
            num_query_heads=num_query_heads,
            query_start_position=absolute_query,
            key_start_position=absolute_key_start,
            sliding_window=sliding_window,
        )
        return np.asarray(attended, dtype=np.float32)[0]

    # Trim the oldest entries across spans while retaining chronological order.
    if sliding_window is not None:
        excess = max(0, total_length - sliding_window)
        trimmed: list[tuple[np.ndarray, np.ndarray]] = []
        for keys, values in validated:
            length = int(keys.shape[1])
            if excess >= length:
                excess -= length
                continue
            if excess:
                keys = keys[:, excess:, :]
                values = values[:, excess:, :]
                excess = 0
            trimmed.append((keys, values))
        validated = trimmed

    repeats = num_query_heads // kv_heads
    grouped_query = np.asarray(query, dtype=np.float32).reshape(
        kv_heads, repeats, head_dim
    )
    # Tiled online softmax keeps only one bounded score/value block resident.
    # It avoids concatenating scores for the complete context and accumulates
    # K/V directly from their FP16 ring storage into FP32 output statistics.
    running_max = np.full((kv_heads, repeats), -np.inf, dtype=np.float32)
    running_sum = np.zeros((kv_heads, repeats), dtype=np.float32)
    running_value = np.zeros((kv_heads, repeats, head_dim), dtype=np.float32)
    scale = 1.0 / math.sqrt(head_dim)
    for keys, values in validated:
        for start in range(0, int(keys.shape[1]), _ATTENTION_KV_TILE_TOKENS):
            stop = min(int(keys.shape[1]), start + _ATTENTION_KV_TILE_TOKENS)
            key_tile = keys[:, start:stop, :]
            value_tile = values[:, start:stop, :]
            scores = np.einsum(
                "hgd,htd->hgt", grouped_query, key_tile,
                optimize=True, dtype=np.float32, casting="unsafe",
            )
            scores *= scale
            tile_max = np.max(scores, axis=-1)
            next_max = np.maximum(running_max, tile_max)
            old_scale = np.exp(running_max - next_max)
            tile_weights = np.exp(scores - next_max[..., None])
            tile_sum = np.sum(tile_weights, axis=-1)
            tile_value = np.einsum(
                "hgt,htd->hgd", tile_weights, value_tile,
                optimize=True, dtype=np.float32, casting="unsafe",
            )
            running_value *= old_scale[..., None]
            running_value += tile_value
            running_sum *= old_scale
            running_sum += tile_sum
            running_max = next_max

    attended = running_value / np.maximum(
        running_sum[..., None], np.finfo(np.float32).tiny
    )
    return attended.reshape(num_query_heads, head_dim)


def grouped_causal_attention_sequence(
    query: np.ndarray,
    keys: np.ndarray,
    values: np.ndarray,
    *,
    num_query_heads: int,
    sliding_window: int | None = None,
    query_tile_tokens: int = 16,
    key_tile_tokens: int = 256,
    cancel_event: Any | None = None,
    query_start_position: int = 0,
    key_start_position: int = 0,
    backend: Any | None = None,
) -> np.ndarray:
    """Causal GQA attention for a query block against a longer prefix.

    The query may represent one prefill chunk while keys/values contain all
    preceding prompt tokens. Absolute positions preserve the causal and
    sliding-window masks across chunk boundaries.
    """
    if (
        query.ndim != 3 or keys.ndim != 3 or values.shape != keys.shape
        or query.shape[2] != keys.shape[2]
    ):
        raise OLMo3OperatorError("batched attention requires [seq,heads,dim] tensors")
    sequence, query_heads, head_dim = query.shape
    key_sequence = int(keys.shape[0])
    kv_heads = keys.shape[1]
    if (
        sequence < 1 or key_sequence < 1 or kv_heads < 1
        or query_heads != num_query_heads
        or query_start_position < 0 or key_start_position < 0
        or query_start_position + sequence > key_start_position + key_sequence
    ):
        raise OLMo3OperatorError("batched attention sequence or absolute positions are invalid")
    if query_heads % kv_heads:
        raise OLMo3OperatorError("query heads must be divisible by key/value heads")
    if sliding_window is not None and sliding_window < 1:
        raise OLMo3OperatorError("sliding window must be positive")
    if query_tile_tokens < 1 or key_tile_tokens < 1:
        raise ValueError("attention tile sizes must be positive")

    if backend is not None:
        operation = getattr(backend, "grouped_attention", None)
        if not callable(operation):
            raise OLMo3OperatorError(
                "selected Vulkan backend does not implement grouped causal attention"
            )
        return operation(
            query,
            np.ascontiguousarray(np.transpose(keys, (1, 0, 2))),
            np.ascontiguousarray(np.transpose(values, (1, 0, 2))),
            num_query_heads=num_query_heads,
            query_start_position=query_start_position,
            key_start_position=key_start_position,
            sliding_window=sliding_window,
        )

    repeats = query_heads // kv_heads
    grouped_query = np.asarray(query, dtype=np.float32).reshape(
        sequence, kv_heads, repeats, head_dim
    )
    output = np.empty((sequence, query_heads, head_dim), dtype=np.float32)
    scale = 1.0 / math.sqrt(head_dim)

    for query_start in range(0, sequence, query_tile_tokens):
        if cancel_event is not None and cancel_event.is_set():
            raise GenerationCancelledError("prefill cancelled during attention")
        query_stop = min(sequence, query_start + query_tile_tokens)
        query_positions = np.arange(
            query_start_position + query_start,
            query_start_position + query_stop,
            dtype=np.int64,
        )
        q_block = grouped_query[query_start:query_stop]
        block_count = query_stop - query_start
        running_max = np.full((block_count, kv_heads, repeats), -np.inf, dtype=np.float32)
        running_sum = np.zeros((block_count, kv_heads, repeats), dtype=np.float32)
        running_value = np.zeros(
            (block_count, kv_heads, repeats, head_dim), dtype=np.float32
        )

        key_limit = min(
            key_sequence, int(query_positions[-1]) - key_start_position + 1
        )
        key_begin = 0
        if sliding_window is not None:
            key_begin = max(
                0,
                int(query_positions[0]) - sliding_window + 1 - key_start_position,
            )
        for key_start in range(key_begin, key_limit, key_tile_tokens):
            key_stop = min(key_limit, key_start + key_tile_tokens)
            key_positions = key_start_position + np.arange(
                key_start, key_stop, dtype=np.int64
            )
            key_tile = keys[key_start:key_stop]
            value_tile = values[key_start:key_stop]
            scores = np.einsum(
                "bhgd,shd->bhgs",
                q_block,
                key_tile,
                optimize=True,
                dtype=np.float32,
                casting="unsafe",
            )
            scores *= scale
            allowed = key_positions[None, :] <= query_positions[:, None]
            if sliding_window is not None:
                allowed &= (
                    key_positions[None, :]
                    >= query_positions[:, None] - sliding_window + 1
                )
            scores = np.where(allowed[:, None, None, :], scores, -np.inf)

            tile_max = np.max(scores, axis=-1)
            next_max = np.maximum(running_max, tile_max)
            old_scale = np.zeros_like(running_sum)
            old_finite = np.isfinite(running_max) & np.isfinite(next_max)
            old_delta = np.zeros_like(running_sum)
            np.subtract(running_max, next_max, out=old_delta, where=old_finite)
            np.exp(old_delta, out=old_scale, where=old_finite)

            tile_weights = np.zeros_like(scores, dtype=np.float32)
            valid_scores = np.isfinite(scores) & np.isfinite(next_max[..., None])
            score_delta = np.zeros_like(scores, dtype=np.float32)
            np.subtract(
                scores,
                next_max[..., None],
                out=score_delta,
                where=valid_scores,
            )
            np.exp(score_delta, out=tile_weights, where=valid_scores)
            tile_sum = np.sum(tile_weights, axis=-1)
            tile_value = np.einsum(
                "bhgs,shd->bhgd",
                tile_weights,
                value_tile,
                optimize=True,
                dtype=np.float32,
                casting="unsafe",
            )
            running_value *= old_scale[..., None]
            running_value += tile_value
            running_sum *= old_scale
            running_sum += tile_sum
            running_max = next_max

        block_output = running_value / np.maximum(
            running_sum[..., None], np.finfo(np.float32).tiny
        )
        output[query_start:query_stop] = block_output.reshape(
            block_count, query_heads, head_dim
        )
    return output


@dataclass
class _LayerKV:
    keys: np.ndarray
    values: np.ndarray
    length: int = 0


class OLMo3KVCache:
    """Lazy per-layer KV buffers with bounded context and SWA ring windows."""

    def __init__(
        self,
        profile: Any,
        *,
        context_tokens: int,
        dtype: Any = np.float16,
    ):
        if context_tokens < 1 or context_tokens > profile.max_context:
            raise ValueError("KV context must be within the model's supported context")
        selected_dtype = np.dtype(dtype)
        if selected_dtype not in {np.dtype(np.float16), np.dtype(np.float32)}:
            raise ValueError("KV cache dtype must be float16 or float32")
        self.profile = profile
        self.context_tokens = context_tokens
        self.dtype = selected_dtype
        self._layers: dict[int, _LayerKV] = {}

    @property
    def nbytes(self) -> int:
        """Bytes allocated by the current K/V arrays, including their growth headroom."""
        return sum(
            int(layer.keys.nbytes + layer.values.nbytes)
            for layer in self._layers.values()
        )

    def can_truncate(self, length: int) -> bool:
        """Whether every layer still physically contains the requested prefix."""
        if not isinstance(length, int) or isinstance(length, bool) or length < 0:
            return False
        if length == 0:
            return True
        if set(self._layers) != set(range(self.profile.layers)):
            return False
        for layer_index, layer in self._layers.items():
            if length > layer.length:
                return False
            kind = self.profile.layer_types[layer_index]
            allocated = int(layer.keys.shape[1])
            # A wrapped sliding-window ring has overwritten the beginning of
            # its current prefix. It can only be reused without rollback.
            if kind == "sliding_attention" and layer.length > allocated and length < layer.length:
                return False
        return True

    def truncate(self, length: int) -> None:
        """Roll every layer back only when all required K/V tokens remain present."""
        if not isinstance(length, int) or isinstance(length, bool) or length < 0:
            raise ValueError("KV cache rollback length must be a non-negative integer")
        if not self.can_truncate(length):
            raise OLMo3OperatorError(
                "requested KV prefix is no longer available in the sliding-window cache"
            )
        if length == 0:
            self._layers.clear()
            return
        for layer in self._layers.values():
            layer.length = length

    def _max_layer_capacity(self, layer_index: int) -> int:
        kind = self.profile.layer_types[layer_index]
        return (
            min(self.context_tokens, self.profile.sliding_window)
            if kind == "sliding_attention" else self.context_tokens
        )

    def _grow_layer(self, layer_index: int, cache: _LayerKV | None, end_position: int) -> _LayerKV:
        maximum = self._max_layer_capacity(layer_index)
        required = min(maximum, max(1, end_position))
        if cache is None:
            shape = (self.profile.kv_heads, required, self.profile.head_dim)
            return _LayerKV(
                np.empty(shape, dtype=self.dtype),
                np.empty(shape, dtype=self.dtype),
            )
        allocated = int(cache.keys.shape[1])
        if required <= allocated:
            return cache
        if cache.length > allocated:
            raise OLMo3OperatorError("cannot grow a wrapped KV ring buffer")
        new_capacity = min(maximum, max(required, allocated * 2))
        shape = (self.profile.kv_heads, new_capacity, self.profile.head_dim)
        keys = np.empty(shape, dtype=self.dtype)
        values = np.empty(shape, dtype=self.dtype)
        if cache.length:
            keys[:, :cache.length, :] = cache.keys[:, :cache.length, :]
            values[:, :cache.length, :] = cache.values[:, :cache.length, :]
        cache.keys = keys
        cache.values = values
        return cache

    def append(self, layer_index: int, position: int, key: np.ndarray, value: np.ndarray):
        if not 0 <= layer_index < self.profile.layers or position != self.length(layer_index):
            raise OLMo3OperatorError("KV cache writes must be sequential and target a valid layer")
        if position >= self.context_tokens:
            raise OLMo3OperatorError("KV cache context capacity exceeded")
        cache = self._grow_layer(
            layer_index, self._layers.get(layer_index), position + 1
        )
        self._layers[layer_index] = cache
        capacity = int(cache.keys.shape[1])
        slot = position % capacity
        cache.keys[:, slot, :] = key.astype(self.dtype, copy=False)
        cache.values[:, slot, :] = value.astype(self.dtype, copy=False)
        cache.length += 1

    def append_many(
        self,
        layer_index: int,
        start_position: int,
        keys: np.ndarray,
        values: np.ndarray,
    ) -> None:
        """Append a prompt's K/V sequence to a layer ring in one array operation."""
        if not 0 <= layer_index < self.profile.layers:
            raise IndexError("KV cache layer index out of range")
        keys = np.asarray(keys)
        values = np.asarray(values)
        expected_tail = (self.profile.kv_heads, self.profile.head_dim)
        if (
            keys.ndim != 3 or values.shape != keys.shape
            or keys.shape[1:] != expected_tail
        ):
            raise OLMo3OperatorError("batched KV tensors have invalid dimensions")
        if start_position != self.length(layer_index):
            raise OLMo3OperatorError("batched KV writes must start at the current layer length")
        token_count = int(keys.shape[0])
        end_position = start_position + token_count
        if end_position > self.context_tokens:
            raise OLMo3OperatorError("KV cache context capacity exceeded")
        if token_count == 0:
            return

        cache = self._grow_layer(
            layer_index, self._layers.get(layer_index), end_position
        )
        self._layers[layer_index] = cache
        capacity = int(cache.keys.shape[1])

        write_start = max(start_position, end_position - capacity)
        source_start = write_start - start_position
        selected_keys = keys[source_start:]
        selected_values = values[source_start:]
        positions = np.arange(write_start, end_position, dtype=np.int64)
        slots = positions % capacity
        cache.keys[:, slots, :] = np.transpose(
            selected_keys.astype(self.dtype, copy=False), (1, 0, 2)
        )
        cache.values[:, slots, :] = np.transpose(
            selected_values.astype(self.dtype, copy=False), (1, 0, 2)
        )
        cache.length = end_position

    def length(self, layer_index: int) -> int:
        cache = self._layers.get(layer_index)
        return 0 if cache is None else cache.length

    def view_parts(
        self, layer_index: int
    ) -> tuple[tuple[np.ndarray, np.ndarray], ...]:
        """Return chronological K/V spans without copying ring-buffer payloads."""
        cache = self._layers.get(layer_index)
        if cache is None or cache.length == 0:
            raise OLMo3OperatorError("KV cache is empty for this layer")
        capacity = cache.keys.shape[1]
        length = min(cache.length, capacity)
        if cache.length <= capacity:
            return ((cache.keys[:, :length, :], cache.values[:, :length, :]),)
        start = cache.length % capacity
        if start == 0:
            return ((cache.keys, cache.values),)
        return (
            (cache.keys[:, start:, :], cache.values[:, start:, :]),
            (cache.keys[:, :start, :], cache.values[:, :start, :]),
        )

    def view(self, layer_index: int) -> tuple[np.ndarray, np.ndarray]:
        """Return one chronological K/V array pair for compatibility callers."""
        parts = self.view_parts(layer_index)
        if len(parts) == 1:
            return parts[0]
        return (
            np.concatenate([keys for keys, _ in parts], axis=1),
            np.concatenate([values for _, values in parts], axis=1),
        )



class OLMo3CPUReferenceGraph:
    """One-token CPU graph for exact OLMo 3 decoder-layer semantics."""

    def __init__(
        self,
        model: Any,
        *,
        context_tokens: int,
        backend: Any | None = None,
        kv_dtype: Any = np.float16,
    ):
        self.model = model
        self.profile = model.profile
        self.context_tokens = context_tokens
        self.backend = backend
        self.kv_dtype = np.dtype(kv_dtype)
        config = model.checkpoint.config
        scaling = config.get("rope_scaling")
        if config.get("hidden_act", "silu") != "silu":
            raise OLMo3OperatorError("native Stage 4 graph requires hidden_act=silu")
        if config.get("qk_norm_mode") != "full_projection":
            raise OLMo3OperatorError("native Stage 4 graph requires qk_norm_mode=full_projection")
        if not isinstance(scaling, dict) or scaling.get("rope_type", scaling.get("type")) != "yarn":
            raise OLMo3OperatorError("native Stage 4 graph requires YaRN on full-attention layers")
        if float(scaling.get("factor", 0.0)) != 8.0 or float(config.get("rope_theta", 0.0)) != 500000.0:
            raise OLMo3OperatorError("unsupported Stage 4 YaRN factor or RoPE theta")
        self.kv = OLMo3KVCache(
            self.profile, context_tokens=context_tokens, dtype=self.kv_dtype
        )
        self._rope = {
            kind: rope_parameters(model.checkpoint.config, kind)
            for kind in set(self.profile.layer_types)
        }
        self._position = 0

    def _project(self, x: np.ndarray, weights: Mapping[str, np.ndarray], name: str) -> np.ndarray:
        streamed_linear = getattr(self.model, "linear", None)
        if callable(streamed_linear):
            result = streamed_linear(name, x, backend=self.backend)
        else:
            result = _linear(x, weights[name], self.backend)
        if name.startswith("model.layers.") and ".self_attn." in name:
            if self.model.checkpoint.config.get("attention_bias", False):
                bias_name = name.removesuffix(".weight") + ".bias"
                if bias_name not in weights:
                    raise OLMo3OperatorError(f"checkpoint is missing attention bias: {bias_name}")
                bias = np.asarray(weights[bias_name], dtype=np.float32)
                result = (
                    self.backend.add_bias(result, bias)
                    if self.backend is not None else result + bias
                )
        return result

    def _project_many(
        self,
        x: np.ndarray,
        weights: Mapping[str, np.ndarray],
        names: tuple[str, ...],
    ) -> tuple[np.ndarray, ...]:
        """Fuse projections with a shared input when the native model supports it."""
        linear_many = getattr(self.model, "linear_many", None)
        if callable(linear_many):
            results = tuple(linear_many(names, x, backend=self.backend))
            if len(results) != len(names):
                raise OLMo3OperatorError(
                    "fused projection backend returned an unexpected output count"
                )
            adjusted = []
            for name, result in zip(names, results):
                if name.startswith("model.layers.") and ".self_attn." in name:
                    if self.model.checkpoint.config.get("attention_bias", False):
                        bias_name = name.removesuffix(".weight") + ".bias"
                        if bias_name not in weights:
                            raise OLMo3OperatorError(
                                f"checkpoint is missing attention bias: {bias_name}"
                            )
                        bias = np.asarray(weights[bias_name], dtype=np.float32)
                        result = (
                            self.backend.add_bias(result, bias)
                            if self.backend is not None else result + bias
                        )
                adjusted.append(result)
            return tuple(adjusted)
        return tuple(self._project(x, weights, name) for name in names)

    def prefill_tokens(
        self,
        token_ids: Iterable[int],
        *,
        cancel_event: Any | None = None,
        progress_callback: Callable[[Mapping[str, Any]], None] | None = None,
    ) -> np.ndarray:
        """Process a prompt in bounded chunks so MLP activations do not scale with full context."""
        ids = tuple(int(token_id) for token_id in token_ids)
        if not ids:
            raise OLMo3OperatorError("prefill requires at least one token")
        start_position = int(self._position)
        if start_position < 0 or start_position + len(ids) > self.context_tokens:
            raise OLMo3OperatorError("prompt exceeds the configured context budget")
        if any(self.kv.length(index) != start_position for index in range(self.profile.layers)):
            if start_position != 0 or self.kv.nbytes:
                raise OLMo3OperatorError("prefill cannot continue from an incomplete KV cache")
        if len(ids) > self.context_tokens:
            raise OLMo3OperatorError("prompt exceeds the configured context budget")
        if _PREFILL_CHUNK_TOKENS < 1:
            raise OLMo3OperatorError("prefill chunk size must be positive")
        try:
            if cancel_event is not None and cancel_event.is_set():
                raise GenerationCancelledError("prefill cancelled before embedding gather")
            embedding_rows = getattr(self.model, "embedding_rows", None)
            if callable(embedding_rows):
                hidden = embedding_rows(ids)
            else:
                hidden = np.stack([
                    self.model.embedding_row(token_id) for token_id in ids
                ])
            hidden = np.asarray(hidden, dtype=np.float32).copy()
            if hidden.shape != (len(ids), self.profile.hidden_size):
                raise OLMo3OperatorError(
                    f"embedding batch returned an invalid shape: {hidden.shape}"
                )

            profile = self.profile
            chunk_tokens = int(_PREFILL_CHUNK_TOKENS)
            for layer_index in range(profile.layers):
                if cancel_event is not None and cancel_event.is_set():
                    raise GenerationCancelledError("prefill cancelled between transformer layers")
                weights = self.model.layer(layer_index)
                prefix = f"model.layers.{layer_index}."
                attn = prefix + "self_attn."
                kind = profile.layer_types[layer_index]
                inv_freq, attention_factor = self._rope[kind]

                # Keep only the layer's K/V sequence (FP16) across chunks. The
                # large Q/O and especially gate/up activations are materialized
                # only for one chunk at a time, keeping peak host memory bounded.
                keys_full = np.empty(
                    (len(ids), profile.kv_heads, profile.head_dim),
                    dtype=self.kv_dtype,
                )
                values_full = np.empty_like(keys_full)
                for start in range(0, len(ids), chunk_tokens):
                    if cancel_event is not None and cancel_event.is_set():
                        raise GenerationCancelledError("prefill cancelled during K/V projection")
                    stop = min(len(ids), start + chunk_tokens)
                    chunk_hidden = hidden[start:stop]
                    k_projected, v_projected = self._project_many(
                        chunk_hidden, weights, (
                            attn + "k_proj.weight",
                            attn + "v_proj.weight",
                        ),
                    )
                    k = rms_norm(
                        k_projected,
                        weights[attn + "k_norm.weight"],
                        profile.rms_norm_eps, backend=self.backend,
                    ).reshape(stop - start, profile.kv_heads, profile.head_dim)
                    v = v_projected.reshape(
                        stop - start, profile.kv_heads, profile.head_dim
                    )
                    _, k = apply_rope_sequence(
                        k, k, inv_freq, attention_factor,
                        start_position=start_position + start,
                        backend=self.backend,
                    )
                    keys_full[start:stop] = k.astype(self.kv_dtype, copy=False)
                    values_full[start:stop] = v.astype(self.kv_dtype, copy=False)

                past_parts = (
                    self.kv.view_parts(layer_index) if start_position else ()
                )
                past_tokens = sum(int(keys.shape[1]) for keys, _ in past_parts)
                if past_parts:
                    past_keys = np.concatenate(
                        [np.transpose(keys, (1, 0, 2)) for keys, _ in past_parts],
                        axis=0,
                    )
                    past_values = np.concatenate(
                        [np.transpose(values, (1, 0, 2)) for _, values in past_parts],
                        axis=0,
                    )
                    attention_keys = np.concatenate((past_keys, keys_full), axis=0)
                    attention_values = np.concatenate((past_values, values_full), axis=0)
                else:
                    attention_keys = keys_full
                    attention_values = values_full
                key_start_position = start_position - past_tokens

                next_hidden = np.empty_like(hidden)
                for start in range(0, len(ids), chunk_tokens):
                    if cancel_event is not None and cancel_event.is_set():
                        raise GenerationCancelledError("prefill cancelled during transformer chunk")
                    stop = min(len(ids), start + chunk_tokens)
                    chunk_hidden = hidden[start:stop]
                    q_projected = self._project(
                        chunk_hidden, weights, attn + "q_proj.weight"
                    )
                    q = rms_norm(
                        q_projected,
                        weights[attn + "q_norm.weight"],
                        profile.rms_norm_eps, backend=self.backend,
                    ).reshape(
                        stop - start, profile.attention_heads, profile.head_dim
                    )
                    q, _ = apply_rope_sequence(
                        q, q, inv_freq, attention_factor,
                        start_position=start_position + start,
                        backend=self.backend,
                    )
                    context = grouped_causal_attention_sequence(
                        q,
                        attention_keys,
                        attention_values,
                        num_query_heads=profile.attention_heads,
                        sliding_window=(
                            profile.sliding_window if kind == "sliding_attention" else None
                        ),
                        cancel_event=cancel_event,
                        query_start_position=start_position + start,
                        key_start_position=key_start_position,
                        backend=self.backend,
                    ).reshape(stop - start, profile.hidden_size)

                    attention_output = self._project(
                        context, weights, attn + "o_proj.weight"
                    )
                    attention_output = rms_norm(
                        attention_output,
                        weights[prefix + "post_attention_layernorm.weight"],
                        profile.rms_norm_eps, backend=self.backend,
                    )
                    residual = _add(chunk_hidden, attention_output, self.backend)

                    gate_projected, up = self._project_many(
                        residual, weights, (
                            prefix + "mlp.gate_proj.weight",
                            prefix + "mlp.up_proj.weight",
                        ),
                    )
                    mlp_output = self._project(
                        _multiply(silu(gate_projected, backend=self.backend), up, self.backend),
                        weights,
                        prefix + "mlp.down_proj.weight",
                    )
                    mlp_output = rms_norm(
                        mlp_output,
                        weights[prefix + "post_feedforward_layernorm.weight"],
                        profile.rms_norm_eps, backend=self.backend,
                    )
                    next_hidden[start:stop] = _add(residual, mlp_output, self.backend)

                    if progress_callback is not None:
                        progress_callback({
                            "phase": "prefill",
                            "detail": (
                                f"Layer {layer_index + 1}/{profile.layers}: "
                                f"processed prompt chunk through token {stop}/{len(ids)}"
                            ),
                            "prompt_tokens": start_position + len(ids),
                            "processed_prompt_tokens": start_position + stop,
                            "generated_tokens": 0,
                        })
                self.kv.append_many(layer_index, start_position, keys_full, values_full)
                hidden = next_hidden
                del keys_full, values_full
                if progress_callback is not None:
                    progress_callback({
                        "phase": "prefill",
                        "detail": f"Completed transformer layer {layer_index + 1}/{profile.layers}",
                        "prompt_tokens": len(ids),
                        "processed_prompt_tokens": len(ids),
                        "generated_tokens": 0,
                        "layer_index": layer_index,
                        "layers_total": profile.layers,
                    })
                if cancel_event is not None and cancel_event.is_set():
                    raise GenerationCancelledError(
                        "prefill cancelled between transformer layers"
                    )

            hidden = rms_norm(
                hidden, self.model.final_norm(), profile.rms_norm_eps,
                backend=self.backend,
            )
            self._position = start_position + len(ids)
            return hidden
        except Exception:
            self.reset()
            raise

    def forward_token(self, token_id: int, position: int) -> np.ndarray:
        try:
            return self._forward_token_impl(token_id, position)
        except Exception:
            # A failure midway through the layer stack leaves some layer KV
            # buffers advanced; discard the whole request state before reuse.
            self.reset()
            raise

    def _forward_token_impl(self, token_id: int, position: int) -> np.ndarray:
        if position != self._position:
            raise OLMo3OperatorError("forward_token positions must be sequential")
        hidden = self.model.embedding_row(token_id).reshape(1, -1).astype(np.float32, copy=True)
        profile = self.profile
        for layer_index in range(profile.layers):
            weights = self.model.layer(layer_index)
            prefix = f"model.layers.{layer_index}."
            attn = prefix + "self_attn."
            residual = hidden
            q_projected, k_projected, v_projected = self._project_many(
                hidden, weights, (
                    attn + "q_proj.weight",
                    attn + "k_proj.weight",
                    attn + "v_proj.weight",
                ),
            )
            q = rms_norm(
                q_projected, weights[attn + "q_norm.weight"], profile.rms_norm_eps,
                backend=self.backend,
            ).reshape(profile.attention_heads, profile.head_dim)
            k = rms_norm(
                k_projected, weights[attn + "k_norm.weight"], profile.rms_norm_eps,
                backend=self.backend,
            ).reshape(profile.kv_heads, profile.head_dim)
            v = v_projected.reshape(profile.kv_heads, profile.head_dim)
            kind = profile.layer_types[layer_index]
            inv_freq, attention_factor = self._rope[kind]
            q, k = apply_rope(
                q, k, position, inv_freq, attention_factor, backend=self.backend
            )
            self.kv.append(layer_index, position, k, v)
            key_value_parts = self.kv.view_parts(layer_index)
            context = grouped_causal_attention_parts(
                q, key_value_parts, num_query_heads=profile.attention_heads,
                sliding_window=profile.sliding_window if kind == "sliding_attention" else None,
                backend=self.backend,
                query_position=position,
                key_start_position=max(
                    0,
                    position + 1 - (
                        min(self.context_tokens, profile.sliding_window)
                        if kind == "sliding_attention" else self.context_tokens
                    ),
                ),
            ).reshape(1, profile.hidden_size)
            attention_output = self._project(context, weights, attn + "o_proj.weight")
            attention_output = rms_norm(
                attention_output, weights[prefix + "post_attention_layernorm.weight"],
                profile.rms_norm_eps, backend=self.backend,
            )
            hidden = _add(residual, attention_output, self.backend)

            residual = hidden
            gate_projected, up = self._project_many(
                hidden, weights, (
                    prefix + "mlp.gate_proj.weight",
                    prefix + "mlp.up_proj.weight",
                ),
            )
            gate = silu(gate_projected, backend=self.backend)
            mlp_output = self._project(
                _multiply(gate, up, self.backend),
                weights, prefix + "mlp.down_proj.weight",
            )
            mlp_output = rms_norm(
                mlp_output, weights[prefix + "post_feedforward_layernorm.weight"],
                profile.rms_norm_eps, backend=self.backend,
            )
            hidden = _add(residual, mlp_output, self.backend)
        hidden = rms_norm(
            hidden, self.model.final_norm(), profile.rms_norm_eps,
            backend=self.backend,
        )
        self._position += 1
        return hidden

    def logits(self, hidden: np.ndarray, *, vocab_tile: int | None = None) -> np.ndarray:
        """Project vocabulary with CPU-sized tiles or larger GPU dispatch-efficient tiles."""
        if vocab_tile is None:
            vocab_tile = 2048 if self.backend is None else 8192
        if vocab_tile < 1:
            raise ValueError("vocab_tile must be positive")
        config = self.model.checkpoint.config
        output_vocab_size = int(self.model.output_vocab_size)
        vocab_size = min(int(config.get("true_vocab_size") or config.get("vocab_size") or output_vocab_size),
                         output_vocab_size)
        output = np.empty(vocab_size, dtype=np.float32)
        for start in range(0, vocab_size, vocab_tile):
            end = min(vocab_size, start + vocab_tile)
            hidden32 = hidden.astype(np.float32)
            model_id = str(getattr(self.model.checkpoint, "model_id", "native-model"))
            tensor_name = getattr(
                self.model, "output_vocab_tensor_name", "output-vocabulary"
            )
            # Share one full-model cache admission policy with transformer layers.
            cache_key = (model_id, tensor_name, start, end)
            weight_shape = (int(hidden32.shape[-1]), end - start)
            weight_format = getattr(self.model, "projection_weight_format", "bfloat16")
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
            cached_has = (
                getattr(self.backend, cache_has_name, None)
                if self.backend is not None and cache_has_name else None
            )
            cached_matmul = (
                getattr(self.backend, cache_matmul_name, None)
                if self.backend is not None and cache_matmul_name else None
            )
            tile_logits = None
            if (
                callable(cached_has) and callable(cached_matmul)
                and cached_has(cache_key, weight_shape, left_rows=hidden32.shape[0])
            ):
                tile_logits = cached_matmul(
                    hidden32, weight_shape, cache_key=cache_key
                )
            if tile_logits is None:
                output_rows = self.model.output_rows(start, end)
                if (
                    output_rows.dtype == np.uint16
                    and weight_format == "int8"
                    and self.backend is not None
                    and callable(getattr(self.backend, "matmul_int8_weighted", None))
                ):
                    tile_logits = self.backend.matmul_int8_weighted(
                        hidden32,
                        output_rows.T,
                        cache_key=cache_key,
                        cache_model_bytes=int(getattr(
                            self.model, "device_projection_cache_bytes_int8",
                            output_rows.size + (end - start) * 4,
                        )),
                    )
                elif output_rows.dtype == np.uint16:
                    bf16_matmul = (
                        getattr(self.backend, "matmul_bf16_weighted", None)
                        if self.backend is not None else None
                    )
                    if callable(bf16_matmul):
                        tile_logits = bf16_matmul(
                            hidden32,
                            output_rows.T,
                            cache_key=cache_key,
                            cache_model_bytes=int(getattr(
                                self.model, "device_projection_cache_bytes_bf16",
                                getattr(self.model, "output_vocab_projection_bytes_bf16", output_rows.size * 2),
                            )),
                        )
                    else:
                        output32 = (
                            output_rows.astype(np.uint32, copy=False) << 16
                        ).view(np.float32)
                        tile_logits = (
                            np.matmul(hidden32, output32.T)
                            if self.backend is None
                            else self.backend.matmul(hidden32, output32.T)
                        )
                elif self.backend is None:
                    tile_logits = np.matmul(hidden32, output_rows.T)
                else:
                    tile_logits = self.backend.matmul(hidden32, output_rows.T)
            output[start:end] = tile_logits.reshape(-1)
        return output

    @staticmethod
    def _sample(
        logits: np.ndarray,
        *,
        temperature: float,
        top_k: int,
        top_p: float,
        rng: np.random.Generator,
        repeat_token_ids: list[int] | None = None,
        repeat_penalty: float = 1.0,
        backend: Any | None = None,
    ) -> int:
        raw_values = np.asarray(logits)
        values = np.asarray(raw_values, dtype=np.float32)
        owns_values = not np.shares_memory(values, raw_values)
        if values.ndim != 1 or values.size == 0:
            raise OLMo3OperatorError("sampling requires a non-empty one-dimensional logits array")
        if temperature < 0 or top_k < 0 or not 0 < top_p <= 1 or repeat_penalty <= 0:
            raise ValueError("temperature/top_k/top_p/repeat_penalty sampling parameters are invalid")
        if backend is not None:
            operation = getattr(backend, "sample_logits", None)
            if not callable(operation):
                raise OLMo3OperatorError(
                    "selected Vulkan backend does not implement GPU token sampling"
                )
            random_value = 0.5 if temperature == 0 else float(rng.random())
            return operation(
                values,
                temperature=temperature,
                top_k=top_k,
                top_p=top_p,
                repeat_token_ids=repeat_token_ids,
                repeat_penalty=repeat_penalty,
                random_value=random_value,
            )

        repeated = {
            token_id for token_id in (repeat_token_ids or ())
            if 0 <= token_id < values.size
        }
        if repeated and repeat_penalty != 1.0:
            if not owns_values:
                values = values.copy()
                owns_values = True
            for token_id in repeated:
                if values[token_id] < 0:
                    values[token_id] *= repeat_penalty
                else:
                    values[token_id] /= repeat_penalty

        if temperature == 0:
            return int(np.argmax(values))

        # Make exactly one working copy when needed, then scale it in place.
        # This avoids a second full-vocabulary allocation when repeat penalties
        # already required a copy.
        if not owns_values:
            values = values.copy()
        values /= temperature
        candidate_ids = None
        if top_k and top_k < values.size:
            # Compact to the K candidates instead of allocating a full-vocabulary
            # boolean mask and retaining K-sized values in a vocabulary array.
            candidate_ids = np.argpartition(values, -top_k)[-top_k:]
            values = values[candidate_ids]

        values -= np.max(values)
        probabilities = np.exp(values)
        probabilities /= probabilities.sum()
        if top_p < 1:
            # If Top-K is active this sort is limited to K entries, not vocab size.
            order = np.argsort(probabilities)[::-1]
            cumulative = np.cumsum(probabilities[order])
            remove = cumulative - probabilities[order] >= top_p
            probabilities[order[remove]] = 0.0
            probabilities /= probabilities.sum()

        selected = int(rng.choice(values.size, p=probabilities))
        return selected if candidate_ids is None else int(candidate_ids[selected])

    def generate(
        self,
        prompt: str,
        *,
        max_new_tokens: int = 128,
        temperature: float = 0.7,
        top_k: int = 50,
        top_p: float = 0.95,
        seed: int | None = None,
        repeat_penalty: float = 1.0,
        repeat_last_n: int = 64,
        stop: list[str] | None = None,
        cancel_event: Any | None = None,
        progress_callback: Callable[[Mapping[str, Any]], None] | None = None,
        token_callback: Callable[[str], None] | None = None,
        prompt_token_ids: Iterable[int] | None = None,
        reuse_prefix_tokens: int = 0,
    ) -> str:
        """Generate text with cooperative cancellation, progress and incremental text output."""
        def report(phase: str, detail: str, **metrics: int) -> None:
            if progress_callback is not None:
                progress_callback({"phase": phase, "detail": detail, **metrics})

        def check_cancelled() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise GenerationCancelledError("generation cancelled by caller")

        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        if max_new_tokens < 0:
            raise ValueError("max_new_tokens cannot be negative")
        if (
            not isinstance(reuse_prefix_tokens, int)
            or isinstance(reuse_prefix_tokens, bool)
            or reuse_prefix_tokens < 0
        ):
            raise ValueError("reuse_prefix_tokens must be a non-negative integer")
        self.last_generated_token_ids = ()
        if repeat_penalty <= 0 or repeat_last_n < -1:
            raise ValueError("repeat_penalty must be positive and repeat_last_n must be -1 or non-negative")
        stop_sequences = [item for item in (stop or []) if isinstance(item, str) and item]
        streamed_text = ""

        def emit_stream_text(decoded_text: str, *, final: bool = False) -> None:
            nonlocal streamed_text
            if token_callback is None or not isinstance(decoded_text, str):
                return
            holdback = max((len(marker) for marker in stop_sequences), default=1) - 1
            safe_end = len(decoded_text) if final else max(0, len(decoded_text) - holdback)
            safe_text = decoded_text[:safe_end]
            # Never send text that would revise an already emitted prefix.
            if not safe_text.startswith(streamed_text):
                return
            fragment = safe_text[len(streamed_text):]
            if fragment:
                token_callback(fragment)
                streamed_text = safe_text

        stream_decoder = None
        stream_decoded_text = ""

        if max_new_tokens == 0:
            report("complete", "No output tokens requested", prompt_tokens=0,
                   processed_prompt_tokens=0, generated_tokens=0)
            return ""
        report("tokenizing", "Counting prompt tokens", prompt_tokens=0,
               processed_prompt_tokens=0, generated_tokens=0)
        check_cancelled()
        prompt_ids = (
            self.model.checkpoint.encode(prompt)
            if prompt_token_ids is None
            else [int(token_id) for token_id in prompt_token_ids]
        )
        if not prompt_ids:
            raise OLMo3OperatorError("tokenizer produced an empty prompt")
        if len(prompt_ids) + max_new_tokens > self.context_tokens:
            raise OLMo3OperatorError(
                f"prompt plus generation ({len(prompt_ids) + max_new_tokens}) exceeds "
                f"the configured context budget ({self.context_tokens})"
            )
        if token_callback is not None:
            tokenizer_factory = getattr(self.model.checkpoint, "tokenizer", None)
            if callable(tokenizer_factory):
                try:
                    tokenizer = tokenizer_factory()
                    decoder_factory = getattr(tokenizer, "decode_stream", None)
                    if callable(decoder_factory):
                        # DecodeStream needs the prompt IDs for decoders whose
                        # first continuation token depends on left context.
                        stream_decoder = decoder_factory(
                            ids=prompt_ids, skip_special_tokens=True
                        )
                except Exception:
                    # Tokenizer.decode below remains the compatibility fallback.
                    stream_decoder = None
        if (
            reuse_prefix_tokens > 0
            and reuse_prefix_tokens < len(prompt_ids)
            and reuse_prefix_tokens <= self._position
            and self.kv.can_truncate(reuse_prefix_tokens)
        ):
            self.kv.truncate(reuse_prefix_tokens)
            self._position = reuse_prefix_tokens
        else:
            # A complete-prefix match has no next-token hidden state to sample
            # from; restart safely rather than inventing logits from KV alone.
            reuse_prefix_tokens = 0
            self.reset()
        report(
            "prefill",
            (
                f"Reusing {reuse_prefix_tokens} verified cached prompt tokens; "
                "processing only the new suffix"
                if reuse_prefix_tokens else "Processing conversation context"
            ),
            prompt_tokens=len(prompt_ids),
            processed_prompt_tokens=reuse_prefix_tokens,
            generated_tokens=0,
        )
        rng = np.random.default_rng(seed)
        logits = None
        try:
            check_cancelled()
            hidden_states = self.prefill_tokens(
                prompt_ids[reuse_prefix_tokens:], cancel_event=cancel_event,
                progress_callback=progress_callback,
            )
            check_cancelled()
            # Only the last prefilled position supplies the first generation logits.
            logits = self.logits(hidden_states[-1:])
            report("prefill", "Prompt context and KV cache ready",
                   prompt_tokens=len(prompt_ids), processed_prompt_tokens=len(prompt_ids),
                   generated_tokens=0)
            eos_value = self.model.checkpoint.config.get("eos_token_id")
            eos_ids = set(eos_value if isinstance(eos_value, list) else [eos_value])
            generated: list[int] = []
            for index in range(max_new_tokens):
                check_cancelled()
                assert logits is not None
                if repeat_last_n == -1:
                    repeated = prompt_ids + generated
                elif repeat_last_n:
                    generated_tail = generated[-repeat_last_n:]
                    prompt_count = max(0, repeat_last_n - len(generated_tail))
                    repeated = (
                        prompt_ids[-prompt_count:] + generated_tail
                        if prompt_count else generated_tail
                    )
                else:
                    repeated = []
                token_id = self._sample(
                    logits, temperature=temperature, top_k=top_k, top_p=top_p, rng=rng,
                    repeat_token_ids=repeated, repeat_penalty=repeat_penalty,
                    backend=self.backend,
                )
                generated.append(token_id)
                report("generating", "Generating response tokens",
                       prompt_tokens=len(prompt_ids), processed_prompt_tokens=len(prompt_ids),
                       generated_tokens=len(generated))
                if token_id in eos_ids:
                    break
                if stream_decoder is not None:
                    piece = stream_decoder.step(token_id)
                    if isinstance(piece, str):
                        stream_decoded_text += piece
                    decoded_for_stop = stream_decoded_text
                elif token_callback is not None or stop_sequences:
                    # The compiled HF tokenizer has no incremental decoder. Re-decoding
                    # the entire generated prefix on every token is quadratic work.
                    # With no stop strings, decode once for the first visible token and
                    # then in small groups; stop matching still checks every token.
                    should_decode = bool(stop_sequences) or (
                        token_callback is not None
                        and (
                            len(generated) == 1
                            or len(generated) % _STREAM_DECODE_INTERVAL == 0
                        )
                    )
                    if should_decode:
                        decoded_for_stop = self.model.checkpoint.decode(
                            generated, skip_special_tokens=True
                        )
                        stream_decoded_text = decoded_for_stop
                    else:
                        decoded_for_stop = stream_decoded_text
                else:
                    decoded_for_stop = ""
                stop_positions = [
                    decoded_for_stop.find(marker)
                    for marker in stop_sequences if marker in decoded_for_stop
                ]
                if stop_positions:
                    emit_stream_text(decoded_for_stop[:min(stop_positions)], final=True)
                    break
                if token_callback is not None:
                    emit_stream_text(decoded_for_stop)
                if index + 1 < max_new_tokens:
                    check_cancelled()
                    position = len(prompt_ids) + index
                    hidden = self.forward_token(token_id, position)
                    logits = self.logits(hidden)
            check_cancelled()
            decoded = (
                stream_decoded_text
                if stream_decoder is not None
                else self.model.checkpoint.decode(generated, skip_special_tokens=True)
            )
            stop_positions = [decoded.find(marker) for marker in stop_sequences if marker in decoded]
            if stop_positions:
                decoded = decoded[:min(stop_positions)]
            emit_stream_text(decoded, final=True)
            self.last_generated_token_ids = tuple(generated)
            report("complete", "Response complete",
                   prompt_tokens=len(prompt_ids), processed_prompt_tokens=len(prompt_ids),
                   generated_tokens=len(generated))
            return decoded
        except GenerationCancelledError:
            self.reset()
            report("cancelled", "Generation stopped",
                   prompt_tokens=len(prompt_ids), processed_prompt_tokens=0, generated_tokens=0)
            raise

    def reset(self):
        self.kv = OLMo3KVCache(
            self.profile, context_tokens=self.context_tokens, dtype=self.kv_dtype
        )
        self._position = 0
        self.last_generated_token_ids = ()


