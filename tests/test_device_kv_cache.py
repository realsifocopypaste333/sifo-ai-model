from types import SimpleNamespace

import numpy as np
import pytest

from sifo.runtime.device_tensor import DeviceTensor
from sifo.runtime.device_kv_cache import DeviceKVCache, DeviceKVCacheError


class FakeBuffer:
    def __init__(self, size):
        self.data = bytearray(size)
        self.destroyed = False

    def destroy(self):
        self.destroyed = True


class FakeFactory:
    def empty(self, shape, dtype, *, label=""):
        size = int(np.prod(shape)) * np.dtype(dtype).itemsize
        return DeviceTensor(FakeBuffer(size), tuple(shape), np.dtype(dtype),
                            size, 77, label)


class FakeQueue:
    def __init__(self):
        self.writes = []

    def write_buffer(self, buffer, offset, data):
        raw = bytes(data)
        buffer.data[offset:offset + len(raw)] = raw
        self.writes.append((buffer, offset, len(raw)))


def make_cache(capacity=8, heads=2, dim=4, max_bytes=None):
    backend = SimpleNamespace(_tensor_factory=FakeFactory(), queue=FakeQueue())
    cache = DeviceKVCache(backend, kv_heads=heads, capacity=capacity,
                          head_dim=dim, max_bytes=max_bytes)
    return cache, backend


def test_device_kv_cache_appends_only_new_tokens_and_preserves_layout():
    cache, backend = make_cache()
    keys = np.arange(16, dtype=np.float32).reshape(2, 2, 4)
    values = keys + 100
    assert cache.append(keys[:1], values[:1]) == (0, 1)
    assert len(backend.queue.writes) == 4
    assert cache.append(keys[1:], values[1:]) == (1, 2)
    assert len(backend.queue.writes) == 8
    stride = 4 * np.dtype(np.float16).itemsize
    for head in range(2):
        offset = (head * cache.capacity + 1) * stride
        actual = np.frombuffer(cache.keys.buffer.data[offset:offset + stride],
                               dtype=np.float16)
        np.testing.assert_array_equal(actual, keys[1, head].astype(np.float16))
    cache.close()


def test_device_kv_cache_rejects_over_capacity_without_mutating_length():
    cache, _ = make_cache(capacity=1)
    token = np.ones((1, 2, 4), dtype=np.float32)
    cache.append(token, token)
    with pytest.raises(DeviceKVCacheError, match="capacity exceeded"):
        cache.append(token, token)
    assert cache.length == 1
    cache.close()


def test_device_kv_cache_enforces_device_memory_budget():
    with pytest.raises(DeviceKVCacheError, match="device budget"):
        make_cache(capacity=16, heads=4, dim=64, max_bytes=1024)


def test_device_kv_cache_reset_and_close_are_safe():
    cache, _ = make_cache()
    token = np.ones((1, 2, 4), dtype=np.float32)
    cache.append(token, token)
    cache.reset()
    assert cache.stats()["cached_tokens"] == 0
    keys, values = cache.keys, cache.values
    cache.close()
    assert keys.closed and values.closed
    with pytest.raises(DeviceKVCacheError, match="closed"):
        cache.append(token, token)


def test_device_kv_cache_attention_passes_logical_length_without_readback():
    cache, backend = make_cache()
    query = DeviceTensor(FakeBuffer(16), (1, 1, 4), np.float32, 16, 77, "query")
    token = np.ones((3, 2, 4), dtype=np.float32)
    cache.append(token, token)
    captured = {}

    def attention(q, k, v, **kwargs):
        captured.update(kwargs)
        return "device-output"

    backend.grouped_attention_device = attention
    assert cache.attend(query, num_query_heads=4, query_start_position=2) == "device-output"
    assert captured["key_tokens"] == 3
    assert captured["sliding_window"] is None
    cache.close()


def test_device_kv_cache_rejects_storage_binding_overflow_before_allocation():
    backend = SimpleNamespace(
        _tensor_factory=FakeFactory(), queue=FakeQueue(), safe_binding_bytes=100
    )
    with pytest.raises(DeviceKVCacheError, match="storage-binding limit"):
        DeviceKVCache(backend, kv_heads=2, capacity=8, head_dim=4)


def test_device_kv_cache_rejects_unaligned_packed_fp16_buffer():
    backend = SimpleNamespace(
        _tensor_factory=FakeFactory(), queue=FakeQueue(), safe_binding_bytes=4096
    )
    with pytest.raises(DeviceKVCacheError, match="divisible by 4"):
        DeviceKVCache(backend, kv_heads=1, capacity=1, head_dim=1)
