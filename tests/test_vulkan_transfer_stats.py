from __future__ import annotations

from threading import RLock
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
