from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("transformers")

from transformers.models.olmo3.configuration_olmo3 import Olmo3Config
from transformers.models.olmo3.modeling_olmo3 import Olmo3ForCausalLM

from sifo.runtime.olmo3_graph import OLMo3CPUReferenceGraph
from sifo.runtime.olmo3_native import OLMo3Profile


class _ReferenceCheckpoint:
    def __init__(self, config):
        self.config = config


class _NumpyViewOfTransformersWeights:
    """Expose deterministic Transformers weights through the SIFO graph interface."""

    def __init__(self, reference):
        self.reference = reference
        self.state = reference.state_dict()
        config = reference.config.to_dict()
        config["architectures"] = ["Olmo3ForCausalLM"]
        config["qk_norm"] = True
        config["qk_norm_mode"] = "full_projection"
        self.checkpoint = _ReferenceCheckpoint(config)
        self.profile = OLMo3Profile.from_config(config)

    def _array(self, name):
        return self.state[name].detach().cpu().numpy().astype(np.float32, copy=False)

    def embedding_row(self, token_id):
        return self._array("model.embed_tokens.weight")[token_id]

    def layer(self, index):
        prefix = f"model.layers.{index}."
        names = (
            "self_attn.q_norm.weight",
            "self_attn.k_norm.weight",
            "post_attention_layernorm.weight",
            "post_feedforward_layernorm.weight",
        )
        return {prefix + suffix: self._array(prefix + suffix) for suffix in names}

    def linear(self, name, inputs, *, backend=None):
        values = np.asarray(inputs, dtype=np.float32)
        weight = self._array(name)
        if backend is not None:
            return backend.matmul(values.reshape(-1, values.shape[-1]), weight.T).reshape(
                *values.shape[:-1], weight.shape[0]
            )
        return np.matmul(values, weight.T)

    def final_norm(self):
        return self._array("model.norm.weight")

    @property
    def output_vocab_size(self):
        return int(self.state["lm_head.weight"].shape[0])

    def output_rows(self, start, stop):
        return self._array("lm_head.weight")[start:stop]


def test_cpu_graph_matches_transformers_olmo3_hidden_states_and_logits():
    torch.manual_seed(20261212)
    torch.set_num_threads(1)
    layer_types = [
        "sliding_attention", "sliding_attention",
        "sliding_attention", "full_attention",
    ]
    config = Olmo3Config(
        vocab_size=32,
        hidden_size=16,
        intermediate_size=32,
        num_hidden_layers=4,
        num_attention_heads=2,
        num_key_value_heads=2,
        max_position_embeddings=128,
        sliding_window=3,
        layer_types=layer_types,
        rope_theta=500000.0,
        rope_scaling={
            "rope_type": "yarn",
            "factor": 8.0,
            "original_max_position_embeddings": 16,
        },
        rms_norm_eps=1e-6,
        tie_word_embeddings=False,
        eos_token_id=31,
        pad_token_id=0,
        qk_norm=True,
        qk_norm_mode="full_projection",
    )
    config._attn_implementation = "eager"
    reference = Olmo3ForCausalLM(config).eval()
    adapter = _NumpyViewOfTransformersWeights(reference)
    graph = OLMo3CPUReferenceGraph(
        adapter,
        context_tokens=16,
        kv_dtype=np.float32,
    )

    input_ids = [1, 5, 8, 3, 11, 7, 4]
    stage_positions = [[] for _ in range(graph.profile.layers + 2)]
    for position, token_id in enumerate(input_ids):
        _, stages = graph.forward_token_with_intermediates(token_id, position)
        assert len(stages) == graph.profile.layers + 2
        for stage_index, activation in enumerate(stages):
            stage_positions[stage_index].append(activation[0].copy())
    sifo_stages = [np.stack(values, axis=0) for values in stage_positions]
    sifo_hidden = sifo_stages[-1]
    sifo_logits = np.stack([
        graph.logits(sifo_hidden[index:index + 1])
        for index in range(len(input_ids))
    ], axis=0)

    reference_stages = {}
    handles = []

    def capture(name):
        def hook(_module, _inputs, output):
            tensor = output[0] if isinstance(output, tuple) else output
            reference_stages[name] = tensor.detach().cpu().numpy()[0].copy()
        return hook

    handles.append(reference.model.embed_tokens.register_forward_hook(capture("embedding")))
    for index, layer in enumerate(reference.model.layers):
        handles.append(layer.register_forward_hook(capture(f"layer_{index}")))
    handles.append(reference.model.norm.register_forward_hook(capture("final_norm")))

    ids = torch.tensor([input_ids], dtype=torch.long)
    try:
        with torch.no_grad():
            output = reference.model(
                input_ids=ids,
                use_cache=False,
                return_dict=True,
            )
            transformers_logits = reference.lm_head(output.last_hidden_state)[0].cpu().numpy()
    finally:
        for handle in handles:
            handle.remove()

    stage_names = ["embedding"] + [
        f"layer_{index}" for index in range(graph.profile.layers)
    ] + ["final_norm"]
    assert len(stage_names) == len(sifo_stages)
    for index, name in enumerate(stage_names):
        assert name in reference_stages
        np.testing.assert_allclose(
            sifo_stages[index], reference_stages[name], rtol=5e-4, atol=5e-5,
            err_msg=f"SIFO CPU activation differs at {name}",
        )
    np.testing.assert_allclose(
        sifo_hidden, output.last_hidden_state[0].cpu().numpy(),
        rtol=5e-4, atol=5e-5,
        err_msg="SIFO CPU final hidden states differ from Transformers Olmo3Model",
    )
    np.testing.assert_allclose(
        sifo_logits, transformers_logits, rtol=5e-4, atol=5e-5,
        err_msg="SIFO CPU logits differ from Transformers Olmo3ForCausalLM",
    )
