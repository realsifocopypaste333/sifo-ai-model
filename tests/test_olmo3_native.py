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
    cache = SQLiteTensorStager(checkpoint, max_bytes=4)
    cache.get("large")
    cache.get("large")
    assert cache.cached_bytes == 0
    assert checkpoint.calls == ["large", "large"]



def test_native_projection_streams_bounded_sqlite_row_tiles_and_matches_numpy():
    from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model

    matrix = np.arange(36, dtype=np.float32).reshape(9, 4) / 10.0
    calls = []

    class Store:
        def tensor_info(self, model_id, tensor_name):
            return {"shape": list(matrix.shape), "dtype": "F32"}

    class Checkpoint:
        model_id = "fixture"
        store = Store()

        def tensor_array_range(self, tensor_name, start, stop, *, output_dtype, max_bytes):
            calls.append((start, stop, max_bytes))
            return matrix[start:stop].astype(output_dtype, copy=False)

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint = Checkpoint()
    model.projection_tile_bytes = 32
    inputs = np.array([[1.0, -2.0, 0.5, 3.0]], dtype=np.float32)

    actual = model.linear("model.layers.0.mlp.gate_proj.weight", inputs)
    np.testing.assert_allclose(actual, inputs @ matrix.T, rtol=1e-6, atol=1e-6)
    assert calls == [(0, 2, 32), (2, 4, 32), (4, 6, 32), (6, 8, 32), (8, 9, 32)]
    assert all((stop - start) * matrix.shape[1] * 4 <= max_bytes
               for start, stop, max_bytes in calls)


def test_native_projection_dispatches_each_bounded_tile_to_backend():
    from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model

    matrix = np.arange(20, dtype=np.float32).reshape(5, 4)
    calls = []

    class Store:
        def tensor_info(self, model_id, tensor_name):
            return {"shape": list(matrix.shape), "dtype": "F32"}

    class Checkpoint:
        model_id = "fixture"
        store = Store()

        def tensor_array_range(self, tensor_name, start, stop, *, output_dtype, max_bytes):
            return matrix[start:stop].astype(output_dtype, copy=False)

    class Backend:
        def matmul(self, left, right):
            calls.append((left.shape, right.shape))
            return left @ right

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint = Checkpoint()
    model.projection_tile_bytes = 32
    inputs = np.ones((1, 4), dtype=np.float32)
    actual = model.linear("model.layers.0.self_attn.q_proj.weight", inputs, backend=Backend())
    np.testing.assert_allclose(actual, inputs @ matrix.T)
    assert len(calls) == 3
    assert all(right_shape[1] <= 2 for _, right_shape in calls)
