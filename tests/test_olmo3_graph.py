from __future__ import annotations

import numpy as np

from sifo.runtime.olmo3_graph import (
    OLMo3CPUReferenceGraph,
    OLMo3KVCache,
    apply_rope,
    apply_rope_sequence,
    grouped_causal_attention,
    grouped_causal_attention_sequence,
    grouped_causal_attention_parts,
    rms_norm,
    rope_parameters,
)
from sifo.runtime.olmo3_native import OLMo3Profile


def _config():
    return {
        "model_type": "olmo3",
        "architectures": ["Olmo3ForCausalLM"],
        "num_hidden_layers": 4,
        "hidden_size": 4,
        "intermediate_size": 8,
        "num_attention_heads": 2,
        "num_key_value_heads": 1,
        "head_dim": 2,
        "sliding_window": 3,
        "max_position_embeddings": 64,
        "rms_norm_eps": 1e-6,
        "qk_norm": True,
        "layer_types": ["sliding_attention", "sliding_attention",
                        "sliding_attention", "full_attention"],
        "rope_theta": 500000.0,
        "rope_scaling": {"rope_type": "yarn", "factor": 8.0},
        "qk_norm_mode": "full_projection",
        "vocab_size": 8,
        "tie_word_embeddings": True,
    }


def test_rms_norm_and_rope_primitives_are_finite_and_shape_preserving():
    x = np.array([[3.0, 4.0]], dtype=np.float32)
    result = rms_norm(x, np.ones(2, dtype=np.float32), 1e-6)
    assert result.shape == x.shape
    np.testing.assert_allclose(np.mean(result * result), 1.0, rtol=1e-5)

    q = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)
    k = np.array([[1.0, 0.0]], dtype=np.float32)
    inv, scale = rope_parameters(_config(), "sliding_attention")
    q_rot, k_rot = apply_rope(q, k, 2, inv, scale)
    assert q_rot.shape == q.shape
    assert k_rot.shape == k.shape
    assert np.isfinite(q_rot).all() and np.isfinite(k_rot).all()


def test_yarn_parameters_are_separate_for_full_attention():
    config = _config()
    config["hidden_size"] = 2048
    config["num_attention_heads"] = 16
    config["head_dim"] = 128
    sliding, sliding_scale = rope_parameters(config, "sliding_attention")
    full, full_scale = rope_parameters(config, "full_attention")
    assert not np.array_equal(sliding, full)
    assert sliding_scale == 1.0
    assert full_scale > 1.0


def test_grouped_causal_attention_expands_kv_heads_and_respects_window():
    query = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)
    keys = np.array([[[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]], dtype=np.float32)
    values = np.array([[[2.0, 0.0], [0.0, 4.0], [2.0, 4.0]]], dtype=np.float32)
    result = grouped_causal_attention(
        query, keys, values, num_query_heads=2, sliding_window=2,
    )
    assert result.shape == (2, 2)
    assert np.isfinite(result).all()


def test_grouped_attention_matches_explicit_kv_repeat_without_materializing_groups():
    rng = np.random.default_rng(27)
    query = rng.normal(size=(8, 16)).astype(np.float32)
    keys = rng.normal(size=(2, 19, 16)).astype(np.float32)
    values = rng.normal(size=(2, 19, 16)).astype(np.float32)

    actual = grouped_causal_attention(
        query, keys, values, num_query_heads=8,
    )
    expanded_keys = np.repeat(keys, 4, axis=0)
    expanded_values = np.repeat(values, 4, axis=0)
    scores = np.einsum("hd,htd->ht", query, expanded_keys) / np.sqrt(16.0)
    scores -= np.max(scores, axis=-1, keepdims=True)
    probs = np.exp(scores)
    probs /= np.sum(probs, axis=-1, keepdims=True)
    expected = np.einsum("ht,htd->hd", probs, expanded_values)
    np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-6)


def test_kv_cache_uses_ring_window_for_swa_and_full_context_for_global_layers():
    profile = OLMo3Profile.from_config(_config())
    cache = OLMo3KVCache(profile, context_tokens=8)
    for position in range(5):
        key = np.full((1, 2), position, dtype=np.float32)
        cache.append(0, position, key, key)
        cache.append(3, position, key, key)
    swa, _ = cache.view(0)
    full, _ = cache.view(3)
    assert swa.shape == (1, 3, 2)
    assert full.shape == (1, 5, 2)
    np.testing.assert_array_equal(swa[0, :, 0], [2, 3, 4])
    np.testing.assert_array_equal(full[0, :, 0], [0, 1, 2, 3, 4])


def test_kv_cache_allocates_capacity_on_demand_and_bounds_rollback_after_ring_wrap():
    profile = OLMo3Profile.from_config(_config())
    cache = OLMo3KVCache(profile, context_tokens=8)
    first = np.ones((1, 2), dtype=np.float32)
    for layer_index in range(profile.layers):
        cache.append(layer_index, 0, first, first)
    assert cache._layers[3].keys.shape[1] == 1
    assert cache.nbytes < 8 * 1 * 2 * 2 * np.dtype(np.float16).itemsize

    for position in range(1, 6):
        key = np.full((1, 2), position, dtype=np.float32)
        for layer_index in range(profile.layers):
            cache.append(layer_index, position, key, key)
    assert cache._layers[0].keys.shape[1] == 3
    assert not cache.can_truncate(3)
    assert cache.can_truncate(6)
    cache.truncate(0)
    assert cache.nbytes == 0
    assert cache.length(0) == 0


def test_kv_cache_returns_zero_copy_slices_until_ring_wraps():
    profile = OLMo3Profile.from_config(_config())
    cache = OLMo3KVCache(profile, context_tokens=8)
    for position in range(2):
        key = np.full((1, 2), position, dtype=np.float32)
        cache.append(0, position, key, key)
    keys, values = cache.view(0)
    assert np.shares_memory(keys, cache._layers[0].keys)
    assert np.shares_memory(values, cache._layers[0].values)


def test_kv_cache_preserves_chronological_order_after_multiple_wraps():
    profile = OLMo3Profile.from_config(_config())
    cache = OLMo3KVCache(profile, context_tokens=8)
    for position in range(8):
        key = np.full((1, 2), position, dtype=np.float32)
        cache.append(0, position, key, key)
    keys, values = cache.view(0)
    np.testing.assert_array_equal(keys[0, :, 0], [5, 6, 7])
    np.testing.assert_array_equal(values[0, :, 0], [5, 6, 7])


class _FakeCheckpoint:
    config = _config()

    def encode(self, text):
        return [1, 2]

    def decode(self, token_ids, *, skip_special_tokens=True):
        return " ".join(str(token_id) for token_id in token_ids)


class _FakeStager:
    def get(self, name):
        raise AssertionError(f"unexpected tensor request: {name}")


class _FakeModel:
    def __init__(self):
        self.checkpoint = _FakeCheckpoint()
        self.profile = OLMo3Profile.from_config(self.checkpoint.config)
        rng = np.random.default_rng(42)
        self.embedding_table = rng.normal(0, 0.1, (8, 4)).astype(np.float32)
        self.final_norm_weight = np.ones(4, dtype=np.float32)
        self.stager = _FakeStager()
        self.layers = []
        for _ in range(4):
            self.layers.append({
                "model.layers.0.self_attn.q_proj.weight": np.eye(4, dtype=np.float32),
            })
        self.layers = []
        for _ in range(4):
            weights = {}
            prefix = "model.layers.0."
            attn = prefix + "self_attn."
            weights[attn + "q_proj.weight"] = np.eye(4, dtype=np.float32)
            weights[attn + "k_proj.weight"] = np.ones((2, 4), dtype=np.float32) * 0.1
            weights[attn + "v_proj.weight"] = np.ones((2, 4), dtype=np.float32) * 0.2
            weights[attn + "o_proj.weight"] = np.eye(4, dtype=np.float32)
            weights[attn + "q_norm.weight"] = np.ones(4, dtype=np.float32)
            weights[attn + "k_norm.weight"] = np.ones(2, dtype=np.float32)
            weights[prefix + "post_attention_layernorm.weight"] = np.ones(4, dtype=np.float32)
            weights[prefix + "post_feedforward_layernorm.weight"] = np.ones(4, dtype=np.float32)
            weights[prefix + "mlp.gate_proj.weight"] = rng.normal(0, 0.1, (8, 4)).astype(np.float32)
            weights[prefix + "mlp.up_proj.weight"] = rng.normal(0, 0.1, (8, 4)).astype(np.float32)
            weights[prefix + "mlp.down_proj.weight"] = rng.normal(0, 0.1, (4, 8)).astype(np.float32)
            self.layers.append(weights)

    def embedding(self):
        return self.embedding_table

    def embedding_row(self, token_id):
        return self.embedding_table[token_id]

    def output_rows(self, start, stop):
        return self.embedding_table[start:stop]

    @property
    def output_vocab_size(self):
        return self.embedding_table.shape[0]

    def final_norm(self):
        return self.final_norm_weight

    def layer(self, index):
        prefix = f"model.layers.{index}."
        return {
            prefix + name.removeprefix("model.layers.0."): value
            for name, value in self.layers[index].items()
        }


def test_olmo3_cpu_reference_graph_runs_token_through_all_layers():
    model = _FakeModel()
    graph = OLMo3CPUReferenceGraph(model, context_tokens=8)
    first = graph.forward_token(1, 0)
    second = graph.forward_token(2, 1)
    assert first.shape == (1, 4)
    assert second.shape == (1, 4)
    assert np.isfinite(first).all() and np.isfinite(second).all()
    logits = graph.logits(second)
    assert logits.shape == (8,)
    graph.reset()
    assert graph.kv.length(0) == 0


def test_incremental_prefill_matches_one_shot_prefill_and_keeps_absolute_positions():
    tokens = [1, 2, 3, 4, 5]
    one_shot = OLMo3CPUReferenceGraph(_FakeModel(), context_tokens=8)
    expected_hidden = one_shot.prefill_tokens(tokens)
    expected_logits = one_shot.logits(expected_hidden[-1:])

    incremental = OLMo3CPUReferenceGraph(_FakeModel(), context_tokens=8)
    incremental.prefill_tokens(tokens[:2])
    actual_hidden = incremental.prefill_tokens(tokens[2:])
    actual_logits = incremental.logits(actual_hidden[-1:])

    assert incremental._position == len(tokens)
    assert all(incremental.kv.length(i) == len(tokens) for i in range(incremental.profile.layers))
    np.testing.assert_allclose(actual_logits, expected_logits, rtol=1e-5, atol=1e-6)


def test_incremental_prefill_after_rollback_matches_fresh_prefill():
    prefix = [1, 2, 3]
    suffix = [5, 6]
    reused = OLMo3CPUReferenceGraph(_FakeModel(), context_tokens=8)
    reused.prefill_tokens(prefix)
    reused.kv.truncate(2)
    reused._position = 2
    actual_hidden = reused.prefill_tokens(suffix)
    actual_logits = reused.logits(actual_hidden[-1:])

    fresh = OLMo3CPUReferenceGraph(_FakeModel(), context_tokens=8)
    expected_hidden = fresh.prefill_tokens(prefix[:2] + suffix)
    expected_logits = fresh.logits(expected_hidden[-1:])
    np.testing.assert_allclose(actual_logits, expected_logits, rtol=1e-5, atol=1e-6)


def test_olmo3_cpu_graph_generates_autoregressively_without_external_runtime():
    graph = OLMo3CPUReferenceGraph(_FakeModel(), context_tokens=8)
    output = graph.generate("hello", max_new_tokens=3, temperature=0, top_k=1, top_p=1)
    assert output
    assert len(output.split()) <= 3


def test_olmo3_graph_dispatches_dense_products_to_optional_backend():
    class RecordingBackend:
        def __init__(self):
            self.calls = 0

        def matmul(self, left, right):
            self.calls += 1
            return np.matmul(left, right)

        def rms_norm(self, values, weight, eps):
            x = np.asarray(values, dtype=np.float32)
            w = np.asarray(weight, dtype=np.float32)
            return x * (1.0 / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + eps)) * w

        def silu(self, values):
            x = np.asarray(values, dtype=np.float32)
            return x / (1.0 + np.exp(-np.clip(x, -80.0, 80.0)))

        def add(self, left, right):
            return np.asarray(left, dtype=np.float32) + np.asarray(right, dtype=np.float32)

        def multiply(self, left, right):
            return np.asarray(left, dtype=np.float32) * np.asarray(right, dtype=np.float32)

        def apply_rope(self, query, key, inv_freq, *, start_position, attention_factor=1.0):
            return apply_rope(
                query, key, start_position, inv_freq, attention_factor, backend=None
            )

        def grouped_attention(
            self, query, keys, values, *, num_query_heads,
            query_start_position=0, key_start_position=0, sliding_window=None,
        ):
            return grouped_causal_attention_sequence(
                query, np.transpose(keys, (1, 0, 2)),
                np.transpose(values, (1, 0, 2)),
                num_query_heads=num_query_heads,
                query_start_position=query_start_position,
                key_start_position=key_start_position,
                sliding_window=sliding_window,
                backend=None,
            )

    backend = RecordingBackend()
    graph = OLMo3CPUReferenceGraph(_FakeModel(), context_tokens=8, backend=backend)
    hidden = graph.forward_token(1, 0)
    logits = graph.logits(hidden)
    assert hidden.shape == (1, 4)
    assert logits.shape == (8,)
    assert backend.calls > 0



def test_kv_cache_exposes_zero_copy_chronological_spans_after_wrap():
    profile = OLMo3Profile.from_config(_config())
    cache = OLMo3KVCache(profile, context_tokens=8)
    for position in range(8):
        key = np.full((1, 2), position, dtype=np.float32)
        value = key + 0.25
        cache.append(0, position, key, value)

    parts = cache.view_parts(0)
    assert len(parts) == 2
    assert all(np.shares_memory(keys, cache._layers[0].keys) for keys, _ in parts)
    assert all(np.shares_memory(values, cache._layers[0].values) for _, values in parts)
    np.testing.assert_array_equal(
        np.concatenate([keys[0, :, 0] for keys, _ in parts]), [5, 6, 7]
    )


def test_attention_over_ring_spans_matches_contiguous_reference():
    rng = np.random.default_rng(2026)
    query = rng.normal(size=(8, 16)).astype(np.float32)
    keys = rng.normal(size=(2, 19, 16)).astype(np.float32)
    values = rng.normal(size=(2, 19, 16)).astype(np.float32)
    split = 7
    parts = ((keys[:, :split], values[:, :split]),
             (keys[:, split:], values[:, split:]))

    actual = grouped_causal_attention_parts(
        query, parts, num_query_heads=8
    )
    expected = grouped_causal_attention(
        query, keys, values, num_query_heads=8
    )
    np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-6)


def test_prefill_only_computes_logits_for_final_prompt_token():
    model = _FakeModel()
    model.checkpoint.encode = lambda text: [1, 2, 3, 4]
    graph = OLMo3CPUReferenceGraph(model, context_tokens=8)
    original_logits = graph.logits
    calls = []

    def counted_logits(hidden, **kwargs):
        calls.append(hidden.copy())
        return original_logits(hidden, **kwargs)

    graph.logits = counted_logits
    graph.generate("a longer prompt", max_new_tokens=2, temperature=0, top_k=1, top_p=1)
    # One logits pass for the last prompt token and one for the first generated
    # token. The other prompt positions never need vocabulary projection.
    assert len(calls) == 2



def test_attention_accumulates_fp32_directly_from_fp16_kv_spans():
    rng = np.random.default_rng(4815)
    query = rng.normal(size=(8, 32)).astype(np.float32)
    keys = rng.normal(size=(2, 513, 32)).astype(np.float16)
    values = rng.normal(size=(2, 513, 32)).astype(np.float16)
    parts = (
        (keys[:, :109], values[:, :109]),
        (keys[:, 109:377], values[:, 109:377]),
        (keys[:, 377:], values[:, 377:]),
    )

    actual = grouped_causal_attention_parts(
        query, parts, num_query_heads=8
    )
    grouped_query = query.reshape(2, 4, 32)
    keys32 = keys.astype(np.float32)
    values32 = values.astype(np.float32)
    scores = np.einsum("hgd,htd->hgt", grouped_query, keys32, optimize=True)
    scores *= 1.0 / np.sqrt(32.0)
    scores -= np.max(scores, axis=-1, keepdims=True)
    probabilities = np.exp(scores)
    probabilities /= probabilities.sum(axis=-1, keepdims=True)
    expected = np.einsum(
        "hgt,htd->hgd", probabilities, values32, optimize=True
    ).reshape(8, 32)
    np.testing.assert_allclose(actual, expected, rtol=2e-5, atol=2e-6)



def test_top_p_with_top_k_compacts_to_candidates_and_matches_reference():
    rng = np.random.default_rng(7781)
    logits = rng.normal(size=4096).astype(np.float32)
    original = logits.copy()
    temperature = 0.73
    top_k = 37
    top_p = 0.88
    seed = 912

    actual = OLMo3CPUReferenceGraph._sample(
        logits, temperature=temperature, top_k=top_k, top_p=top_p,
        rng=np.random.default_rng(seed),
    )

    values = original / temperature
    keep = np.argpartition(values, -top_k)[-top_k:]
    candidate_values = values[keep]
    candidate_values = candidate_values - np.max(candidate_values)
    probabilities = np.exp(candidate_values)
    probabilities /= probabilities.sum()
    order = np.argsort(probabilities)[::-1]
    cumulative = np.cumsum(probabilities[order])
    remove = cumulative - probabilities[order] >= top_p
    probabilities[order[remove]] = 0.0
    probabilities /= probabilities.sum()
    expected = int(keep[np.random.default_rng(seed).choice(len(keep), p=probabilities)])

    assert actual == expected
    np.testing.assert_array_equal(logits, original)


def test_graph_logits_keeps_bf16_vocabulary_tiles_on_capable_backend():
    source=np.arange(32,dtype=np.float32).reshape(8,4)/9.0
    bits=source.view(np.uint32)
    words=((bits+0x7FFF+((bits>>16)&1))>>16).astype(np.uint16)
    seen=[]

    class Checkpoint:
        model_id="fixture"
        config={"vocab_size":8}
    class Model:
        checkpoint=Checkpoint()
        output_vocab_projection_bytes_bf16=words.nbytes
        output_vocab_tensor_name="lm_head.weight"
        @property
        def output_vocab_size(self): return 8
        def output_rows(self,start,stop): return words[start:stop]
    class Backend:
        def matmul_bf16_weighted(self,left,right,*,cache_key,cache_model_bytes=None):
            seen.append((right.dtype,cache_key,cache_model_bytes))
            decoded=(right.astype(np.uint32)<<16).view(np.float32)
            return left@decoded

    graph=object.__new__(OLMo3CPUReferenceGraph)
    graph.model=Model()
    graph.backend=Backend()
    hidden=np.array([[1.0,0.5,-0.25,2.0]],dtype=np.float32)
    logits=graph.logits(hidden,vocab_tile=3)
    expected=hidden@((words.astype(np.uint32)<<16).view(np.float32)).T
    np.testing.assert_allclose(logits,expected.reshape(-1),rtol=1e-6,atol=1e-6)
    assert len(seen)==3
    assert all(dtype==np.uint16 for dtype,_,_ in seen)
    assert all(key[0]=="fixture" for _,key,_ in seen)



def test_generation_decodes_only_once_when_no_stop_strings_are_configured():
    model = _FakeModel()
    calls = []
    original_decode = model.checkpoint.decode

    def counted_decode(token_ids, *, skip_special_tokens=True):
        calls.append(tuple(token_ids))
        return original_decode(token_ids, skip_special_tokens=skip_special_tokens)

    model.checkpoint.decode = counted_decode
    graph = OLMo3CPUReferenceGraph(model, context_tokens=8)
    result = graph.generate(
        "hello", max_new_tokens=4, temperature=0, top_k=1, top_p=1,
    )
    assert result
    assert len(calls) == 1


def test_generation_checks_stop_strings_only_when_configured():
    model = _FakeModel()
    calls = []
    original_decode = model.checkpoint.decode

    def counted_decode(token_ids, *, skip_special_tokens=True):
        calls.append(tuple(token_ids))
        return original_decode(token_ids, skip_special_tokens=skip_special_tokens)

    model.checkpoint.decode = counted_decode
    graph = OLMo3CPUReferenceGraph(model, context_tokens=8)
    result = graph.generate(
        "hello", max_new_tokens=4, temperature=0, top_k=1, top_p=1, stop=[" "],
    )
    assert result
    assert len(calls) >= 2



def test_sampler_repeat_penalty_does_not_mutate_input_logits():
    logits=np.array([1.0,-2.0,3.0,4.0],dtype=np.float32)
    original=logits.copy()
    selected=OLMo3CPUReferenceGraph._sample(
        logits,temperature=0.8,top_k=3,top_p=0.9,
        rng=np.random.default_rng(19),repeat_token_ids=[0,1,3],
        repeat_penalty=1.2,
    )
    assert 0 <= selected < logits.size
    np.testing.assert_array_equal(logits,original)



def test_generation_builds_only_the_requested_repetition_history_tail():
    model=_FakeModel()
    model.checkpoint.encode=lambda text:[2,3,4,5,6]
    captured=[]
    graph=OLMo3CPUReferenceGraph(model,context_tokens=16)

    def sample(logits,**kwargs):
        captured.append(list(kwargs["repeat_token_ids"]))
        return 1

    graph._sample=sample
    graph.generate(
        "prompt",max_new_tokens=3,temperature=0,top_k=1,top_p=1,
        repeat_last_n=3,
    )
    assert captured == [[4,5,6],[5,6,1],[6,1,1]]



def test_online_attention_respects_sliding_window_across_multiple_spans():
    rng=np.random.default_rng(558)
    query=rng.normal(size=(4,16)).astype(np.float32)
    keys=rng.normal(size=(1,700,16)).astype(np.float16)
    values=rng.normal(size=(1,700,16)).astype(np.float16)
    parts=((keys[:,:123],values[:,:123]),
           (keys[:,123:511],values[:,123:511]),
           (keys[:,511:],values[:,511:]))
    actual=grouped_causal_attention_parts(
        query,parts,num_query_heads=4,sliding_window=321,
    )
    selected_keys=keys[:,-321:].astype(np.float32)
    selected_values=values[:,-321:].astype(np.float32)
    scores=np.einsum(
        "hgd,htd->hgt",query.reshape(1,4,16),selected_keys,optimize=True
    )/np.sqrt(16.0)
    scores-=np.max(scores,axis=-1,keepdims=True)
    probabilities=np.exp(scores)
    probabilities/=probabilities.sum(axis=-1,keepdims=True)
    expected=np.einsum(
        "hgt,htd->hgd",probabilities,selected_values,optimize=True
    ).reshape(4,16)
    np.testing.assert_allclose(actual,expected,rtol=2e-5,atol=2e-6)



def test_graph_requests_fused_qkv_and_gate_up_projection_groups():
    model=_FakeModel()
    graph=OLMo3CPUReferenceGraph(model,context_tokens=8)
    calls=[]
    original=graph._project_many

    def recording(x,weights,names):
        calls.append(tuple(names))
        return original(x,weights,names)

    graph._project_many=recording
    hidden=graph.forward_token(1,0)
    assert hidden.shape==(1,4)
    expected = []
    for layer_index in range(4):
        prefix = f"model.layers.{layer_index}."
        expected.extend([
            (
                prefix + "self_attn.q_proj.weight",
                prefix + "self_attn.k_proj.weight",
                prefix + "self_attn.v_proj.weight",
            ),
            (
                prefix + "mlp.gate_proj.weight",
                prefix + "mlp.up_proj.weight",
            ),
        ])
    assert calls == expected



def test_batched_rope_matches_per_position_reference():
    rng=np.random.default_rng(828)
    q=rng.normal(size=(7,4,16)).astype(np.float32)
    k=rng.normal(size=(7,2,16)).astype(np.float32)
    inv=np.arange(8,dtype=np.float32)/100.0+0.001
    actual_q,actual_k=apply_rope_sequence(q,k,inv,1.17,start_position=9)
    expected=[
        apply_rope(q[i],k[i],9+i,inv,1.17)
        for i in range(q.shape[0])
    ]
    np.testing.assert_allclose(actual_q,np.stack([x[0] for x in expected]),rtol=1e-6,atol=1e-6)
    np.testing.assert_allclose(actual_k,np.stack([x[1] for x in expected]),rtol=1e-6,atol=1e-6)


def test_sequence_online_attention_matches_single_token_gqa_with_causal_mask():
    rng=np.random.default_rng(829)
    query=rng.normal(size=(19,8,16)).astype(np.float32)
    keys=rng.normal(size=(19,2,16)).astype(np.float16)
    values=rng.normal(size=(19,2,16)).astype(np.float16)
    for window in (None,5):
        # Masked online softmax must not evaluate invalid -inf - -inf
        # arithmetic, even for query/key tiles with no causal overlap.
        with np.errstate(invalid="raise"):
            actual=grouped_causal_attention_sequence(
                query,keys,values,num_query_heads=8,sliding_window=window,
                query_tile_tokens=6,key_tile_tokens=7,
            )
        expected=[]
        for position in range(query.shape[0]):
            if window is None:
                start=0
            else:
                start=max(0,position-window+1)
            expected.append(grouped_causal_attention(
                query[position],
                keys[start:position+1].transpose(1,0,2),
                values[start:position+1].transpose(1,0,2),
                num_query_heads=8,
            ))
        np.testing.assert_allclose(
            actual,np.stack(expected),rtol=2e-5,atol=2e-6
        )


def test_batched_kv_append_matches_sequential_ring_cache():
    profile=OLMo3Profile.from_config(_config())
    rng=np.random.default_rng(830)
    keys=rng.normal(size=(8,1,2)).astype(np.float32)
    values=rng.normal(size=(8,1,2)).astype(np.float32)
    batch=OLMo3KVCache(profile,context_tokens=8,dtype=np.float16)
    sequential=OLMo3KVCache(profile,context_tokens=8,dtype=np.float16)
    for layer in (0,3):
        batch.append_many(layer,0,keys,values)
        for position in range(8):
            sequential.append(layer,position,keys[position],values[position])
        bk,bv=batch.view(layer)
        sk,sv=sequential.view(layer)
        np.testing.assert_array_equal(bk,sk)
        np.testing.assert_array_equal(bv,sv)


def test_batched_prefill_matches_sequential_token_forward_and_kv_state(monkeypatch):
    from sifo.runtime import olmo3_graph as graph_module

    monkeypatch.setattr(graph_module, "_PREFILL_CHUNK_TOKENS", 2)
    token_ids=[1,2,3,4,5,6]
    batch_graph=OLMo3CPUReferenceGraph(_FakeModel(),context_tokens=8)
    reference_graph=OLMo3CPUReferenceGraph(_FakeModel(),context_tokens=8)
    actual=batch_graph.prefill_tokens(token_ids)
    expected=np.concatenate([
        reference_graph.forward_token(token_id,position)
        for position,token_id in enumerate(token_ids)
    ],axis=0)
    np.testing.assert_allclose(actual,expected,rtol=3e-5,atol=3e-6)
    assert batch_graph._position==len(token_ids)
    for layer in range(batch_graph.profile.layers):
        actual_keys,actual_values=batch_graph.kv.view(layer)
        expected_keys,expected_values=reference_graph.kv.view(layer)
        np.testing.assert_array_equal(actual_keys,expected_keys)
        np.testing.assert_array_equal(actual_values,expected_values)


def test_generate_uses_batched_prefill_once():
    graph=OLMo3CPUReferenceGraph(_FakeModel(),context_tokens=8)
    calls=[]
    original=graph.prefill_tokens
    def counted(ids, **kwargs):
        calls.append((tuple(ids), set(kwargs)))
        return original(ids, **kwargs)
    graph.prefill_tokens=counted
    assert graph.generate(
        "hello",max_new_tokens=2,temperature=0,top_k=1,top_p=1
    )
    assert calls==[((1,2), {"cancel_event", "progress_callback"})]






def test_generate_streams_text_fragments_as_tokens_are_decoded():
    model = _FakeModel()
    model.checkpoint.encode = lambda _text: (_ for _ in ()).throw(
        AssertionError("pre-tokenized prompts must not be encoded again")
    )
    decoder_args = {}

    class _Decoder:
        def step(self, token_id):
            return str(token_id)

    class _Tokenizer:
        def decode_stream(self, *, ids=None, skip_special_tokens=False):
            decoder_args["ids"] = ids
            decoder_args["skip_special_tokens"] = skip_special_tokens
            return _Decoder()

    model.checkpoint.tokenizer = lambda: _Tokenizer()
    graph = OLMo3CPUReferenceGraph(model, context_tokens=8)
    token_ids = iter([2, 3, 4])
    graph._sample = lambda _logits, **_kwargs: next(token_ids)
    fragments = []

    result = graph.generate(
        "hello", max_new_tokens=3, temperature=0, top_k=1, top_p=1,
        prompt_token_ids=[1, 2], token_callback=fragments.append,
    )

    assert decoder_args == {"ids": [1, 2], "skip_special_tokens": True}
    assert len(fragments) == 3
    assert "".join(fragments) == result


def test_batched_prefill_can_be_cancelled_between_layers_and_resets_kv_state():
    import threading
    graph=OLMo3CPUReferenceGraph(_FakeModel(),context_tokens=8)
    cancel=threading.Event()
    progress=[]
    def on_progress(item):
        progress.append(item)
        if item.get("layer_index")==0:
            cancel.set()

    from sifo.runtime.olmo3_graph import GenerationCancelledError
    import pytest
    with pytest.raises(GenerationCancelledError,match="between transformer layers"):
        graph.prefill_tokens(
            [1,2,3,4],cancel_event=cancel,progress_callback=on_progress,
        )
    assert graph._position==0
    assert graph.kv.length(0)==0
    assert len(progress) > 1
    assert progress[-1]["layer_index"] == 0
    assert progress[-1]["detail"].startswith("Completed transformer layer 1/")


def test_sequence_attention_checks_cancellation_between_query_tiles():
    import threading
    import pytest
    from sifo.runtime.olmo3_graph import GenerationCancelledError

    rng=np.random.default_rng(9912)
    query=rng.normal(size=(20,4,8)).astype(np.float32)
    keys=rng.normal(size=(20,2,8)).astype(np.float16)
    values=rng.normal(size=(20,2,8)).astype(np.float16)
    event=threading.Event()
    class CancellingEvent:
        def __init__(self): self.calls=0
        def is_set(self):
            self.calls+=1
            return self.calls>1
    with pytest.raises(GenerationCancelledError,match="during attention"):
        grouped_causal_attention_sequence(
            query,keys,values,num_query_heads=4,
            query_tile_tokens=4,key_tile_tokens=5,
            cancel_event=CancellingEvent(),
        )



def test_fallback_stream_decoder_reduces_full_prefix_decode_work():
    model = _FakeModel()
    graph = OLMo3CPUReferenceGraph(model, context_tokens=16)
    token_ids = iter([2, 3, 4, 5, 6, 7, 2, 3, 4])
    decode_lengths = []

    def counted_decode(ids, *, skip_special_tokens=True):
        decode_lengths.append(len(ids))
        return " ".join(str(token_id) for token_id in ids)

    model.checkpoint.decode = counted_decode
    graph._sample = lambda _logits, **_kwargs: next(token_ids)
    fragments = []
    result = graph.generate(
        "hello", max_new_tokens=9, temperature=0, top_k=1, top_p=1,
        prompt_token_ids=[1, 2], token_callback=fragments.append,
    )

    assert decode_lengths == [1, 4, 8, 9]
    assert "".join(fragments) == result


def test_graph_logits_uses_resident_int8_vocab_without_loading_host_tiles():
    seen = []

    class Checkpoint:
        model_id = "fixture"
        config = {"vocab_size": 5}

    class Model:
        checkpoint = Checkpoint()
        projection_weight_format = "int8"
        output_vocab_tensor_name = "lm_head.weight"
        output_vocab_projection_bytes_int8 = 1024

        @property
        def output_vocab_size(self):
            return 5

        def output_rows(self, start, stop):
            raise AssertionError("resident output-head weights must not be reread from host")

    class Backend:
        def matmul_int8_weighted(self, left, right, *, cache_key, cache_model_bytes=None):
            return left @ np.zeros(right.shape, dtype=np.float32)

        def has_cached_int8_weight(self, cache_key, weight_shape, *, left_rows=1):
            seen.append(("check", cache_key, weight_shape, left_rows))
            return True

        def matmul_int8_cached(self, left, weight_shape, *, cache_key):
            start = int(cache_key[2])
            return np.full((left.shape[0], weight_shape[1]), float(start), dtype=np.float32)

    graph = object.__new__(OLMo3CPUReferenceGraph)
    graph.model = Model()
    graph.backend = Backend()
    logits = graph.logits(np.ones((1, 4), dtype=np.float32), vocab_tile=2)

    np.testing.assert_array_equal(logits, np.array([0, 0, 2, 2, 4], dtype=np.float32))
    assert len(seen) == 3
    assert all(item[0] == "check" for item in seen)


def test_default_logits_vocabulary_tile_reduces_per_token_dispatch_count():
    calls = []

    class Checkpoint:
        model_id = "fixture"
        config = {"vocab_size": 17000}

    class Model:
        checkpoint = Checkpoint()
        projection_weight_format = "bfloat16"

        @property
        def output_vocab_size(self):
            return 17000

        def output_rows(self, start, stop):
            return np.zeros((stop - start, 2), dtype=np.uint16)

    class Backend:
        def matmul_bf16_weighted(self, left, right, *, cache_key, cache_model_bytes=None):
            calls.append((right.shape[1], cache_key))
            return np.zeros((left.shape[0], right.shape[1]), dtype=np.float32)

    graph = object.__new__(OLMo3CPUReferenceGraph)
    graph.model = Model()
    graph.backend = Backend()
    logits = graph.logits(np.ones((1, 2), dtype=np.float32))

    assert logits.shape == (17000,)
    assert [width for width, _ in calls] == [8192, 8192, 616]


def test_cpu_default_logits_uses_smaller_vocabulary_tiles():
    seen = []

    class Checkpoint:
        model_id = "fixture"
        config = {"vocab_size": 5000}

    class Model:
        checkpoint = Checkpoint()
        projection_weight_format = "bfloat16"

        @property
        def output_vocab_size(self):
            return 5000

        def output_rows(self, start, stop):
            seen.append((start, stop))
            return np.zeros((stop - start, 2), dtype=np.uint16)

    graph = object.__new__(OLMo3CPUReferenceGraph)
    graph.model = Model()
    graph.backend = None
    logits = graph.logits(np.ones((1, 2), dtype=np.float32))

    assert logits.shape == (5000,)
    assert [stop - start for start, stop in seen] == [2048, 2048, 904]


def test_chunked_sliding_attention_matches_full_sequence_absolute_positions():
    rng = np.random.default_rng(741)
    query = rng.normal(size=(12, 4, 8)).astype(np.float32)
    keys = rng.normal(size=(12, 2, 8)).astype(np.float16)
    values = rng.normal(size=(12, 2, 8)).astype(np.float16)

    full = grouped_causal_attention_sequence(
        query, keys, values, num_query_heads=4, sliding_window=4,
    )
    chunk = grouped_causal_attention_sequence(
        query[5:8], keys, values, num_query_heads=4, sliding_window=4,
        query_start_position=5, key_start_position=0,
    )

    np.testing.assert_allclose(chunk, full[5:8], rtol=1e-6, atol=1e-6)


def test_olmo3_graph_dispatches_resident_norm_silu_and_rope_without_host_conversion():
    from sifo.runtime.device_tensor import DeviceTensor
    from sifo.runtime.olmo3_graph import silu

    class Backend:
        def __init__(self):
            self.device = object()
            self.calls = []

        def rms_norm_device(self, values, weight, eps):
            self.calls.append(("rms_norm", values, weight, eps))
            return values

        def silu_device(self, values):
            self.calls.append(("silu", values))
            return values

        def apply_rope_device(self, query, key, inv_freq, **kwargs):
            self.calls.append(("rope", query, key, inv_freq, kwargs))
            return query, key

    backend = Backend()

    def tensor(shape, label):
        count = int(np.prod(shape))
        return DeviceTensor(
            object(), shape, np.dtype(np.float32), count * 4,
            id(backend.device), label,
        )

    activation = tensor((2, 4), "activation")
    scale = tensor((4,), "scale")
    query = tensor((2, 2, 2), "query")
    key = tensor((2, 1, 2), "key")
    frequencies = tensor((1,), "frequencies")

    assert rms_norm(activation, scale, 1e-6, backend) is activation
    assert silu(activation, backend) is activation
    assert apply_rope(
        query, key, 3, frequencies, backend=backend
    ) == (query, key)
    assert apply_rope_sequence(
        query, key, frequencies, start_position=3, backend=backend
    ) == (query, key)

    assert [call[0] for call in backend.calls] == [
        "rms_norm", "silu", "rope", "rope",
    ]
    assert backend.calls[0][1] is activation
    assert backend.calls[0][2] is scale
    assert backend.calls[2][1] is query
    assert backend.calls[2][2] is key
    assert backend.calls[2][3] is frequencies


def test_olmo3_graph_rejects_mixed_host_and_device_norm_inputs():
    import pytest
    from sifo.runtime.device_tensor import DeviceTensor
    from sifo.runtime.olmo3_graph import OLMo3OperatorError

    device = object()
    activation = DeviceTensor(
        object(), (1, 4), np.dtype(np.float32), 16, id(device), "activation",
    )
    with pytest.raises(OLMo3OperatorError, match="both activation and scale"):
        rms_norm(activation, np.ones(4, dtype=np.float32), 1e-6, object())


def test_olmo3_graph_dispatches_residual_and_gated_elementwise_ops_resident():
    from sifo.runtime.device_tensor import DeviceTensor
    from sifo.runtime.olmo3_graph import _add, _multiply

    class Backend:
        def __init__(self):
            self.device = object()
            self.calls = []

        def add_device(self, left, right):
            self.calls.append(("add", left, right))
            return left

        def multiply_device(self, left, right):
            self.calls.append(("multiply", left, right))
            return right

    backend = Backend()

    def tensor(label):
        return DeviceTensor(
            object(), (2, 4), np.dtype(np.float32), 32,
            id(backend.device), label,
        )

    residual = tensor("residual")
    attention = tensor("attention")
    gate = tensor("gate")
    up = tensor("up")

    assert _add(residual, attention, backend) is residual
    assert _multiply(gate, up, backend) is up
    assert [call[0] for call in backend.calls] == ["add", "multiply"]
    assert backend.calls[0][1:] == (residual, attention)
    assert backend.calls[1][1:] == (gate, up)


def test_olmo3_graph_rejects_mixed_host_and_device_elementwise_inputs():
    import pytest
    from sifo.runtime.device_tensor import DeviceTensor
    from sifo.runtime.olmo3_graph import OLMo3OperatorError, _add, _multiply

    device = object()
    activation = DeviceTensor(
        object(), (1, 4), np.dtype(np.float32), 16, id(device), "activation",
    )
    host = np.ones((1, 4), dtype=np.float32)

    with pytest.raises(OLMo3OperatorError, match="both inputs to be DeviceTensor"):
        _add(activation, host, object())
    with pytest.raises(OLMo3OperatorError, match="both inputs to be DeviceTensor"):
        _multiply(activation, host, object())
