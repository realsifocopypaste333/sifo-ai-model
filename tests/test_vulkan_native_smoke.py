"""Opt-in real wgpu/Vulkan smoke test; CI runs this against Mesa's software Vulkan driver."""

from __future__ import annotations

import os

import numpy as np
import pytest


def _bf16(values: np.ndarray) -> np.ndarray:
    source = np.asarray(values, dtype=np.float32)
    bits = source.view(np.uint32)
    rounded = bits + np.uint32(0x7FFF) + ((bits >> 16) & np.uint32(1))
    return (rounded >> 16).astype(np.uint16)


def test_real_wgpu_vulkan_matmul_matvec_bf16_and_int8():
    if os.environ.get("SIFO_RUN_VULKAN_SMOKE") != "1":
        pytest.skip("set SIFO_RUN_VULKAN_SMOKE=1 to execute a real Vulkan adapter")

    # Allow a software Vulkan ICD in CI. Production runs keep this disabled.
    os.environ["SIFO_VULKAN_ALLOW_SOFTWARE"] = "1"
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    backend = VulkanComputeBackend(
        force_fallback_adapter=True,
        allow_software_adapter=True,
        weight_cache_bytes=32 * 1024 * 1024,
        max_binding_bytes=8 * 1024 * 1024,
        available_device_memory_bytes=512 * 1024 * 1024,
    )
    try:
        rng = np.random.default_rng(20261229)

        # Odd, non-multiple dimensions exercise tail bounds in both pipelines.
        left_matrix = rng.standard_normal((17, 19), dtype=np.float32)
        right_fp32 = rng.standard_normal((19, 23), dtype=np.float32)
        actual_matrix = backend.matmul(left_matrix, right_fp32)
        np.testing.assert_allclose(
            actual_matrix, left_matrix @ right_fp32, rtol=2e-4, atol=2e-4
        )

        left_vector = rng.standard_normal((1, 19), dtype=np.float32)
        right_bf16 = _bf16(rng.standard_normal((19, 23), dtype=np.float32))
        reference_bf16 = (
            right_bf16.astype(np.uint32) << np.uint32(16)
        ).view(np.float32)
        bf16_key = ("vulkan-smoke-bf16", "projection")
        actual_bf16 = backend.matmul_bf16_weighted(
            left_vector, right_bf16,
            cache_key=bf16_key, cache_model_bytes=right_bf16.nbytes,
        )
        np.testing.assert_allclose(
            actual_bf16, left_vector @ reference_bf16, rtol=2e-4, atol=2e-4
        )

        # INT8 mode quantizes BF16 source values per output channel and must
        # produce the same result as the explicit dequantized CPU reference.
        int8_key = ("vulkan-smoke-int8", "projection")
        actual_int8 = backend.matmul_int8_weighted(
            left_vector, right_bf16,
            cache_key=int8_key, cache_model_bytes=4096,
        )
        scales = np.max(np.abs(reference_bf16), axis=0) / 127.0
        scales = np.where(scales > 0.0, scales, 1.0).astype(np.float32)
        quantized = np.clip(
            np.rint(reference_bf16 / scales[None, :]), -127, 127
        )
        dequantized = quantized * scales[None, :]
        np.testing.assert_allclose(
            actual_int8, left_vector @ dequantized, rtol=2e-4, atol=2e-4
        )

        cached_int8 = backend.matmul_int8_cached(
            left_vector * 2.0, (19, 23), cache_key=int8_key
        )
        assert cached_int8 is not None
        np.testing.assert_allclose(
            cached_int8, (left_vector * 2.0) @ dequantized,
            rtol=2e-4, atol=2e-4,
        )
        stats = backend.cache_stats()
        assert stats["dispatches"] >= 4
        assert stats["readback_bytes"] > 0
        assert stats["weight_cache_hits"] >= 1
        assert backend.capability_info["backend"] == "Vulkan"
    finally:
        backend.close()
