import numpy as np
import pytest

from sifo.runtime.olmo3_native import (
    NativeRuntimeError,
    OLMo3Profile,
    SQLiteTensorStager,
    expected_tensor_names,
)


def profile_config():
    return {
        "model_type": "olmo3",
        "architectures": ["Olmo3ForCausalLM"],
        "num_hidden_layers": 16,
        "hidden_size": 2048,
        "intermediate_size": 8192,
        "num_attention_heads": 16,
        "num_key_value_heads": 16,
        "head_dim": 128,
        "sliding_window": 4096,
        "max_position_embeddings": 65536,
        "rms_norm_eps": 1e-6,
        "qk_norm": True,
        "layer_types": [
            "sliding_attention" if (i + 1) % 4 else "full_attention"
            for i in range(16)
        ],
    }


def test_olmo3_profile_and_official_parameter_names():
    profile = OLMo3Profile.from_config(profile_config())
    names = expected_tensor_names(profile)
    assert profile.layers == 16
    assert profile.layer_types[3] == "full_attention"
    assert "model.layers.0.self_attn.q_norm.weight" in names
    assert "model.layers.15.mlp.down_proj.weight" in names
    assert "model.embed_tokens.weight" in names


def test_profile_rejects_legacy_olmo_and_wrong_attention_schedule():
    legacy = profile_config()
    legacy["model_type"] = "hf_olmo"
    with pytest.raises(NativeRuntimeError):
        OLMo3Profile.from_config(legacy)
    wrong = profile_config()
    wrong["layer_types"][0] = "full_attention"
    with pytest.raises(NativeRuntimeError):
        OLMo3Profile.from_config(wrong)


class FakeCheckpoint:
    def __init__(self):
        self.calls = []

    def tensor_array(self, name, output_dtype):
        self.calls.append(name)
        return np.ones((4,), dtype=output_dtype)


def test_tensor_stager_is_byte_bounded_lru_and_evicts():
    checkpoint = FakeCheckpoint()
    cache = SQLiteTensorStager(checkpoint, max_bytes=16, output_dtype="float32")
    first = cache.get("a")
    cache.get("b")
    assert cache.cached_bytes == 16
    cache.get("a")
    cache.get("c")
    assert cache.cached_bytes == 16
    assert cache.evictions == 3
    assert checkpoint.calls == ["a", "b", "a", "c"]
    assert first.dtype == np.float32


def test_tensor_stager_does_not_cache_oversized_tensor():
    checkpoint = FakeCheckpoint()
    cache = SQLiteTensorStager(checkpoint, max_bytes=8)
    cache.get("large")
    cache.get("large")
    assert cache.cached_bytes == 0
    assert checkpoint.calls == ["large", "large"]
