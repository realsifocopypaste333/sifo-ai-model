"""GPU-resident OLMo key/value ring cache for Vulkan inference."""
from __future__ import annotations

import numpy as np

from .device_tensor import DeviceTensor
from .vulkan_backend import VulkanBackendError, VulkanComputeBackend


class DeviceKVCache:
    """Fixed-capacity token-major FP16 KV ring stored entirely on the Vulkan device.

    Append accepts resident DeviceTensor inputs and uses GPU buffer copies. The
    cache never reads keys or values back to the host. Logical positions are
    tracked separately from physical ring slots so attention can apply causal
    and sliding-window masks across wraparound.
    """

    def __init__(
        self, backend: VulkanComputeBackend, *, capacity: int,
        kv_heads: int, head_dim: int, start_position: int = 0,
    ) -> None:
        if capacity < 1 or kv_heads < 1 or head_dim < 2 or head_dim % 2:
            raise ValueError("KV cache capacity, heads, and even head dimension must be positive")
        if start_position < 0:
            raise ValueError("KV cache start position cannot be negative")
        self.backend = backend
        self.capacity = int(capacity)
        self.kv_heads = int(kv_heads)
        self.head_dim = int(head_dim)
        self.next_position = int(start_position)
        self.length = 0
        self.start_slot = 0
        self.write_slot = 0
        shape = (self.capacity, self.kv_heads, self.head_dim)
        nbytes = int(np.prod(shape, dtype=np.int64)) * np.dtype(np.float16).itemsize
        if nbytes > backend.safe_binding_bytes:
            raise VulkanBackendError(
                f"KV cache requires {nbytes} bytes per tensor, safe binding budget is "
                f"{backend.safe_binding_bytes}; reduce cache capacity"
            )
        self.keys = backend._tensor_factory.empty(shape, np.float16, label="sifo-kv-keys")
        try:
            self.values = backend._tensor_factory.empty(shape, np.float16, label="sifo-kv-values")
        except Exception:
            self.keys.close()
            raise
        self._closed = False

    @property
    def start_position(self) -> int:
        return self.next_position - self.length

    @property
    def closed(self) -> bool:
        return self._closed

    def append(
        self, keys: DeviceTensor, values: DeviceTensor, *,
        start_position: int | None = None,
    ) -> None:
        """Append resident [tokens, kv_heads, head_dim] FP16 tensors."""
        if self._closed:
            raise VulkanBackendError("KV cache has been closed")
        keys.require_device(self.backend.device)
        values.require_device(self.backend.device)
        if (
            keys.dtype != np.dtype(np.float16) or values.dtype != np.dtype(np.float16)
            or keys.ndim != 3 or values.shape != keys.shape
            or keys.shape[1:] != (self.kv_heads, self.head_dim)
        ):
            raise ValueError("KV append expects matching resident FP16 [tokens, kv_heads, head_dim]")
        token_count = int(keys.shape[0])
        if token_count < 1:
            raise ValueError("KV append requires at least one token")
        position = self.next_position if start_position is None else int(start_position)
        if position != self.next_position:
            raise ValueError(
                f"KV append position {position} is not contiguous with next position {self.next_position}"
            )

        bytes_per_token = self.kv_heads * self.head_dim * np.dtype(np.float16).itemsize
        if bytes_per_token % 4:
            raise ValueError("KV token stride must be 4-byte aligned for Vulkan buffer copies")

        # When a chunk is larger than the ring, retain only its newest capacity
        # tokens and place them in logical order beginning at the current write slot.
        source_token = max(0, token_count - self.capacity)
        copy_tokens = min(token_count, self.capacity)
        destination_slot = self.write_slot
        first_tokens = min(copy_tokens, self.capacity - destination_slot)
        copies = []
        for source, destination in ((keys, self.keys), (values, self.values)):
            copies.append((
                source, destination,
                source_token * bytes_per_token,
                destination_slot * bytes_per_token,
                first_tokens * bytes_per_token,
            ))
            remaining = copy_tokens - first_tokens
            if remaining:
                copies.append((
                    source, destination,
                    (source_token + first_tokens) * bytes_per_token,
                    0,
                    remaining * bytes_per_token,
                ))
        batch_copy = getattr(self.backend, "copy_device_tensor_ranges", None)
        if callable(batch_copy):
            batch_copy(copies)
        else:
            # Compatibility for small test doubles and older backend adapters.
            for source, destination, src_offset, dst_offset, size in copies:
                self.backend.copy_device_tensor_range(
                    source, destination,
                    source_offset_bytes=src_offset,
                    destination_offset_bytes=dst_offset,
                    size_bytes=size,
                )

        old_length = self.length
        self.next_position += token_count
        self.length = min(self.capacity, old_length + token_count)
        if token_count >= self.capacity:
            self.start_slot = destination_slot
            self.write_slot = destination_slot
        else:
            overflow = max(0, old_length + token_count - self.capacity)
            self.start_slot = (self.start_slot + overflow) % self.capacity
            self.write_slot = (destination_slot + token_count) % self.capacity

    def attend(
        self, query: DeviceTensor, *, num_query_heads: int,
        query_start_position: int, sliding_window: int | None = None,
    ) -> DeviceTensor:
        """Return resident FP32 GQA output for [tokens, query_heads, head_dim]."""
        if self._closed:
            raise VulkanBackendError("KV cache has been closed")
        if self.length == 0:
            raise ValueError("cannot attend with an empty KV cache")
        if query_start_position < self.start_position:
            raise ValueError("query position precedes the retained KV cache window")
        if query_start_position + query.shape[0] > self.next_position:
            raise ValueError("query positions extend beyond the appended KV cache")
        return self.backend.attention_device(
            query, self.keys, self.values,
            num_query_heads=num_query_heads,
            key_tokens=self.length,
            query_start_position=query_start_position,
            key_start_position=self.start_position,
            cache_start_slot=self.start_slot,
            cache_capacity=self.capacity,
            sliding_window=sliding_window,
        )

    def reset(self, *, start_position: int = 0) -> None:
        """Reset logical cache state; old device bytes are ignored until overwritten."""
        if self._closed:
            raise VulkanBackendError("KV cache has been closed")
        if start_position < 0:
            raise ValueError("KV cache reset position cannot be negative")
        self.next_position = int(start_position)
        self.length = 0
        self.start_slot = 0
        self.write_slot = 0

    def cancel(self) -> None:
        """Discard the active request's logical KV state without host readback."""
        self.reset(start_position=self.next_position)

    def close(self) -> None:
        if self._closed:
            return

        # Retire both allocations even if one buffer or accounting callback
        # fails. Keep the cache retryable until every tensor has completed its
        # close callback; otherwise a failure on keys could permanently leak
        # the values allocation behind an already-closed cache.
        errors = []
        for tensor in (self.keys, self.values):
            try:
                tensor.close()
            except Exception as exc:
                errors.append(exc)

        pending = any(
            not tensor.closed or callable(getattr(tensor, "_on_close", None))
            for tensor in (self.keys, self.values)
        )
        self._closed = not pending
        if errors:
            raise errors[0]
