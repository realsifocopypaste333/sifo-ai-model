"""Opt-in real wgpu/Vulkan smoke test; CI runs this against Mesa's software Vulkan driver."""

from __future__ import annotations

import os
import warnings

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
        matmul_params_before = backend.cache_stats().get(
            "transfer_unspecified_matmul_params_upload_calls", 0
        )
        actual_matrix = backend.matmul(left_matrix, right_fp32)
        matmul_stats = backend.cache_stats()
        assert matmul_stats["transfer_unspecified_matmul_params_upload_calls"] == (
            matmul_params_before + 1
        )
        assert matmul_stats["transfer_unspecified_matmul_params_upload_bytes"] >= 16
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

        assert backend.has_cached_bf16_weight(bf16_key, (19, 23), left_rows=1)
        cached_bf16 = backend.matmul_bf16_cached(
            left_vector * 2.0, (19, 23), cache_key=bf16_key
        )
        assert cached_bf16 is not None
        np.testing.assert_allclose(
            cached_bf16, (left_vector * 2.0) @ reference_bf16,
            rtol=2e-4, atol=2e-4,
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
        # All remaining OLMo decoder math must also run through Vulkan WGSL.
        sample = rng.standard_normal((3, 8), dtype=np.float32)
        norm_weight = rng.standard_normal(8, dtype=np.float32)
        norm_actual = backend.rms_norm(sample, norm_weight, 1e-5)
        numpy_dispatch_stats = backend.cache_stats()
        assert numpy_dispatch_stats["transfer_unspecified_rms_norm_params_upload_calls"] >= 1
        assert numpy_dispatch_stats["transfer_unspecified_rms_norm_params_upload_bytes"] > 0
        norm_expected = (
            sample * (1.0 / np.sqrt(np.mean(sample * sample, axis=-1, keepdims=True) + 1e-5))
        ) * norm_weight
        np.testing.assert_allclose(norm_actual, norm_expected, rtol=2e-5, atol=2e-5)

        silu_actual = backend.silu(sample)
        silu_expected = sample / (1.0 + np.exp(-np.clip(sample, -80.0, 80.0)))
        np.testing.assert_allclose(silu_actual, silu_expected, rtol=2e-5, atol=2e-5)

        # The resident path chains two real Vulkan dispatches without reading
        # the intermediate SiLU result back to NumPy.
        # P4 prerequisites: resident reshape is a GPU copy and FP16 cache
        # conversion is a Vulkan compute dispatch, never a host readback.
        cast_source = backend.upload_tensor(
            np.linspace(-2.0, 2.0, 24, dtype=np.float32).reshape(3, 8),
            label="p4-fp16-cast-source",
        )
        cast_before = backend.cache_stats()["readback_calls"]
        cast_half = backend.cast_device(cast_source, np.float16)
        cast_reshaped = backend.reshape_device(cast_half, (2, 3, 4))
        assert backend.cache_stats()["readback_calls"] == cast_before
        cast_actual = backend.readback_tensor(cast_reshaped)
        cast_expected = np.linspace(-2.0, 2.0, 24, dtype=np.float32).astype(
            np.float16
        ).reshape(2, 3, 4)
        np.testing.assert_array_equal(cast_actual, cast_expected)
        cast_reshaped.close()
        cast_half.close()
        cast_source.close()

        resident_input = backend.upload_tensor(sample, label="resident-input")
        resident_weight = backend.upload_tensor(norm_weight, label="resident-rms-weight")
        device_params_before = backend.cache_stats().get(
            "transfer_unspecified_rms_norm_params_upload_calls", 0
        )
        resident_norm = backend.rms_norm(resident_input, resident_weight, 1e-5)
        device_dispatch_stats = backend.cache_stats()
        assert device_dispatch_stats["transfer_unspecified_rms_norm_params_upload_calls"] == (
            device_params_before + 1
        )
        resident_silu = backend.silu(resident_norm)
        resident_twice = backend.add(resident_silu, resident_silu)
        resident_bias = backend.upload_tensor(
            np.linspace(-0.25, 0.25, 8, dtype=np.float32),
            label="resident-broadcast-bias",
        )
        resident_readbacks_before_chain = backend.cache_stats()["readback_calls"]
        resident_biased = backend.add_bias_device(resident_twice, resident_bias)
        resident_product = backend.multiply_device(resident_biased, resident_input)
        assert backend.cache_stats()["readback_calls"] == resident_readbacks_before_chain
        invalid_bias = backend.upload_tensor(
            np.ones(7, dtype=np.float32), label="invalid-bias"
        )
        with pytest.raises(ValueError, match="broadcast shapes"):
            backend.add_bias_device(resident_twice, invalid_bias)
        invalid_bias.close()
        resident_result = backend.readback_tensor(resident_product)
        resident_norm_expected = (
            sample
            * (1.0 / np.sqrt(np.mean(sample * sample, axis=-1, keepdims=True) + 1e-5))
        ) * norm_weight
        resident_silu_expected = resident_norm_expected / (
            1.0 + np.exp(-np.clip(resident_norm_expected, -80.0, 80.0))
        )
        resident_bias_np = np.linspace(-0.25, 0.25, 8, dtype=np.float32)
        resident_expected_chain = (
            resident_silu_expected * 2.0 + resident_bias_np[None, :]
        ) * sample
        np.testing.assert_allclose(
            resident_result, resident_expected_chain, rtol=2e-5, atol=2e-5
        )
        # DeviceTensor RoPE keeps Q, K, and inverse frequencies resident.
        rope_q_np = rng.standard_normal((2, 4, 8), dtype=np.float32)
        rope_k_np = rng.standard_normal((2, 2, 8), dtype=np.float32)
        rope_freq_np = np.asarray([1.0, 0.1, 0.01, 0.001], dtype=np.float32)
        rope_q = backend.upload_tensor(rope_q_np, label="resident-rope-q")
        rope_k = backend.upload_tensor(rope_k_np, label="resident-rope-k")
        rope_freq = backend.upload_tensor(rope_freq_np, label="resident-rope-freq")
        rope_readbacks = backend.cache_stats()["readback_calls"]
        rope_q_out, rope_k_out = backend.apply_rope_device(
            rope_q, rope_k, rope_freq, start_position=2, attention_factor=1.0,
        )
        assert backend.cache_stats()["readback_calls"] == rope_readbacks
        rope_q_ref, rope_k_ref = backend.apply_rope(
            rope_q_np, rope_k_np, rope_freq_np, start_position=2,
        )
        np.testing.assert_allclose(backend.readback_tensor(rope_q_out), rope_q_ref, rtol=2e-5, atol=2e-5)
        np.testing.assert_allclose(backend.readback_tensor(rope_k_out), rope_k_ref, rtol=2e-5, atol=2e-5)
        for tensor in (rope_q_out, rope_k_out, rope_freq, rope_k, rope_q):
            tensor.close()

        resident_stats = backend.cache_stats()
        assert resident_stats["device_tensor_dispatches"] >= 3
        assert resident_stats["device_tensor_output_bytes"] >= sample.nbytes * 3
        resident_product.close()
        resident_biased.close()
        resident_bias.close()
        resident_twice.close()
        resident_silu.close()
        resident_norm.close()
        resident_weight.close()
        resident_input.close()

        # Resident tiled projection keeps activation, weight shards, and
        # intermediate outputs on Vulkan until the explicit final readback.
        tiled_left_np = rng.standard_normal((5, 12), dtype=np.float32)
        tiled_right_np = rng.standard_normal((12, 19), dtype=np.float32)
        tiled_left = backend.upload_tensor(tiled_left_np, label="tiled-projection-input")
        tiled_weight_a = backend.upload_tensor(
            tiled_right_np[:, :7], label="tiled-projection-weight-a"
        )
        tiled_weight_b = backend.upload_tensor(
            tiled_right_np[:, 7:], label="tiled-projection-weight-b"
        )
        readbacks_before_tiled = backend.cache_stats()["readback_calls"]
        tiled_outputs = backend.matmul_device_tiled(
            tiled_left, (tiled_weight_a, tiled_weight_b),
            weight_format="float32", output_features=19,
        )
        assert len(tiled_outputs) == 2
        assert backend.cache_stats()["readback_calls"] == readbacks_before_tiled

        # Chain the tiled projection outputs into another resident operator.
        # The only readback is after the complete projection -> SiLU chain.
        tiled_activated = [backend.silu_device(part) for part in tiled_outputs]
        assert backend.cache_stats()["readback_calls"] == readbacks_before_tiled
        tiled_result = np.concatenate(
            [backend.readback_tensor(part) for part in tiled_activated], axis=1
        )
        tiled_expected = tiled_left_np @ tiled_right_np
        tiled_expected = tiled_expected / (1.0 + np.exp(-np.clip(tiled_expected, -80.0, 80.0)))
        np.testing.assert_allclose(
            tiled_result, tiled_expected, rtol=2e-4, atol=2e-4
        )
        assert backend.cache_stats()["matmul_tiled_device_dispatches"] >= 2
        for part in tiled_activated:
            part.close()
        for part in tiled_outputs:
            part.close()
        tiled_weight_b.close()
        tiled_weight_a.close()
        tiled_left.close()

        # BF16 resident tiled projection: uint16 BF16 words are packed and
        # unpacked by the Vulkan shader, while accumulation/output stay FP32.
        bf16_left_np = rng.standard_normal((3, 10), dtype=np.float32)
        bf16_right_fp32 = rng.standard_normal((10, 18), dtype=np.float32)
        bf16_words = (bf16_right_fp32.view(np.uint32) >> 16).astype(np.uint16)
        bf16_right_roundtrip = (bf16_words.astype(np.uint32) << 16).view(np.float32)
        bf16_left = backend.upload_tensor(bf16_left_np, label="bf16-tiled-input")
        bf16_weight_a = backend.upload_tensor(
            bf16_words[:, :8], label="bf16-tiled-weight-a"
        )
        bf16_weight_b = backend.upload_tensor(
            bf16_words[:, 8:], label="bf16-tiled-weight-b"
        )
        bf16_readbacks_before = backend.cache_stats()["readback_calls"]
        resident_matmul_params_before = backend.cache_stats().get(
            "transfer_unspecified_matmul_params_upload_calls", 0
        )
        bf16_outputs = backend.matmul_device_tiled(
            bf16_left, (bf16_weight_a, bf16_weight_b),
            weight_format="bfloat16", output_features=18,
        )
        resident_matmul_stats = backend.cache_stats()
        assert resident_matmul_stats["transfer_unspecified_matmul_params_upload_calls"] > (
            resident_matmul_params_before
        )
        assert resident_matmul_stats["transfer_unspecified_matmul_params_upload_bytes"] > 0
        assert len(bf16_outputs) == 2
        assert backend.cache_stats()["readback_calls"] == bf16_readbacks_before
        bf16_result = np.concatenate(
            [backend.readback_tensor(part) for part in bf16_outputs], axis=1
        )
        np.testing.assert_allclose(
            bf16_result, bf16_left_np @ bf16_right_roundtrip,
            rtol=3e-3, atol=3e-3,
        )
        for part in bf16_outputs:
            part.close()
        bf16_weight_b.close()
        bf16_weight_a.close()
        bf16_left.close()

        added = backend.add(sample, sample * 2.0)
        np.testing.assert_allclose(added, sample * 3.0, rtol=1e-6, atol=1e-6)
        multiplied = backend.multiply(sample, sample)
        np.testing.assert_allclose(multiplied, sample * sample, rtol=1e-6, atol=1e-6)
        biased = backend.add_bias(sample, np.arange(8, dtype=np.float32))
        np.testing.assert_allclose(
            biased, sample + np.arange(8, dtype=np.float32), rtol=1e-6, atol=1e-6
        )

        from sifo.runtime.olmo3_graph import (
            apply_rope_sequence as cpu_rope,
            grouped_causal_attention_sequence as cpu_attention,
        )

        rope_q = rng.standard_normal((3, 4, 8), dtype=np.float32)
        rope_k = rng.standard_normal((3, 2, 8), dtype=np.float32)
        inv_freq = np.array([1.0, 0.3, 0.07, 0.01], dtype=np.float32)
        rope_actual = backend.apply_rope(
            rope_q, rope_k, inv_freq, start_position=5, attention_factor=1.2
        )
        rope_expected = cpu_rope(
            rope_q, rope_k, inv_freq, 1.2, start_position=5
        )
        np.testing.assert_allclose(rope_actual[0], rope_expected[0], rtol=2e-5, atol=2e-5)
        np.testing.assert_allclose(rope_actual[1], rope_expected[1], rtol=2e-5, atol=2e-5)

        attention_q = rng.standard_normal((2, 4, 8), dtype=np.float32)
        attention_k = rng.standard_normal((4, 2, 8), dtype=np.float32).astype(np.float16)
        attention_v = rng.standard_normal((4, 2, 8), dtype=np.float32).astype(np.float16)
        attention_actual = backend.grouped_attention(
            attention_q,
            np.transpose(attention_k, (1, 0, 2)),
            np.transpose(attention_v, (1, 0, 2)),
            num_query_heads=4,
            query_start_position=2,
            key_start_position=0,
            sliding_window=3,
        )
        attention_expected = cpu_attention(
            attention_q, attention_k, attention_v,
            num_query_heads=4,
            query_start_position=2,
            key_start_position=0,
            sliding_window=3,
        )
        np.testing.assert_allclose(
            attention_actual, attention_expected, rtol=5e-3, atol=5e-3
        )

        # Force a tiny per-binding budget so a 40-token context must be split
        # into five K/V pages and the two-token query must be tiled as well.
        # The merged result must match one-shot CPU causal attention.
        original_binding_budget = backend.safe_binding_bytes
        try:
            backend.safe_binding_bytes = 256
            paged_query = rng.standard_normal((2, 4, 8), dtype=np.float32)
            paged_keys = rng.standard_normal((40, 2, 8), dtype=np.float32).astype(np.float16)
            paged_values = rng.standard_normal((40, 2, 8), dtype=np.float32).astype(np.float16)
            page_dispatches_before = backend.cache_stats().get(
                "attention_kv_page_dispatches", 0
            )
            paged_actual = backend.grouped_attention(
                paged_query,
                np.transpose(paged_keys, (1, 0, 2)),
                np.transpose(paged_values, (1, 0, 2)),
                num_query_heads=4,
                query_start_position=38,
                key_start_position=0,
            )
            paged_expected = cpu_attention(
                paged_query, paged_keys, paged_values,
                num_query_heads=4,
                query_start_position=38,
                key_start_position=0,
            )
            np.testing.assert_allclose(
                paged_actual, paged_expected, rtol=5e-3, atol=5e-3
            )
            paged_stats = backend.cache_stats()
            assert paged_stats["attention_kv_page_dispatches"] - page_dispatches_before == 10
            assert paged_stats["attention_kv_max_page_tokens"] <= 8
        finally:
            backend.safe_binding_bytes = original_binding_budget

        # P3: resident KV ring append and GQA attention stay on-device.
        from sifo.runtime.device_kv_cache import DeviceKVCache

        kv_keys = rng.standard_normal((6, 2, 8), dtype=np.float32).astype(np.float16)
        kv_values = rng.standard_normal((6, 2, 8), dtype=np.float32).astype(np.float16)
        kv_query = rng.standard_normal((2, 4, 8), dtype=np.float32)
        kv_key_a = backend.upload_tensor(kv_keys[:3], label="p3-kv-key-prefill-a")
        kv_value_a = backend.upload_tensor(kv_values[:3], label="p3-kv-value-prefill-a")
        kv_key_b = backend.upload_tensor(kv_keys[3:], label="p3-kv-key-prefill-b")
        kv_value_b = backend.upload_tensor(kv_values[3:], label="p3-kv-value-prefill-b")
        kv_query_device = backend.upload_tensor(kv_query, label="p3-query-prefill")
        kv_cache = DeviceKVCache(
            backend, capacity=4, kv_heads=2, head_dim=8
        )
        try:
            readbacks_before_kv = backend.cache_stats()["readback_calls"]
            kv_cache.append(kv_key_a, kv_value_a, start_position=0)
            kv_cache.append(kv_key_b, kv_value_b, start_position=3)
            kv_output = kv_cache.attend(
                kv_query_device, num_query_heads=4,
                query_start_position=4, sliding_window=3,
            )
            assert backend.cache_stats()["readback_calls"] == readbacks_before_kv
            from sifo.runtime.olmo3_graph import grouped_causal_attention_sequence as cpu_attention
            kv_expected = cpu_attention(
                kv_query, kv_keys[-4:], kv_values[-4:],
                num_query_heads=4, query_start_position=4,
                key_start_position=2, sliding_window=3,
            )
            kv_actual = backend.readback_tensor(kv_output)
            np.testing.assert_allclose(kv_actual, kv_expected, rtol=5e-3, atol=5e-3)
            kv_output.close()

            # Append/decode after wraparound and verify unwindowed full attention.
            kv_key_c = backend.upload_tensor(kv_keys[0:1], label="p3-kv-key-decode")
            kv_value_c = backend.upload_tensor(kv_values[0:1], label="p3-kv-value-decode")
            decode_query_data = rng.standard_normal((1, 4, 8), dtype=np.float32)
            decode_query = backend.upload_tensor(
                decode_query_data, label="p3-query-decode",
            )
            kv_cache.append(kv_key_c, kv_value_c, start_position=6)
            decode_output = kv_cache.attend(
                decode_query, num_query_heads=4,
                query_start_position=6, sliding_window=None,
            )
            assert backend.cache_stats()["readback_calls"] == readbacks_before_kv + 1
            decode_expected = cpu_attention(
                decode_query_data,
                np.concatenate((kv_keys[3:], kv_keys[:1]), axis=0),
                np.concatenate((kv_values[3:], kv_values[:1]), axis=0),
                num_query_heads=4, query_start_position=6,
                key_start_position=3, sliding_window=None,
            )
            decode_actual = backend.readback_tensor(decode_output)
            np.testing.assert_allclose(decode_actual, decode_expected, rtol=5e-3, atol=5e-3)
            decode_output.close()
            decode_query.close()
            kv_key_c.close()
            kv_value_c.close()
            kv_cache.cancel()
            assert kv_cache.length == 0 and kv_cache.next_position == 7
            kv_cache.reset(start_position=100)
            assert kv_cache.length == 0 and kv_cache.next_position == 100

            # A single prefill chunk larger than capacity keeps only its newest
            # capacity tokens and preserves their logical order.
            large_keys = backend.upload_tensor(kv_keys, label="p3-kv-large-prefill-k")
            large_values = backend.upload_tensor(kv_values, label="p3-kv-large-prefill-v")
            boundary_query_data = rng.standard_normal((1, 4, 8), dtype=np.float32)
            boundary_query = backend.upload_tensor(boundary_query_data, label="p3-kv-boundary-query")
            readbacks_before_boundary = backend.cache_stats()["readback_calls"]
            kv_cache.append(large_keys, large_values, start_position=100)
            boundary_output = kv_cache.attend(
                boundary_query, num_query_heads=4,
                query_start_position=105, sliding_window=None,
            )
            assert backend.cache_stats()["readback_calls"] == readbacks_before_boundary
            boundary_expected = cpu_attention(
                boundary_query_data, kv_keys[-4:], kv_values[-4:],
                num_query_heads=4, query_start_position=105,
                key_start_position=102, sliding_window=None,
            )
            boundary_actual = backend.readback_tensor(boundary_output)
            np.testing.assert_allclose(
                boundary_actual, boundary_expected, rtol=5e-3, atol=5e-3
            )
            boundary_output.close()
            boundary_query.close()
            large_keys.close()
            large_values.close()
            kv_cache.cancel()
            assert kv_cache.length == 0 and kv_cache.next_position == 106
        finally:
            kv_cache.close()
            kv_query_device.close()
            kv_key_a.close()
            kv_value_a.close()
            kv_key_b.close()
            kv_value_b.close()

        # P4: run a synthetic four-layer OLMo 3 prefill through the full
        # resident graph and compare against the independent CPU reference.
        from sifo.runtime.olmo3_native import OLMo3Profile, SQLiteNativeOLMo3Model
        from sifo.runtime.olmo3_device_graph import OLMo3DeviceGraph
        from sifo.runtime.olmo3_graph import (
            OLMo3CPUReferenceGraph, rope_parameters,
        )

        profile = OLMo3Profile(
            layers=4, hidden_size=8, intermediate_size=12,
            attention_heads=2, kv_heads=1, head_dim=4,
            sliding_window=3, max_context=16, rms_norm_eps=1e-5,
            layer_types=(
                "sliding_attention", "sliding_attention",
                "sliding_attention", "full_attention",
            ),
        )
        tiny_config = {
            # rope_parameters() needs the same architecture dimensions as the CPU graph.
            "hidden_size": profile.hidden_size,
            "num_attention_heads": profile.attention_heads,
            "head_dim": profile.head_dim,
            "hidden_act": "silu",
            "qk_norm_mode": "full_projection",
            "rope_theta": 500000.0,
            "rope_scaling": {
                "rope_type": "yarn", "factor": 8.0,
                "original_max_position_embeddings": 2,
            },
        }
        tiny_rng = np.random.default_rng(20261230)
        tiny_weights = {}
        tiny_norms = {}
        resident_norms = {}
        tiny_bf16_tiles = {}
        owned_graph_tensors = []
        for layer_index in range(profile.layers):
            prefix = f"model.layers.{layer_index}."
            shapes = {
                "self_attn.q_proj.weight": (8, 8),
                "self_attn.k_proj.weight": (4, 8),
                "self_attn.v_proj.weight": (4, 8),
                "self_attn.o_proj.weight": (8, 8),
                "mlp.gate_proj.weight": (12, 8),
                "mlp.up_proj.weight": (12, 8),
                "mlp.down_proj.weight": (8, 12),
            }
            layer_map = {}
            for name, shape in shapes.items():
                matrix = tiny_rng.standard_normal(shape, dtype=np.float32) * 0.12
                full_name = prefix + name
                tiny_weights[full_name] = matrix
                tiny_bf16_tiles[full_name] = _bf16(matrix)
            for name, width in (
                ("self_attn.q_norm.weight", 8),
                ("self_attn.k_norm.weight", 4),
                ("post_attention_layernorm.weight", 8),
                ("post_feedforward_layernorm.weight", 8),
            ):
                vector = (1.0 + tiny_rng.standard_normal(width, dtype=np.float32) * 0.02)
                full_name = prefix + name
                layer_map[full_name] = vector
                tensor = backend.upload_tensor(vector, label=f"p4-norm-{layer_index}")
                resident_norms.setdefault(layer_index, {})[full_name] = tensor
                owned_graph_tensors.append(tensor)
            tiny_norms[layer_index] = layer_map

        class TinyCheckpoint:
            def __init__(self):
                self.config = tiny_config
                self.model_id = "tiny-p4-p5-smoke"

        class TinyModel:
            def __init__(self):
                self.profile = profile
                self.checkpoint = TinyCheckpoint()

            def layer(self, index):
                return tiny_norms[index]

            def linear(self, tensor_name, inputs, backend=None):
                # The Vulkan projector consumes checkpoint BF16 words. Keep the
                # CPU oracle on those exact source values rather than comparing
                # BF16 device weights against the pre-quantized FP32 generator.
                words = tiny_bf16_tiles[tensor_name]
                weight = (words.astype(np.uint32) << 16).view(np.float32)
                return inputs @ weight.T

            def embedding_rows(self, token_ids):
                return token_embeddings[np.asarray(tuple(token_ids), dtype=np.int64)]

            def embedding_row(self, token_id):
                return token_embeddings[int(token_id)]

            output_vocab_tensor_name = "lm_head.weight"

            @property
            def output_vocab_size(self):
                return 4

            def output_rows(self, start, stop):
                return tiny_bf16_tiles["lm_head.weight"][start:stop]

            def final_norm(self):
                return np.ones(profile.hidden_size, dtype=np.float32)

        token_embeddings = tiny_rng.standard_normal((4, 8), dtype=np.float32) * 0.2
        tiny_config.update({"vocab_size": 4, "true_vocab_size": 4})
        tiny_output_head = tiny_rng.standard_normal((4, 8), dtype=np.float32) * 0.15
        tiny_weights["lm_head.weight"] = tiny_output_head
        tiny_bf16_tiles["lm_head.weight"] = _bf16(tiny_output_head)

        tiny_cpu = OLMo3CPUReferenceGraph(
            TinyModel(), context_tokens=profile.max_context, kv_dtype=np.float16,
        )
        tiny_cpu_output = tiny_cpu.prefill_tokens([0, 1, 2])
        tiny_rope = {
            kind: rope_parameters(tiny_config, kind)
            for kind in set(profile.layer_types)
        }
        rope_devices = {
            kind: backend.upload_tensor(values[0], label=f"p4-rope-{kind}")
            for kind, values in tiny_rope.items()
        }
        final_norm_device = backend.upload_tensor(
            np.ones(profile.hidden_size, dtype=np.float32),
            label="p4-final-norm",
        )
        owned_graph_tensors.extend(rope_devices.values())
        owned_graph_tensors.append(final_norm_device)
        # Exercise the real SQLite-native bounded tile projector. The
        # in-memory tile reader stands in for the SQLite range API while
        # preserving BF16 source representation and bounded row reads.
        native_model = object.__new__(SQLiteNativeOLMo3Model)
        # linear_device uses checkpoint identity to namespace resident weight
        # cache entries. The synthetic range-reader still needs that identity.
        native_model.checkpoint = TinyCheckpoint()
        native_model._tensor_shapes = {
            name: matrix.shape for name, matrix in tiny_weights.items()
        }
        native_model.projection_source_itemsize = 2
        native_model.projection_tile_bytes = 48
        native_model._projection_tile = (
            lambda name, start, stop, *, max_read_bytes:
            tiny_bf16_tiles[name][start:stop]
        )
        tiny_device = OLMo3DeviceGraph(
            backend, profile,
            projector=lambda name, hidden: native_model.linear_device(
                name, hidden, backend=backend,
            ),
            layer_weights=resident_norms,
            final_norm_weight=final_norm_device,
            rope_frequencies={kind: tensor for kind, tensor in rope_devices.items()},
            rope_attention_factors={kind: values[1] for kind, values in tiny_rope.items()},
            context_tokens=profile.max_context,
            owned_tensors=owned_graph_tensors,
        )
        tiny_hidden = backend.upload_tensor(
            token_embeddings[:3], label="p4-tiny-prefill-input",
        )
        try:
            graph_readbacks_before = backend.cache_stats()["readback_calls"]
            tiny_device_output = tiny_device.forward(tiny_hidden)
            # No operator in the complete four-layer graph may read activations
            # back to the host; only the explicit test oracle readback is allowed.
            assert backend.cache_stats()["readback_calls"] == graph_readbacks_before
            tiny_device_actual = backend.readback_tensor(tiny_device_output)
            np.testing.assert_allclose(
                tiny_device_actual, tiny_cpu_output, rtol=1e-2, atol=1e-2,
            )
            assert tiny_device.position == 3
            tiny_device_output.close()

            # P5 end-to-end synthetic generation: final prompt row selection,
            # SQLite-style bounded BF16 output-head tiles, resident sampling,
            # then repeated one-token decode through the same KV cache.
            tiny_device.reset()
            tiny_cpu_generation = OLMo3CPUReferenceGraph(
                TinyModel(), context_tokens=profile.max_context, kv_dtype=np.float16,
            )
            prompt_ids = [0, 1, 2]
            cpu_hidden = tiny_cpu_generation.prefill_tokens(prompt_ids)
            prompt_device = backend.upload_tensor(
                token_embeddings[prompt_ids], label="p5-tiny-prompt",
            )
            gpu_hidden = tiny_device.forward(prompt_device)
            prompt_device.close()
            prompt_device = None
            history = list(prompt_ids)
            try:
                for decode_index in range(3):
                    cpu_logits = tiny_cpu_generation.logits(cpu_hidden[-1:])
                    expected_token = tiny_cpu_generation._sample(
                        cpu_logits, temperature=0.0, top_k=0, top_p=1.0,
                        rng=np.random.default_rng(20261230 + decode_index),
                        repeat_token_ids=history, repeat_penalty=1.25,
                    )
                    readbacks_before_sample = backend.cache_stats()["readback_calls"]
                    actual_token = tiny_device.sample_next_token(
                        gpu_hidden, output_head_name="lm_head.weight",
                        temperature=0.0, top_k=0, top_p=1.0,
                        repeat_token_ids=history, repeat_penalty=1.25,
                        random_value=0.5, vocabulary_size=4,
                    )
                    assert actual_token == expected_token
                    # Exactly one scalar token-ID readback per generation step.
                    assert backend.cache_stats()["readback_calls"] == readbacks_before_sample + 1
                    history.append(actual_token)
                    if decode_index < 2:
                        gpu_hidden.close()
                        cpu_hidden = tiny_cpu_generation.forward_token(
                            actual_token, tiny_cpu_generation.kv.length(0),
                        )[None, :]
                        next_input = backend.upload_tensor(
                            token_embeddings[actual_token:actual_token + 1],
                            label=f"p5-tiny-decode-{decode_index}",
                        )
                        gpu_hidden = tiny_device.forward(next_input)
                        next_input.close()
                assert tiny_device.position == 5
            finally:
                if gpu_hidden is not None and not gpu_hidden.closed:
                    gpu_hidden.close()
                if prompt_device is not None and not prompt_device.closed:
                    prompt_device.close()


            # Exercise incremental prefill followed by a one-token decode
            # through the same layer graph and device-resident KV state.
            tiny_device.reset()
            assert tiny_device.position == 0
            tiny_chunk_a = backend.upload_tensor(
                token_embeddings[:2], label="p4-tiny-prefill-chunk",
            )
            tiny_chunk_b = backend.upload_tensor(
                token_embeddings[2:3], label="p4-tiny-decode-token",
            )
            tiny_output_a = tiny_output_b = None
            try:
                chunk_readbacks_before = backend.cache_stats()["readback_calls"]
                tiny_output_a = tiny_device.forward(tiny_chunk_a)
                tiny_output_b = tiny_device.forward(tiny_chunk_b)
                assert backend.cache_stats()["readback_calls"] == chunk_readbacks_before
                assert tiny_device.position == 3
                chunked_actual = np.concatenate((
                    backend.readback_tensor(tiny_output_a),
                    backend.readback_tensor(tiny_output_b),
                ), axis=0)
                np.testing.assert_allclose(
                    chunked_actual, tiny_cpu_output, rtol=1e-2, atol=1e-2,
                )
            finally:
                if tiny_output_b is not None:
                    tiny_output_b.close()
                if tiny_output_a is not None:
                    tiny_output_a.close()
                tiny_chunk_b.close()
                tiny_chunk_a.close()
        finally:
            tiny_device.close()
            tiny_hidden.close()

        greedy = backend.sample_logits(
            np.array([0.5, 1.0, 3.0, 2.0], dtype=np.float32),
            temperature=0.0, top_k=0, top_p=1.0,
            repeat_token_ids=[], repeat_penalty=1.0, random_value=0.5,
        )
        assert greedy == 2
        penalized = backend.sample_logits(
            np.array([1.0, 2.0], dtype=np.float32),
            temperature=0.0, top_k=0, top_p=1.0,
            repeat_token_ids=[1], repeat_penalty=2.0, random_value=0.5,
        )
        assert penalized == 0
        top_one = backend.sample_logits(
            np.array([0.0, 3.0, 1.0], dtype=np.float32),
            temperature=0.7, top_k=1, top_p=1.0,
            repeat_token_ids=[], repeat_penalty=1.0, random_value=0.99,
        )
        assert top_one == 1

        # P5 kickoff: sample directly from a resident logits buffer. The
        # sampling dispatch must not read logits back; only the explicit
        # one-element token-ID boundary is permitted.
        resident_logits = backend.upload_tensor(
            np.array([0.5, 1.0, 3.0, 2.0], dtype=np.float32),
            label="p5-resident-logits",
        )
        resident_token = None
        try:
            resident_readbacks_before = backend.cache_stats()["readback_calls"]
            resident_token = backend.sample_logits_device(
                resident_logits,
                temperature=0.0, top_k=0, top_p=1.0,
                repeat_token_ids=[], repeat_penalty=1.0, random_value=0.5,
            )
            assert backend.cache_stats()["readback_calls"] == resident_readbacks_before
            assert resident_token.shape == (1,)
            assert backend.readback_tensor(resident_token).tolist() == [2.0]
        finally:
            if resident_token is not None:
                resident_token.close()
            resident_logits.close()

        # Resident path must preserve the existing repetition-penalty and
        # Top-K semantics as well as greedy selection.
        repeated_logits = backend.upload_tensor(
            np.array([1.0, 2.0], dtype=np.float32),
            label="p5-resident-repeat-logits",
        )
        repeated_token = None
        try:
            repeated_token = backend.sample_logits_device(
                repeated_logits,
                temperature=0.0, top_k=0, top_p=1.0,
                repeat_token_ids=[1], repeat_penalty=2.0, random_value=0.5,
            )
            assert backend.readback_tensor(repeated_token).tolist() == [0.0]
        finally:
            if repeated_token is not None:
                repeated_token.close()
            repeated_logits.close()

        topk_logits = backend.upload_tensor(
            np.array([0.0, 3.0, 1.0], dtype=np.float32),
            label="p5-resident-topk-logits",
        )
        topk_token = None
        try:
            topk_token = backend.sample_logits_device(
                topk_logits,
                temperature=0.7, top_k=1, top_p=1.0,
                repeat_token_ids=[], repeat_penalty=1.0, random_value=0.99,
            )
            assert backend.readback_tensor(topk_token).tolist() == [1.0]

            # Reject non-finite control values before dispatch. NaN temperature
            # can otherwise leave the shader's top-k candidate count at zero.
            invalid_parameters = (
                {"temperature": float("nan")},
                {"temperature": float("inf")},
                {"temperature": 1.0e100},
                {"top_p": float("nan")},
                {"top_p": 1.0e-100},
                {"repeat_penalty": float("nan")},
                {"random_value": float("nan")},
                {"random_value": 0.99999999},
                {"top_k": 1.5},
            )
            readbacks_before_invalid = backend.cache_stats()["readback_calls"]
            for override in invalid_parameters:
                arguments = {
                    "temperature": 0.7, "top_k": 1, "top_p": 1.0,
                    "repeat_token_ids": [], "repeat_penalty": 1.0,
                    "random_value": 0.5,
                }
                arguments.update(override)
                # Invalid out-of-range values must be rejected without a
                # NumPy overflow warning during the validation path.
                with warnings.catch_warnings():
                    warnings.simplefilter("error", RuntimeWarning)
                    with pytest.raises(ValueError, match="sampling parameters"):
                        backend.sample_logits_device(topk_logits, **arguments)
            assert backend.cache_stats()["readback_calls"] == readbacks_before_invalid
        finally:
            if topk_token is not None:
                topk_token.close()
            topk_logits.close()

        stats = backend.cache_stats()
        assert stats["dispatches"] >= 14
        assert stats["operator_dispatches"] >= 10
        assert stats["readback_bytes"] > 0
        assert stats["weight_cache_hits"] >= 1
        assert backend.capability_info["backend"] == "Vulkan"
    finally:
        backend.close()


def test_resident_matmul_uploads_and_reuses_cacheable_bf16_weight_tiles():
    if os.environ.get("SIFO_RUN_VULKAN_SMOKE") != "1":
        pytest.skip("set SIFO_RUN_VULKAN_SMOKE=1 to execute a real Vulkan adapter")

    os.environ["SIFO_VULKAN_ALLOW_SOFTWARE"] = "1"
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    backend = VulkanComputeBackend(
        force_fallback_adapter=True,
        allow_software_adapter=True,
        weight_cache_bytes=32 * 1024 * 1024,
        max_binding_bytes=8 * 1024 * 1024,
        available_device_memory_bytes=512 * 1024 * 1024,
    )
    left = first = second = None
    try:
        rng = np.random.default_rng(20261230)
        left_np = rng.standard_normal((1, 20), dtype=np.float32)
        source = rng.standard_normal((20, 24), dtype=np.float32)
        weight_bf16 = _bf16(source)
        reference_weight = (
            weight_bf16.astype(np.uint32) << np.uint32(16)
        ).view(np.float32)
        left = backend.upload_tensor(left_np, label="cacheable-resident-left")
        key = ("resident-cache-test", "lm_head.weight", 0, 24)

        first = backend.matmul_device(
            left, np.ascontiguousarray(weight_bf16),
            weight_format="bfloat16", cache_key=key,
        )
        first_result = backend.readback_tensor(first)
        first.close()
        first = None

        before = backend.cache_stats()
        second = backend.matmul_device(
            left, np.ascontiguousarray(weight_bf16),
            weight_format="bfloat16", cache_key=key,
        )
        second_result = backend.readback_tensor(second)
        after = backend.cache_stats()

        np.testing.assert_allclose(
            first_result, left_np @ reference_weight, rtol=3e-3, atol=3e-3
        )
        np.testing.assert_allclose(
            second_result, left_np @ reference_weight, rtol=3e-3, atol=3e-3
        )
        assert after["weight_cache_hits"] > before["weight_cache_hits"]
        assert after["upload_bytes"] == before["upload_bytes"] + 16
    finally:
        if second is not None:
            second.close()
        if first is not None:
            first.close()
        if left is not None:
            left.close()
        backend.close()
