"""Regression tests for batched GPU-resident OLMo KV cache writes."""

from __future__ import annotations

import numpy as np

from sifo.runtime.device_kv_cache import DeviceKVCache
from sifo.runtime.device_tensor import DeviceTensor


class _Buffer:
    def __init__(self):
        self.failures_remaining = 0

    def destroy(self):
        if self.failures_remaining:
            self.failures_remaining -= 1
            raise RuntimeError("injected buffer destruction failure")


class _Factory:
    def empty(self, shape, dtype, *, label=""):
        array = np.empty(shape, dtype=dtype)
        return DeviceTensor(
            buffer=_Buffer(), shape=shape, dtype=np.dtype(dtype),
            nbytes=array.nbytes, device_identity=id(self.device), label=label,
        )


class _Backend:
    safe_binding_bytes = 1 << 20

    def __init__(self):
        self.device = object()
        self._tensor_factory = _Factory()
        self._tensor_factory.device = self.device
        self.batches = []
        self.single_copies = []

    def copy_device_tensor_ranges(self, copies):
        self.batches.append(tuple(copies))

    def copy_device_tensor_range(
        self, source, destination, *, source_offset_bytes,
        destination_offset_bytes, size_bytes,
    ):
        self.single_copies.append((
            source, destination, source_offset_bytes,
            destination_offset_bytes, size_bytes,
        ))


def _input(backend, values):
    array = np.asarray(values, dtype=np.float16)
    return DeviceTensor(
        buffer=_Buffer(), shape=array.shape, dtype=array.dtype,
        nbytes=array.nbytes, device_identity=id(backend.device),
    )


def test_kv_append_batches_key_and_value_copies_into_one_submission():
    backend = _Backend()
    cache = DeviceKVCache(
        backend, capacity=4, kv_heads=1, head_dim=2,
    )
    keys = _input(backend, [[[1, 2]], [[3, 4]]])
    values = _input(backend, [[[5, 6]], [[7, 8]]])

    cache.append(keys, values, start_position=0)

    assert len(backend.batches) == 1
    batch = backend.batches[0]
    assert len(batch) == 2
    assert batch[0] == (keys, cache.keys, 0, 0, 8)
    assert batch[1] == (values, cache.values, 0, 0, 8)
    assert backend.single_copies == []
    assert cache.length == 2
    assert cache.next_position == 2

    cache.close()
    keys.close()
    values.close()


def test_kv_append_batches_both_segments_when_ring_wraps():
    backend = _Backend()
    cache = DeviceKVCache(
        backend, capacity=3, kv_heads=1, head_dim=2,
    )
    first_keys = _input(backend, [[[1, 2]], [[3, 4]]])
    first_values = _input(backend, [[[5, 6]], [[7, 8]]])
    cache.append(first_keys, first_values, start_position=0)

    keys = _input(backend, [[[9, 10]], [[11, 12]]])
    values = _input(backend, [[[13, 14]], [[15, 16]]])
    cache.append(keys, values, start_position=2)

    assert len(backend.batches) == 2
    batch = backend.batches[1]
    assert len(batch) == 4
    assert batch[0] == (keys, cache.keys, 0, 8, 4)
    assert batch[1] == (keys, cache.keys, 4, 0, 4)
    assert batch[2] == (values, cache.values, 0, 8, 4)
    assert batch[3] == (values, cache.values, 4, 0, 4)
    assert cache.length == 3
    # Retained logical positions 1..3 occupy physical slots 1, 2, 0.
    assert cache.start_slot == 1
    assert cache.start_position == 1
    assert cache.write_slot == 1
    assert cache.next_position == 4

    cache.close()
    for tensor in (first_keys, first_values, keys, values):
        tensor.close()


def test_kv_append_larger_than_ring_retains_newest_capacity_in_logical_order():
    backend = _Backend()
    cache = DeviceKVCache(
        backend, capacity=3, kv_heads=1, head_dim=2,
    )
    keys = _input(backend, [
        [[1, 2]], [[3, 4]], [[5, 6]], [[7, 8]], [[9, 10]],
    ])
    values = _input(backend, [
        [[11, 12]], [[13, 14]], [[15, 16]], [[17, 18]], [[19, 20]],
    ])

    cache.append(keys, values, start_position=0)

    assert len(backend.batches) == 1
    batch = backend.batches[0]
    assert len(batch) == 2
    # Only the newest three source tokens are copied. The ring begins at
    # the previous write slot (zero), so the retained logical window is 2..4.
    # Each FP16 token is 4 bytes; retain source tokens 2..4 (12 bytes).
    assert batch[0] == (keys, cache.keys, 8, 0, 12)
    assert batch[1] == (values, cache.values, 8, 0, 12)
    assert cache.length == 3
    assert cache.start_position == 2
    assert cache.start_slot == 0
    assert cache.write_slot == 0
    assert cache.next_position == 5

    cache.close()
    keys.close()
    values.close()


def test_kv_append_rejects_non_contiguous_position_without_submitting_copy():
    backend = _Backend()
    cache = DeviceKVCache(
        backend, capacity=4, kv_heads=1, head_dim=2,
    )
    keys = _input(backend, [[[1, 2]]])
    values = _input(backend, [[[3, 4]]])

    try:
        cache.append(keys, values, start_position=1)
    except ValueError as exc:
        assert "not contiguous" in str(exc)
    else:
        raise AssertionError("non-contiguous KV append must be rejected")

    assert backend.batches == []
    assert backend.single_copies == []
    assert cache.length == 0
    assert cache.next_position == 0

    cache.close()
    keys.close()
    values.close()

def test_kv_cache_close_retires_both_tensors_and_can_retry_failure():
    backend = _Backend()
    cache = DeviceKVCache(
        backend, capacity=4, kv_heads=1, head_dim=2,
    )
    cache.keys.buffer.failures_remaining = 1

    try:
        cache.close()
    except RuntimeError as exc:
        assert "injected buffer destruction failure" in str(exc)
    else:
        raise AssertionError("first KV tensor close must surface the injected failure")

    # A failure in the key allocation must not prevent value retirement.
    assert not cache.keys.closed
    assert cache.values.closed
    assert not cache.closed

    # The cache remains retryable and completes the failed key retirement.
    cache.close()
    assert cache.keys.closed
    assert cache.values.closed
    assert cache.closed
