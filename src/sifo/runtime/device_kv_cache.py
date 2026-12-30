"""Bounded GPU-resident OLMo KV cache with incremental host-to-device staging.

The complete model remains in SQLite/RAM. This cache allocates only the active
KV working set on Vulkan and uploads newly appended tokens directly into their
per-head slots. Existing KV pages are never read back to host between tokens.
"""
from __future__ import annotations

from threading import RLock
from typing import Any

import numpy as np

from sifo.runtime.device_tensor import DeviceTensor


class DeviceKVCacheError(RuntimeError):
    """Invalid KV-cache request or device-memory admission failure."""


class DeviceKVCache:
    """Fixed-capacity, append-only KV cache stored in Vulkan buffers.

    Keys and values use FP16 [kv_heads, capacity, head_dim] layout, matching
    the Vulkan grouped-attention kernel. Input batches use [tokens, kv_heads,
    head_dim]. Only the newly appended batch is staged from host RAM.
    """

    def __init__(self, backend: Any, *, kv_heads: int, capacity: int,
                 head_dim: int, max_bytes: int | None = None) -> None:
        if min(int(kv_heads), int(capacity), int(head_dim)) < 1:
            raise DeviceKVCacheError("KV cache dimensions must be positive")
        self.backend = backend
        self.kv_heads, self.capacity, self.head_dim = (
            int(kv_heads), int(capacity), int(head_dim)
        )
        self.dtype = np.dtype(np.float16)
        self.bytes_per_tensor = self.kv_heads * self.capacity * self.head_dim * 2
        self.total_bytes = self.bytes_per_tensor * 2
        # Vulkan storage bindings are limited per buffer, not per allocation.
        # Reject unsupported layouts before allocating either half of the cache.
        binding_limit = int(getattr(backend, "safe_binding_bytes", 0) or 0)
        if binding_limit and self.bytes_per_tensor > binding_limit:
            raise DeviceKVCacheError(
                f"each KV buffer requires {self.bytes_per_tensor} bytes; "
                f"Vulkan storage-binding limit is {binding_limit}"
            )
        # The attention shader loads packed pairs of FP16 values as u32.
        if self.bytes_per_tensor % 4:
            raise DeviceKVCacheError(
                "KV buffer byte length must be divisible by 4 for packed FP16 attention"
            )
        if max_bytes is not None and self.total_bytes > int(max_bytes):
            raise DeviceKVCacheError(
                f"KV cache requires {self.total_bytes} bytes; device budget is {int(max_bytes)}"
            )
        self._lock = RLock()
        self.length = 0
        self._closed = False
        try:
            self.keys = backend._tensor_factory.empty(
                (self.kv_heads, self.capacity, self.head_dim), self.dtype,
                label="sifo-kv-keys",
            )
            try:
                self.values = backend._tensor_factory.empty(
                    (self.kv_heads, self.capacity, self.head_dim), self.dtype,
                    label="sifo-kv-values",
                )
            except Exception:
                self.keys.close()
                raise
        except Exception as exc:
            raise DeviceKVCacheError(
                f"cannot allocate Vulkan KV working set ({self.total_bytes} bytes): {exc}"
            ) from exc

    def append(self, keys: Any, values: Any) -> tuple[int, int]:
        """Append matching [tokens, kv_heads, head_dim] floating-point arrays."""
        key_array, value_array = np.asarray(keys), np.asarray(values)
        if (key_array.ndim != 3 or value_array.shape != key_array.shape
                or tuple(key_array.shape[1:]) != (self.kv_heads, self.head_dim)
                or key_array.dtype.kind != "f" or value_array.dtype.kind != "f"):
            raise DeviceKVCacheError(
                "KV append expects matching floating [tokens, kv_heads, head_dim] arrays"
            )
        key_array = np.ascontiguousarray(key_array.transpose(1, 0, 2), dtype=np.float16)
        value_array = np.ascontiguousarray(value_array.transpose(1, 0, 2), dtype=np.float16)
        count = int(key_array.shape[1])
        if count < 1:
            raise DeviceKVCacheError("KV append batch must contain at least one token")
        with self._lock:
            if self._closed:
                raise DeviceKVCacheError("KV cache is closed")
            start, end = self.length, self.length + count
            if end > self.capacity:
                raise DeviceKVCacheError(
                    f"KV context capacity exceeded: requested {end}, capacity {self.capacity}; "
                    "reset or create a larger cache before appending"
                )
            stride = self.head_dim * 2
            try:
                for head in range(self.kv_heads):
                    offset = (head * self.capacity + start) * stride
                    self.backend.queue.write_buffer(
                        self.keys.buffer, offset, key_array[head].tobytes(order="C")
                    )
                    self.backend.queue.write_buffer(
                        self.values.buffer, offset, value_array[head].tobytes(order="C")
                    )
            except Exception as exc:
                raise DeviceKVCacheError(
                    f"Vulkan KV append failed at logical position {start}: {exc}"
                ) from exc
            self.length = end
            return start, end

    def attend(self, query: DeviceTensor, *, num_query_heads: int,
               query_start_position: int, key_start_position: int = 0,
               sliding_window: int | None = None) -> DeviceTensor:
        """Run attention over the valid prefix; KV contents never read back."""
        with self._lock:
            if self._closed:
                raise DeviceKVCacheError("KV cache is closed")
            if self.length < 1:
                raise DeviceKVCacheError("cannot attend over an empty KV cache")
            return self.backend.grouped_attention_device(
                query, self.keys, self.values,
                num_query_heads=num_query_heads,
                query_start_position=query_start_position,
                key_start_position=key_start_position,
                sliding_window=sliding_window,
                key_tokens=self.length,
            )

    def reset(self) -> None:
        with self._lock:
            if self._closed:
                raise DeviceKVCacheError("KV cache is closed")
            self.length = 0

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "capacity_tokens": self.capacity, "cached_tokens": self.length,
                "kv_heads": self.kv_heads, "head_dim": self.head_dim,
                "device_bytes": self.total_bytes,
                "bytes_per_appended_token": self.kv_heads * self.head_dim * 4,
            }

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self.keys.close()
            self.values.close()
            self.length = 0
