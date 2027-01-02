from __future__ import annotations

from collections import OrderedDict

from threading import Event, RLock, Thread
from types import SimpleNamespace

import pytest

from sifo.runtime.vulkan_backend import VulkanComputeBackend


def _counter_backend():
    return SimpleNamespace(
        _lock=RLock(),
        _telemetry_phase="unspecified",
        _stats={
            "upload_calls": 0,
            "upload_bytes": 0,
            "parameter_upload_bytes": 0,
            "readback_calls": 0,
            "readback_bytes": 0,
        },
    )


def test_transfer_counters_aggregate_bytes_and_calls_by_phase_and_operator():
    backend = _counter_backend()
    VulkanComputeBackend.set_telemetry_phase(backend, "prefill")
    VulkanComputeBackend._record_transfer(backend, "rms_norm", "upload", 128)
    VulkanComputeBackend._record_transfer(backend, "rms_norm", "upload", 64)
    VulkanComputeBackend._record_transfer(backend, "rms_norm", "readback", 256)

    assert backend._stats["upload_calls"] == 2
    assert backend._stats["upload_bytes"] == 192
    assert backend._stats["readback_calls"] == 1
    assert backend._stats["readback_bytes"] == 256
    assert backend._stats["transfer_prefill_rms_norm_upload_calls"] == 2
    assert backend._stats["transfer_prefill_rms_norm_upload_bytes"] == 192
    assert backend._stats["transfer_prefill_rms_norm_readback_calls"] == 1
    assert backend._stats["transfer_prefill_rms_norm_readback_bytes"] == 256


def test_transfer_counters_separate_decode_from_prefill():
    backend = _counter_backend()
    VulkanComputeBackend.set_telemetry_phase(backend, "prefill")
    VulkanComputeBackend._record_transfer(backend, "attention", "upload", 100)
    VulkanComputeBackend.set_telemetry_phase(backend, "decode")
    VulkanComputeBackend._record_transfer(backend, "attention", "upload", 40)

    assert backend._stats["upload_calls"] == 2
    assert backend._stats["upload_bytes"] == 140
    assert backend._stats["transfer_prefill_attention_upload_bytes"] == 100
    assert backend._stats["transfer_decode_attention_upload_bytes"] == 40


@pytest.mark.parametrize("phase", ["", "prefill/decode", "bad phase"])
def test_telemetry_phase_rejects_ambiguous_labels(phase):
    backend = _counter_backend()
    with pytest.raises(ValueError, match="telemetry phase"):
        VulkanComputeBackend.set_telemetry_phase(backend, phase)


def test_transfer_counter_rejects_invalid_direction_and_negative_bytes():
    backend = _counter_backend()
    with pytest.raises(ValueError, match="direction"):
        VulkanComputeBackend._record_transfer(backend, "attention", "copy", 1)
    with pytest.raises(ValueError, match="cannot be negative"):
        VulkanComputeBackend._record_transfer(backend, "attention", "upload", -1)



def test_operator_latency_and_queue_wait_counters_are_phase_and_operator_scoped():
    from time import perf_counter

    backend = _counter_backend()
    VulkanComputeBackend._record_timing(backend, "rms_norm", perf_counter() - 0.001)
    VulkanComputeBackend._record_queue_wait(backend, "rms_norm", perf_counter() - 0.001)

    assert backend._stats["operator_unspecified_rms_norm_latency_calls"] == 1
    assert backend._stats["operator_unspecified_rms_norm_latency_us"] > 0
    assert backend._stats["queue_wait_unspecified_rms_norm_calls"] == 1
    assert backend._stats["queue_wait_unspecified_rms_norm_us"] > 0

def test_parameter_upload_bytes_are_included_in_transfer_totals():
    backend = _counter_backend()
    VulkanComputeBackend.set_telemetry_phase(backend, "prefill")
    VulkanComputeBackend._record_transfer(backend, "rms_norm_params", "upload", 16)
    VulkanComputeBackend.set_telemetry_phase(backend, "decode")
    VulkanComputeBackend._record_transfer(backend, "matmul_params", "upload", 16)

    assert backend._stats["upload_calls"] == 2
    assert backend._stats["upload_bytes"] == 32
    assert backend._stats["transfer_prefill_rms_norm_params_upload_bytes"] == 16
    assert backend._stats["transfer_decode_matmul_params_upload_bytes"] == 16


def test_weight_upload_paths_are_separately_attributed_by_phase():
    backend = _counter_backend()
    VulkanComputeBackend.set_telemetry_phase(backend, "prefill")
    VulkanComputeBackend._record_transfer(backend, "matmul_weight_cached", "upload", 4096)
    VulkanComputeBackend._record_transfer(backend, "matmul_weight_tiled", "upload", 1024)
    VulkanComputeBackend.set_telemetry_phase(backend, "decode")
    VulkanComputeBackend._record_transfer(backend, "matmul_weight_tiled", "upload", 256)

    assert backend._stats["transfer_prefill_matmul_weight_cached_upload_bytes"] == 4096
    assert backend._stats["transfer_prefill_matmul_weight_tiled_upload_bytes"] == 1024
    assert backend._stats["transfer_decode_matmul_weight_tiled_upload_bytes"] == 256
    assert backend._stats["upload_bytes"] == 5376


def test_host_staging_high_water_records_largest_simultaneous_staging_sample():
    backend = _counter_backend()
    backend._stats.update({"peak_host_staging_bytes": 0, "host_staging_samples": 0})
    VulkanComputeBackend._record_host_staging(backend, 128)
    VulkanComputeBackend._record_host_staging(backend, 4096)
    VulkanComputeBackend._record_host_staging(backend, 512)

    assert backend._stats["peak_host_staging_bytes"] == 4096
    assert backend._stats["host_staging_samples"] == 3


def test_device_buffer_high_water_records_largest_accounted_allocation():
    backend = _counter_backend()
    backend._stats["peak_device_buffer_bytes"] = 0
    backend._weight_cache_bytes = 1024
    backend._resident_tensor_bytes = 2048
    backend._scratch_buffers = {"activation": (object(), 4096)}
    backend._device_buffer_bytes = lambda: (
        backend._weight_cache_bytes
        + backend._resident_tensor_bytes
        + sum(size for _, size in backend._scratch_buffers.values())
    )
    VulkanComputeBackend._record_device_high_water(backend)
    backend._resident_tensor_bytes = 512
    VulkanComputeBackend._record_device_high_water(backend)

    assert backend._stats["peak_device_buffer_bytes"] == 7168

def test_host_kv_current_and_peak_bytes_are_reported():
    backend = _counter_backend()
    backend._stats.update({"host_kv_bytes": 0, "peak_host_kv_bytes": 0})
    VulkanComputeBackend.record_host_kv_bytes(backend, 1024)
    VulkanComputeBackend.record_host_kv_bytes(backend, 4096)
    VulkanComputeBackend.record_host_kv_bytes(backend, 512)

    assert backend._stats["host_kv_bytes"] == 512
    assert backend._stats["peak_host_kv_bytes"] == 4096



def test_backend_close_waits_for_queue_before_destroying_cached_and_scratch_buffers():
    events = []

    class TrackingBuffer:
        def __init__(self, name):
            self.name = name

        def destroy(self):
            events.append(f"destroy:{self.name}")

    class TrackingFactory:
        def _wait_for_queue(self):
            events.append("queue-idle")

        def close(self):
            self._wait_for_queue()
            events.append("tensor-factory-close")

    class TrackingDevice:
        def destroy(self):
            events.append("device-destroy")

    backend = SimpleNamespace(
        _lock=RLock(),
        _close_lock=RLock(),
        _close_complete=False,
        _factory_closed=False,
        _resident_tensor_bytes=0,
        _closed=False,
        _weight_cache={"weight": (TrackingBuffer("weight"), 16)},
        _weight_cache_bytes=16,
        _bind_group_cache={"group": object()},
        _scratch_buffers={"activation": (TrackingBuffer("scratch"), 32)},
        _tensor_factory=TrackingFactory(),
        device=TrackingDevice(),
    )

    VulkanComputeBackend.close(backend)

    assert events == [
        "queue-idle",
        "tensor-factory-close",
        "destroy:weight",
        "destroy:scratch",
        "device-destroy",
    ]
    assert backend._closed
    assert backend._weight_cache == {}
    assert backend._scratch_buffers == {}


def test_backend_close_preserves_buffers_when_queue_completion_fails():
    events = []

    class UnsafeFactory:
        def _wait_for_queue(self):
            events.append("queue-idle")
            raise RuntimeError("queue completion unavailable")

        def close(self):
            self._wait_for_queue()
            events.append("tensor-factory-close")

    class TrackingBuffer:
        def destroy(self):
            events.append("buffer-destroy")

    class TrackingDevice:
        def destroy(self):
            events.append("device-destroy")

    weight = TrackingBuffer()
    scratch = TrackingBuffer()
    backend = SimpleNamespace(
        _lock=RLock(),
        _close_lock=RLock(),
        _close_complete=False,
        _factory_closed=False,
        _resident_tensor_bytes=0,
        _closed=False,
        _weight_cache={"weight": (weight, 16)},
        _weight_cache_bytes=16,
        _bind_group_cache={"group": object()},
        _scratch_buffers={"activation": (scratch, 32)},
        _tensor_factory=UnsafeFactory(),
        device=TrackingDevice(),
    )

    with pytest.raises(RuntimeError, match="queue completion unavailable"):
        VulkanComputeBackend.close(backend)

    assert events == ["queue-idle"]
    assert not backend._closed
    assert backend._weight_cache["weight"][0] is weight
    assert backend._scratch_buffers["activation"][0] is scratch


def test_device_budget_eviction_waits_for_queue_before_destroying_weight_buffer():
    events = []

    class TrackingBuffer:
        def destroy(self):
            events.append("buffer-destroy")

    class TrackingFactory:
        def _wait_for_queue(self):
            events.append("queue-idle")

    backend = SimpleNamespace(
        device_allocation_limit_bytes=64,
        _weight_cache_bytes=64,
        _resident_tensor_bytes=0,
        _scratch_buffers={},
        _weight_cache=OrderedDict([("weight", (TrackingBuffer(), 64))]),
        _stats={"weight_cache_evictions": 0, "device_budget_evictions": 0},
        _bind_group_cache={"group": object()},
        _tensor_factory=TrackingFactory(),
    )
    backend._device_buffer_bytes = lambda: (
        backend._weight_cache_bytes + backend._resident_tensor_bytes
        + sum(size for _, size in backend._scratch_buffers.values())
    )

    VulkanComputeBackend._make_device_room(backend, 32)

    assert events == ["queue-idle", "buffer-destroy"]
    assert backend._weight_cache == {}
    assert backend._weight_cache_bytes == 0


def test_weight_demotion_waits_for_queue_before_destroying_model_buffers():
    events = []

    class TrackingBuffer:
        def destroy(self):
            events.append("buffer-destroy")

    class TrackingFactory:
        def _wait_for_queue(self):
            events.append("queue-idle")

    backend = SimpleNamespace(
        _model_cache_policy={("model", "fp32"): (64, True)},
        _weight_cache={("model", "layer0"): (TrackingBuffer(), 64)},
        _weight_cache_bytes=64,
        _stats={"weight_cache_evictions": 0, "device_budget_evictions": 0},
        _bind_group_cache={"group": object()},
        _tensor_factory=TrackingFactory(),
    )

    VulkanComputeBackend._demote_resident_model_weights(backend, ("model",))

    assert events == ["queue-idle", "buffer-destroy"]
    assert backend._weight_cache == {}
    assert backend._weight_cache_bytes == 0


def test_backend_close_releases_backend_lock_before_tensor_factory_callbacks():
    events = []
    backend_lock_acquired = Event()

    class TrackingFactory:
        def _wait_for_queue(self):
            events.append("queue-idle")

        def close(self):
            self._wait_for_queue()

            def release_callback_lock():
                with backend._lock:
                    backend_lock_acquired.set()

            callback_thread = Thread(target=release_callback_lock)
            callback_thread.start()
            callback_thread.join(timeout=2)
            assert not callback_thread.is_alive(), "backend lock held during tensor close callback"
            assert backend_lock_acquired.is_set()
            events.append("tensor-factory-close")

    class TrackingDevice:
        def destroy(self):
            events.append("device-destroy")

    backend = SimpleNamespace(
        _lock=RLock(),
        _close_lock=RLock(),
        _close_complete=False,
        _factory_closed=False,
        _resident_tensor_bytes=0,
        _closed=False,
        _weight_cache={},
        _weight_cache_bytes=0,
        _bind_group_cache={},
        _scratch_buffers={},
        _tensor_factory=TrackingFactory(),
        device=TrackingDevice(),
    )

    VulkanComputeBackend.close(backend)

    assert events == ["queue-idle", "tensor-factory-close", "device-destroy"]
    assert backend._closed


def test_backend_close_preserves_caches_and_allows_retry_when_tensor_retirement_fails():
    events = []

    class TrackingFactory:
        def __init__(self):
            self.fail_once = True

        def _wait_for_queue(self):
            events.append("queue-idle")

        def close(self):
            self._wait_for_queue()
            events.append("tensor-factory-close")
            if self.fail_once:
                self.fail_once = False
                raise RuntimeError("tensor retirement failed")

    class TrackingBuffer:
        def __init__(self, name):
            self.name = name

        def destroy(self):
            events.append(f"destroy:{self.name}")

    class TrackingDevice:
        def destroy(self):
            events.append("device-destroy")

    weight = TrackingBuffer("weight")
    scratch = TrackingBuffer("scratch")
    backend = SimpleNamespace(
        _lock=RLock(),
        _close_lock=RLock(),
        _close_complete=False,
        _factory_closed=False,
        _resident_tensor_bytes=0,
        _closed=False,
        _weight_cache={"weight": (weight, 16)},
        _weight_cache_bytes=16,
        _bind_group_cache={"group": object()},
        _scratch_buffers={"activation": (scratch, 32)},
        _tensor_factory=TrackingFactory(),
        device=TrackingDevice(),
    )

    with pytest.raises(RuntimeError, match="tensor retirement failed"):
        VulkanComputeBackend.close(backend)

    assert not backend._closed
    assert backend._weight_cache["weight"][0] is weight
    assert backend._scratch_buffers["activation"][0] is scratch
    assert events == ["queue-idle", "tensor-factory-close"]

    VulkanComputeBackend.close(backend)

    assert backend._closed
    assert events == [
        "queue-idle", "tensor-factory-close",
        "queue-idle", "tensor-factory-close",
        "destroy:weight", "destroy:scratch", "device-destroy",
    ]


def test_resident_matmul_rejects_dispatch_after_backend_shutdown():
    import numpy as np
    from sifo.runtime.device_tensor import DeviceTensor
    from sifo.runtime.vulkan_backend import VulkanBackendError

    device = object()
    backend = object.__new__(VulkanComputeBackend)
    backend._lock = RLock()
    backend._closed = True
    backend.device = device
    left = DeviceTensor(object(), (1, 2), np.dtype(np.float32), 8, id(device))
    right = DeviceTensor(object(), (2, 1), np.dtype(np.float32), 8, id(device))

    with pytest.raises(VulkanBackendError, match="backend is closed"):
        VulkanComputeBackend.matmul_device(backend, left, right)



def test_cached_bf16_tile_lookup_avoids_false_hits_and_matches_exact_shape():
    cache_key = ("model", "model.layers.0.mlp.gate_proj.weight", 0, 4)
    shape = (8, 4)
    stored_key = (*cache_key, shape, "bfloat16")
    backend = SimpleNamespace(
        _lock=RLock(),
        _weight_cache={stored_key: (object(), 64)},
    )

    assert VulkanComputeBackend.has_cached_bf16_weight_tile(
        backend, cache_key, shape,
    )
    assert not VulkanComputeBackend.has_cached_bf16_weight_tile(
        backend, cache_key, (8, 3),
    )
    assert not VulkanComputeBackend.has_cached_bf16_weight_tile(
        backend, ("other-model", *cache_key[1:]), shape,
    )
