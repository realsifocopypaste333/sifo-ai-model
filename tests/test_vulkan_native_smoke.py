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
        norm_expected = (
            sample * (1.0 / np.sqrt(np.mean(sample * sample, axis=-1, keepdims=True) + 1e-5))
        ) * norm_weight
        np.testing.assert_allclose(norm_actual, norm_expected, rtol=2e-5, atol=2e-5)

        silu_actual = backend.silu(sample)
        silu_expected = sample / (1.0 + np.exp(-np.clip(sample, -80.0, 80.0)))
        np.testing.assert_allclose(silu_actual, silu_expected, rtol=2e-5, atol=2e-5)

        # The resident path chains two real Vulkan dispatches without reading
        # the intermediate SiLU result back to NumPy.
        resident_input = backend.upload_tensor(sample, label="resident-input")
        resident_weight = backend.upload_tensor(norm_weight, label="resident-rms-weight")
        resident_norm = backend.rms_norm(resident_input, resident_weight, 1e-5)
        resident_silu = backend.silu(resident_norm)
        resident_twice = backend.add(resident_silu, resident_silu)
        resident_result = backend.readback_tensor(resident_twice)
        resident_norm_expected = (
            sample
            * (1.0 / np.sqrt(np.mean(sample * sample, axis=-1, keepdims=True) + 1e-5))
        ) * norm_weight
        resident_silu_expected = resident_norm_expected / (
            1.0 + np.exp(-np.clip(resident_norm_expected, -80.0, 80.0))
        )
        np.testing.assert_allclose(
            resident_result, resident_silu_expected * 2.0, rtol=2e-5, atol=2e-5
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

        # Resident GQA accepts FP16 KV payloads packed into uint32 words.
        attn_q_np = rng.standard_normal((2, 4, 8), dtype=np.float32)
        attn_k_np = rng.standard_normal((2, 5, 8), dtype=np.float32)
        attn_v_np = rng.standard_normal((2, 5, 8), dtype=np.float32)
        def pack_fp16_words(array):
            words = np.ascontiguousarray(array, dtype=np.float16).reshape(-1).view(np.uint16)
            if words.size % 2:
                words = np.pad(words, (0, 1))
            return words.view(np.uint32)
        attn_q = backend.upload_tensor(attn_q_np, label="resident-attention-q")
        attn_k = backend.upload_tensor(pack_fp16_words(attn_k_np), label="resident-attention-k")
        attn_v = backend.upload_tensor(pack_fp16_words(attn_v_np), label="resident-attention-v")
        attn_readbacks = backend.cache_stats()["readback_calls"]
        attn_out = backend.grouped_attention_device(
            attn_q, attn_k, attn_v, num_query_heads=4, num_kv_heads=2,
            key_tokens=5, head_dim=8, query_start_position=3,
        )
        assert backend.cache_stats()["readback_calls"] == attn_readbacks
        attn_ref = backend.grouped_attention(
            attn_q_np, attn_k_np, attn_v_np, num_query_heads=4,
            query_start_position=3,
        )
        np.testing.assert_allclose(
            backend.readback_tensor(attn_out), attn_ref, rtol=4e-3, atol=4e-3,
        )
        for tensor in (attn_out, attn_v, attn_k, attn_q):
            tensor.close()

        # Sampling returns a resident scalar token ID; only this boundary
        # needs a scalar readback to hand the token to the CPU tokenizer.
        logits_np = np.asarray([0.1, 1.7, -0.3, 0.9], dtype=np.float32)
        repeat_ids_np = np.asarray([3, 1], dtype=np.uint32)
        logits_device = backend.upload_tensor(logits_np, label="resident-sampling-logits")
        repeat_ids_device = backend.upload_tensor(repeat_ids_np, label="resident-sampling-repeat-ids")
        sample_readbacks = backend.cache_stats()["readback_calls"]
        sampled_device = backend.sample_logits_device(
            logits_device, repeat_ids_device, repeat_count=2,
            temperature=0.0, top_k=0, top_p=1.0,
            repeat_penalty=1.1, random_value=0.5,
        )
        assert backend.cache_stats()["readback_calls"] == sample_readbacks
        sampled_id = int(backend.readback_tensor(sampled_device)[0])
        expected_id = backend.sample_logits(
            logits_np, temperature=0.0, top_k=0, top_p=1.0,
            repeat_token_ids=[3, 1], repeat_penalty=1.1, random_value=0.5,
        )
        assert sampled_id == expected_id
        for tensor in (sampled_device, repeat_ids_device, logits_device):
            tensor.close()

        resident_stats = backend.cache_stats()
        assert resident_stats["device_tensor_dispatches"] >= 3
        assert resident_stats["device_tensor_output_bytes"] >= sample.nbytes * 3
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
        bf16_outputs = backend.matmul_device_tiled(
            bf16_left, (bf16_weight_a, bf16_weight_b),
            weight_format="bfloat16", output_features=18,
        )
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

        stats = backend.cache_stats()
        assert stats["dispatches"] >= 14
        assert stats["operator_dispatches"] >= 10
        assert stats["readback_bytes"] > 0
        assert stats["weight_cache_hits"] >= 1
        assert backend.capability_info["backend"] == "Vulkan"
    finally:
        backend.close()
