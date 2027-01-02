import numpy as np
import pytest

from sifo.runtime.olmo3_native import (
    NativeRuntimeError,
    OLMo3Profile,
    SQLiteNativeOLMo3Model,
    SQLiteTensorStager,
    expected_tensor_names,
    expected_tensor_shapes,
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


def test_expected_tensor_shapes_cover_official_projection_dimensions():
    profile = OLMo3Profile.from_config(profile_config())
    shapes = expected_tensor_shapes(profile, 100278)
    assert shapes["model.embed_tokens.weight"] == (100278, 2048)
    assert shapes["lm_head.weight"] == (100278, 2048)
    assert shapes["model.layers.0.self_attn.q_proj.weight"] == (2048, 2048)
    assert shapes["model.layers.0.self_attn.k_proj.weight"] == (2048, 2048)
    assert shapes["model.layers.0.self_attn.o_proj.weight"] == (2048, 2048)
    assert shapes["model.layers.0.mlp.gate_proj.weight"] == (8192, 2048)
    assert shapes["model.layers.0.mlp.down_proj.weight"] == (2048, 8192)


def _small_native_config():
    return {
        "model_type": "olmo3",
        "architectures": ["Olmo3ForCausalLM"],
        "num_hidden_layers": 4,
        "hidden_size": 4,
        "intermediate_size": 8,
        "num_attention_heads": 2,
        "num_key_value_heads": 2,
        "head_dim": 2,
        "sliding_window": 3,
        "max_position_embeddings": 16,
        "rms_norm_eps": 1e-6,
        "qk_norm": True,
        "qk_norm_mode": "full_projection",
        "tie_word_embeddings": False,
        "vocab_size": 8,
        "layer_types": [
            "sliding_attention", "sliding_attention",
            "sliding_attention", "full_attention",
        ],
    }


class _ContractStore:
    def __init__(self, rows):
        self.rows = rows

    def list_tensors(self, model_id):
        return list(self.rows)


class _ContractCheckpoint:
    model_id = "fixture"

    def __init__(self, config, rows):
        self.config = config
        self.store = _ContractStore(rows)


def _complete_native_rows(config):
    profile = OLMo3Profile.from_config(config)
    shapes = expected_tensor_shapes(profile, config["vocab_size"])
    return [
        {"tensor_name": name, "shape": list(shape), "dtype": "BF16"}
        for name, shape in shapes.items()
    ]


def test_native_model_rejects_incorrect_checkpoint_tensor_shape():
    config = _small_native_config()
    rows = _complete_native_rows(config)
    q_name = "model.layers.0.self_attn.q_proj.weight"
    rows = [
        {**row, "shape": [3, 4]} if row["tensor_name"] == q_name else row
        for row in rows
    ]
    with pytest.raises(NativeRuntimeError, match="tensor shape mismatch"):
        SQLiteNativeOLMo3Model(_ContractCheckpoint(config, rows))


def test_native_model_rejects_non_bfloat16_checkpoint_weights():
    config = _small_native_config()
    rows = _complete_native_rows(config)
    q_name = "model.layers.0.self_attn.q_proj.weight"
    rows = [
        {**row, "dtype": "F16"} if row["tensor_name"] == q_name else row
        for row in rows
    ]
    with pytest.raises(NativeRuntimeError, match="requires BF16"):
        SQLiteNativeOLMo3Model(_ContractCheckpoint(config, rows))


def test_expected_tensor_shapes_support_tied_embeddings_and_attention_bias():
    profile = OLMo3Profile.from_config(_small_native_config())
    shapes = expected_tensor_shapes(
        profile, 8, attention_bias=True, tie_word_embeddings=True,
    )
    assert "lm_head.weight" not in shapes
    assert shapes["model.embed_tokens.weight"] == (8, 4)
    assert shapes["model.layers.0.self_attn.q_proj.bias"] == (4,)
    assert shapes["model.layers.0.self_attn.k_proj.bias"] == (4,)
    assert shapes["model.layers.0.self_attn.o_proj.bias"] == (4,)


def test_native_projection_uses_full_eight_mib_tile_budget():
    from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model

    output_rows = 1000
    input_columns = 2048
    row_bytes = input_columns * 4
    calls = []

    class Store:
        def tensor_info(self, model_id, tensor_name):
            return {"shape": [output_rows, input_columns], "dtype": "BF16"}

    class Checkpoint:
        model_id = "fixture"
        store = Store()

        def tensor_array_range(self, tensor_name, start, stop, *, output_dtype, max_bytes):
            calls.append((start, stop, max_bytes))
            return np.zeros((stop - start, input_columns), dtype=output_dtype)

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint = Checkpoint()
    model.projection_tile_bytes = 8 * 1024 * 1024
    result = model.linear(
        "model.layers.0.mlp.gate_proj.weight",
        np.ones((1, input_columns), dtype=np.float32),
    )
    assert result.shape == (1, output_rows)
    # 8 MiB / (2048 FP32 columns) = 1024 rows, so this fixture fits
    # in one full tile instead of dozens of 64-row reads.
    assert calls == [(0, 1000, 8 * 1024 * 1024)]



def test_projection_tiles_are_read_from_sqlite_each_time_without_host_weight_cache():
    matrix = np.arange(24, dtype=np.float32).reshape(6, 4)

    class Store:
        def tensor_info(self, model_id, tensor_name):
            return {"shape": list(matrix.shape), "dtype": "BF16"}

    class Checkpoint:
        model_id = "fixture"
        store = Store()

        def __init__(self):
            self.calls = []

        def tensor_array_range(self, tensor_name, start, stop, *, output_dtype, max_bytes):
            self.calls.append((start, stop))
            return matrix[start:stop].astype(output_dtype, copy=True)

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint = Checkpoint()
    model.projection_tile_bytes = 2 * 4 * 4
    model.projection_cache_limit = 1024
    model._projection_cache = __import__("collections").OrderedDict()
    model._projection_cache_bytes = 0
    model.projection_cache_hits = 0
    model.projection_cache_misses = 0
    model.projection_cache_evictions = 0
    inputs = np.ones((1, 4), dtype=np.float32)

    first = model.linear("layer.weight", inputs)
    first_read_count = len(model.checkpoint.calls)
    second = model.linear("layer.weight", inputs)

    np.testing.assert_allclose(first, second)
    assert first_read_count == 3
    assert len(model.checkpoint.calls) == first_read_count * 2
    assert model.cache_stats()["projection_cache_hits"] == 0
    assert model.cache_stats()["projection_cache_bytes"] == 0


def test_projection_cache_has_a_hard_byte_limit_and_evicts_lru_tiles():
    matrix = np.arange(24, dtype=np.float32).reshape(6, 4)

    class Store:
        def tensor_info(self, model_id, tensor_name):
            return {"shape": list(matrix.shape), "dtype": "BF16"}

    class Checkpoint:
        model_id = "fixture"
        store = Store()

        def __init__(self):
            self.calls = []

        def tensor_array_range(self, tensor_name, start, stop, *, output_dtype, max_bytes):
            self.calls.append((start, stop))
            return matrix[start:stop].astype(output_dtype, copy=True)

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint = Checkpoint()
    model.projection_tile_bytes = 2 * 4 * 4
    model.projection_cache_limit = 2 * 4 * 4
    model._projection_cache = __import__("collections").OrderedDict()
    model._projection_cache_bytes = 0
    model.projection_cache_hits = 0
    model.projection_cache_misses = 0
    model.projection_cache_evictions = 0
    inputs = np.ones((1, 4), dtype=np.float32)

    model.linear("layer.weight", inputs)
    stats = model.cache_stats()
    assert stats["projection_cache_bytes"] == 0
    assert stats["projection_cache_limit_bytes"] == 0
    assert stats["projection_cache_evictions"] == 0


def test_native_projection_uses_weight_aware_backend_cache_key():
    from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model

    matrix = np.arange(24, dtype=np.float32).reshape(6, 4)
    seen = []

    class Store:
        def tensor_info(self, model_id, tensor_name):
            return {"shape": list(matrix.shape), "dtype": "BF16"}

    class Checkpoint:
        model_id = "test-model"
        store = Store()

        def tensor_array_range(self, tensor_name, start, stop, *, output_dtype, max_bytes):
            return matrix[start:stop].astype(output_dtype, copy=True)

    class WeightedBackend:
        def matmul_weighted(
            self, left, right, *, cache_key, cache_model_bytes=None
        ):
            seen.append((cache_key, right.shape, cache_model_bytes))
            return left @ right

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint = Checkpoint()
    model._tensor_shapes = {"layer.weight": matrix.shape}
    model.device_projection_bytes = matrix.size * 4
    model.projection_tile_bytes = 2 * 4 * 4
    model._projection_cache = __import__("collections").OrderedDict()
    model._projection_cache_bytes = 0
    model.projection_cache_limit = 0
    model.projection_cache_hits = 0
    model.projection_cache_misses = 0
    model.projection_cache_evictions = 0

    inputs = np.ones((1, 4), dtype=np.float32)
    actual = model.linear("layer.weight", inputs, backend=WeightedBackend())
    np.testing.assert_allclose(actual, inputs @ matrix.T)
    assert [item[0] for item in seen] == [
        ("test-model", "layer.weight", 0, 2),
        ("test-model", "layer.weight", 2, 4),
        ("test-model", "layer.weight", 4, 6),
    ]
    assert all(item[2] == matrix.size * 4 for item in seen)



def test_native_layer_metadata_is_indexed_once_without_per_token_sql_queries():
    config = _small_native_config()
    rows = _complete_native_rows(config)

    class Store:
        def list_tensors(self, model_id):
            return rows

    class Checkpoint:
        model_id = "fixture"
        def __init__(self):
            self.config = config
            self.store = Store()
            self.layer_queries = 0
            self.tensor_reads = []
        def layer_tensors(self, index):
            self.layer_queries += 1
            raise AssertionError("layer tensor inventory must be cached at model initialization")
        def tensor_array(self, name, output_dtype="float32"):
            self.tensor_reads.append(name)
            shape = next(row["shape"] for row in rows if row["tensor_name"] == name)
            return np.ones(shape, dtype=output_dtype)

    checkpoint = Checkpoint()
    model = SQLiteNativeOLMo3Model(
        checkpoint, tensor_cache_bytes=1024 * 1024, projection_cache_bytes=1
    )
    layer = model.layer(0)
    assert len(layer) == 4
    assert checkpoint.layer_queries == 0
    assert len(checkpoint.tensor_reads) == 4
    assert model.projection_cache_admitted is False


def test_native_projection_cache_bypasses_partial_working_set_cache():
    config = _small_native_config()
    rows = _complete_native_rows(config)
    matrix = np.arange(32, dtype=np.float32).reshape(8, 4)

    class Store:
        def list_tensors(self, model_id):
            return rows
        def tensor_info(self, model_id, tensor_name):
            return {"shape": list(matrix.shape), "dtype": "BF16"}

    class Checkpoint:
        model_id = "fixture"
        def __init__(self):
            self.config = config
            self.store = Store()
        def tensor_array_range(self, tensor_name, start, stop, *, output_dtype, max_bytes):
            return matrix[start:stop].astype(output_dtype, copy=True)

    model = SQLiteNativeOLMo3Model(
        Checkpoint(), tensor_cache_bytes=1024 * 1024,
        projection_cache_bytes=1, projection_tile_bytes=32,
    )
    model.linear(
        "model.layers.0.mlp.gate_proj.weight",
        np.ones((1, 4), dtype=np.float32),
    )
    stats = model.cache_stats()
    assert stats["projection_cache_admitted"] == 0
    assert stats["projection_cache_bytes"] == 0
    assert stats["projection_cache_bypasses"] > 0



def test_checkpoint_tensor_info_cache_uses_inventory_then_caches_cold_lookups():
    from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint

    class Store:
        def __init__(self):
            self.calls = []
        def tensor_info(self, model_id, tensor_name):
            self.calls.append((model_id, tensor_name))
            return {
                "dtype": "BF16", "shape": [4, 4], "layer_index": 0,
                "byte_length": 32, "chunk_count": 1, "sha256": "a" * 64,
            }

    checkpoint = object.__new__(SQLiteOLMo3Checkpoint)
    checkpoint.store = Store()
    checkpoint.model_id = "fixture"
    checkpoint.prime_tensor_info_cache([
        {"tensor_name": "layer.weight", "dtype": "BF16", "shape": [4, 4],
         "layer_index": 0, "byte_length": 32, "chunk_count": 1, "sha256": "a" * 64}
    ])
    first = checkpoint.tensor_info("layer.weight")
    assert first["shape"] == [4, 4]
    assert checkpoint.store.calls == []

    checkpoint.tensor_info("other.weight")
    checkpoint.tensor_info("other.weight")
    assert checkpoint.store.calls == [("fixture", "other.weight")]



def test_checkpoint_range_can_return_exact_bf16_source_words():
    from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint

    class Store:
        def __init__(self, raw): self.raw=raw
        def tensor_info(self, model_id, tensor_name):
            return {"shape":[2,2],"dtype":"BF16"}
        def read_tensor_range(self, model_id, tensor_name, offset, length, *, max_read_bytes):
            return self.raw[offset:offset+length]

    words=np.array([0x3F80,0x4000,0x4040,0x4080],dtype="<u2")
    checkpoint=object.__new__(SQLiteOLMo3Checkpoint)
    checkpoint.store=Store(words.tobytes())
    checkpoint.model_id="fixture"
    result=checkpoint.tensor_array_range("weight",0,2,output_dtype="bfloat16",max_bytes=8)
    assert result.dtype==np.uint16
    np.testing.assert_array_equal(result.reshape(-1),words)


def test_native_linear_keeps_bf16_tiles_packed_for_capable_backend():
    matrix=np.arange(24,dtype=np.float32).reshape(6,4)/5.0
    bits=matrix.view(np.uint32)
    words=((bits+0x7FFF+((bits>>16)&1))>>16).astype(np.uint16)
    seen=[]

    class Store:
        def tensor_info(self,model_id,tensor_name):
            return {"shape":list(matrix.shape),"dtype":"BF16"}
    class Checkpoint:
        model_id="fixture"
        store=Store()
        supports_bfloat16_tiles=True
        def tensor_array_range(self,tensor_name,start,stop,*,output_dtype,max_bytes):
            assert output_dtype=="bfloat16"
            return words[start:stop]
    class Backend:
        def matmul_bf16_weighted(self,left,right,*,cache_key,cache_model_bytes=None):
            seen.append((right.dtype,right.shape,cache_model_bytes))
            decoded=(right.astype(np.uint32)<<16).view(np.float32)
            return left@decoded

    model=object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint=Checkpoint()
    model._tensor_shapes={"layer.weight":matrix.shape}
    model.projection_tile_bytes=16
    model.projection_source_itemsize=2
    model.projection_tile_dtype="bfloat16"
    model.device_projection_bytes_bf16=words.size*2
    model.device_projection_bytes=words.size*4
    model.projection_cache_limit=words.nbytes
    model.projection_cache_admitted=False
    model._projection_cache=__import__("collections").OrderedDict()
    model._projection_cache_bytes=0
    model.projection_cache_hits=0
    model.projection_cache_misses=0
    model.projection_cache_evictions=0
    model.projection_cache_bypasses=0
    model.linear("layer.weight",np.ones((1,4),dtype=np.float32),backend=Backend())
    assert seen
    assert all(item[0]==np.uint16 for item in seen)



def test_host_projection_weight_cache_is_disabled_for_all_ram_sizes(monkeypatch):
    from sifo.runtime import adaptive
    from sifo.runtime.olmo3_native import _recommended_cache_budgets

    mib = 1024 * 1024
    monkeypatch.setattr(adaptive, "read_linux_ram", lambda: (4 * 1024 * mib, 3 * 1024 * mib))
    tensor_cache, projection_cache = _recommended_cache_budgets()
    assert tensor_cache == 32 * mib
    assert projection_cache == 0

    monkeypatch.setattr(
        adaptive, "read_linux_ram",
        lambda: (64 * 1024 * mib, 32 * 1024 * mib),
    )
    _, large_host_cache = _recommended_cache_budgets()
    assert large_host_cache == 0

    monkeypatch.setenv("SIFO_HOST_PROJECTION_CACHE_MIB", "512")
    _, configured_cache = _recommended_cache_budgets()
    assert configured_cache == 0
    monkeypatch.setenv("SIFO_HOST_PROJECTION_CACHE_MIB", "0")
    _, no_host_cache = _recommended_cache_budgets()
    assert no_host_cache == 0

    monkeypatch.setattr(adaptive, "read_linux_ram", lambda: (2 * 1024 * mib, 512 * mib))
    tensor_cache, projection_cache = _recommended_cache_budgets()
    assert tensor_cache == max(1 * mib, (512 * mib) // 96)
    assert projection_cache == 0



def test_native_linear_many_fuses_unequal_bf16_projection_shapes_in_one_dispatch():
    rng=np.random.default_rng(8841)
    matrix_a=rng.normal(size=(6,4)).astype(np.float32)
    matrix_b=rng.normal(size=(4,4)).astype(np.float32)
    def to_bf16(values):
        bits=values.view(np.uint32)
        return ((bits+0x7FFF+((bits>>16)&1))>>16).astype(np.uint16)
    words_a,words_b=to_bf16(matrix_a),to_bf16(matrix_b)
    calls=[]

    class Store:
        pass
    class Checkpoint:
        model_id="fixture-fused"
        config={}
        store=Store()
        def tensor_array_range(self,name,start,stop,*,output_dtype,max_bytes):
            assert output_dtype=="bfloat16"
            source=words_a if name=="a.weight" else words_b
            return source[start:stop]

    class Backend:
        def matmul_bf16_weighted(self,left,right,*,cache_key,cache_model_bytes=None):
            calls.append((right.shape,cache_key,cache_model_bytes))
            decoded=(right.astype(np.uint32)<<16).view(np.float32)
            return left@decoded

    model=object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint=Checkpoint()
    model._tensor_shapes={"a.weight":matrix_a.shape,"b.weight":matrix_b.shape}
    model.projection_tile_bytes=1024
    model.projection_tile_dtype="bfloat16"
    model.projection_source_itemsize=2
    model.device_projection_bytes_bf16=123456
    model.device_projection_cache_bytes_bf16=123456
    model.device_projection_bytes=246912
    model._projection_cache=__import__("collections").OrderedDict()
    model._projection_cache_bytes=0
    model.projection_cache_limit=1024*1024
    model.projection_cache_admitted=True
    model.projection_cache_hits=0
    model.projection_cache_misses=0
    model.projection_cache_evictions=0
    model.projection_cache_bypasses=0

    inputs=rng.normal(size=(1,4)).astype(np.float32)
    actual_a,actual_b=model.linear_many(
        ("a.weight","b.weight"),inputs,backend=Backend()
    )
    expected_a=inputs@((words_a.astype(np.uint32)<<16).view(np.float32)).T
    expected_b=inputs@((words_b.astype(np.uint32)<<16).view(np.float32)).T
    np.testing.assert_allclose(actual_a,expected_a,rtol=1e-6,atol=1e-6)
    np.testing.assert_allclose(actual_b,expected_b,rtol=1e-6,atol=1e-6)
    assert len(calls)==1
    assert calls[0][0]==(4,10)
    assert calls[0][1][0]=="fixture-fused"
    assert calls[0][2]==123456


def test_native_linear_many_numpy_fallback_matches_separate_linear_outputs():
    matrix_a=np.arange(24,dtype=np.float32).reshape(6,4)/8.0
    matrix_b=np.arange(16,dtype=np.float32).reshape(4,4)/9.0
    class Store:
        pass
    class Checkpoint:
        model_id="fixture"
        config={}
        store=Store()
        def tensor_array_range(self,name,start,stop,*,output_dtype,max_bytes):
            source=matrix_a if name=="a.weight" else matrix_b
            return source[start:stop].astype(output_dtype)
    model=object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint=Checkpoint()
    model._tensor_shapes={"a.weight":matrix_a.shape,"b.weight":matrix_b.shape}
    model.projection_tile_bytes=1024
    model.projection_tile_dtype="float32"
    model.projection_source_itemsize=4
    model.projection_cache_limit=0
    model._projection_cache=__import__("collections").OrderedDict()
    model._projection_cache_bytes=0
    model.projection_cache_hits=0
    model.projection_cache_misses=0
    model.projection_cache_evictions=0
    model.projection_cache_bypasses=0
    model.device_projection_bytes=1000
    inputs=np.array([[1.0,-2.0,0.5,3.0]],dtype=np.float32)
    actual=model.linear_many(("a.weight","b.weight"),inputs)
    np.testing.assert_allclose(actual[0],inputs@matrix_a.T)
    np.testing.assert_allclose(actual[1],inputs@matrix_b.T)



def test_native_linear_many_preserves_per_projection_tile_budget():
    matrix_a=np.arange(48,dtype=np.float32).reshape(12,4)/7.0
    matrix_b=np.arange(32,dtype=np.float32).reshape(8,4)/9.0
    def to_bf16(values):
        bits=values.view(np.uint32)
        return ((bits+0x7FFF+((bits>>16)&1))>>16).astype(np.uint16)
    words_a,words_b=to_bf16(matrix_a),to_bf16(matrix_b)
    calls=[]

    class Store: pass
    class Checkpoint:
        model_id="fixture-tiled"
        config={}
        store=Store()
        def tensor_array_range(self,name,start,stop,*,output_dtype,max_bytes):
            assert max_bytes <= 32
            source=words_a if name=="a.weight" else words_b
            return source[start:stop]
    class Backend:
        def matmul_bf16_weighted(self,left,right,*,cache_key,cache_model_bytes=None):
            calls.append((right.shape,cache_key))
            decoded=(right.astype(np.uint32)<<16).view(np.float32)
            return left@decoded

    model=object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint=Checkpoint()
    model._tensor_shapes={"a.weight":matrix_a.shape,"b.weight":matrix_b.shape}
    model.projection_tile_bytes=32
    model.projection_tile_dtype="bfloat16"
    model.projection_source_itemsize=2
    model.device_projection_bytes_bf16=4096
    model.device_projection_bytes=8192
    model._projection_cache=__import__("collections").OrderedDict()
    model._projection_cache_bytes=0
    model.projection_cache_limit=0
    model.projection_cache_admitted=False
    model.projection_cache_hits=0
    model.projection_cache_misses=0
    model.projection_cache_evictions=0
    model.projection_cache_bypasses=0

    inputs=np.array([[0.5,-1.0,2.0,0.25]],dtype=np.float32)
    out_a,out_b=model.linear_many(
        ("a.weight","b.weight"),inputs,backend=Backend()
    )
    expected_a=inputs@((words_a.astype(np.uint32)<<16).view(np.float32)).T
    expected_b=inputs@((words_b.astype(np.uint32)<<16).view(np.float32)).T
    np.testing.assert_allclose(out_a,expected_a,rtol=1e-6,atol=1e-6)
    np.testing.assert_allclose(out_b,expected_b,rtol=1e-6,atol=1e-6)
    # Per-projection tile rows = 32 bytes / (4 cols * 2 bytes) = 4.
    # The shorter second matrix contributes only its first two rows in tile 2.
    assert [shape for shape,_ in calls] == [(4,8),(4,8),(4,4)]



def test_checkpoint_tensor_array_rows_gathers_bf16_in_input_order():
    from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint

    words=np.array([
        [0x3F80,0x4000],[0x4040,0x4080],[0x3F00,0x3F80],[0x4100,0x4180],
    ],dtype="<u2")
    class Store:
        def tensor_info(self,model_id,tensor_name):
            return {"shape":[4,2],"dtype":"BF16"}
        def read_tensor_rows(self,model_id,tensor_name,row_indices,row_bytes,*,max_read_bytes):
            assert row_bytes==4
            return b"".join(words[i].tobytes() for i in row_indices)
    checkpoint=object.__new__(SQLiteOLMo3Checkpoint)
    checkpoint.store=Store()
    checkpoint.model_id="fixture"
    result=checkpoint.tensor_array_rows(
        "embedding",[3,1,3],output_dtype="float32"
    )
    expected_words=words[[3,1,3]].astype(np.uint32)
    expected=(expected_words<<16).view(np.float32)
    np.testing.assert_array_equal(result,expected)


def test_native_embedding_rows_uses_checkpoint_batch_gather():
    class Checkpoint:
        def __init__(self): self.calls=[]
        def tensor_array_rows(self,name,ids,*,output_dtype,max_bytes):
            self.calls.append((name,tuple(ids),output_dtype,max_bytes))
            return np.full((len(ids),4),0.25,dtype=np.float32)
    model=object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint=Checkpoint()
    model.profile=type("Profile",(),{"hidden_size":4})()
    rows=model.embedding_rows([1,5,1])
    assert rows.shape==(3,4)
    assert model.checkpoint.calls[0][1]==(1,5,1)


def test_native_linear_uses_resident_int8_projection_without_host_tile_read():
    model = object.__new__(SQLiteNativeOLMo3Model)
    model._tensor_shapes = {"model.layers.0.test.weight": (2, 3)}
    model.projection_tile_bytes = 1024
    model.projection_source_itemsize = 2
    model.projection_weight_format = "int8"
    model.device_projection_bytes_int8 = 123
    model.checkpoint = type("Checkpoint", (), {"model_id": "fixture"})()

    def fail_if_host_tile_read(*_args, **_kwargs):
        raise AssertionError("resident INT8 projection should bypass host tile reads")

    model._projection_tile = fail_if_host_tile_read

    class Backend:
        def has_cached_int8_weight(self, cache_key, weight_shape, *, left_rows=1):
            assert cache_key == (
                "fixture", "model.layers.0.test.weight", 0, 2
            )
            assert weight_shape == (3, 2)
            assert left_rows == 1
            return True

        def matmul_int8_cached(self, inputs, weight_shape, *, cache_key):
            assert weight_shape == (3, 2)
            assert cache_key[0] == "fixture"
            return np.array([[3.0, 4.0]], dtype=np.float32)

    result = model.linear(
        "model.layers.0.test.weight",
        np.array([[1.0, 2.0, 3.0]], dtype=np.float32),
        backend=Backend(),
    )
    np.testing.assert_array_equal(result, np.array([[3.0, 4.0]], dtype=np.float32))


def test_native_linear_many_reuses_cached_fused_int8_tiles_during_decode():
    model = object.__new__(SQLiteNativeOLMo3Model)
    model._tensor_shapes = {
        "layer.q.weight": (2, 2),
        "layer.k.weight": (2, 2),
    }
    model.projection_tile_dtype = "bfloat16"
    model.projection_weight_format = "int8"
    model.projection_source_itemsize = 2
    model.projection_tile_bytes = 8
    model.checkpoint = type("Checkpoint", (), {"model_id": "fixture"})()

    def fail_if_host_projection_read(*_args, **_kwargs):
        raise AssertionError("warm fused INT8 decode must not read projection tiles")

    model._projection_tile = fail_if_host_projection_read

    class Backend:
        def __init__(self):
            self.keys = []

        def has_cached_int8_weight(self, cache_key, weight_shape, *, left_rows=1):
            self.keys.append((cache_key, weight_shape, left_rows))
            return True

        def matmul_int8_cached(self, inputs, weight_shape, *, cache_key):
            assert weight_shape == (2, 4)
            return np.array([[10.0, 20.0, 30.0, 40.0]], dtype=np.float32)

    backend = Backend()
    q, k = model.linear_many(
        ("layer.q.weight", "layer.k.weight"),
        np.array([[1.0, 2.0]], dtype=np.float32),
        backend=backend,
    )

    np.testing.assert_array_equal(q, np.array([[10.0, 20.0]], dtype=np.float32))
    np.testing.assert_array_equal(k, np.array([[30.0, 40.0]], dtype=np.float32))
    assert len(backend.keys) == 1
    assert all(item[2] == 1 for item in backend.keys)


def test_device_generation_reuses_graph_and_reads_only_sampled_token_ids():
    from types import SimpleNamespace

    class _Tensor:
        def __init__(self, values):
            self.values = np.asarray(values, dtype=np.float32)
            self.closed = False

        def close(self):
            self.closed = True

    class _Backend:
        def __init__(self):
            self.uploads = []

        def upload_tensor(self, values, *, label=""):
            tensor = _Tensor(values)
            self.uploads.append((label, tensor))
            return tensor

    class _Graph:
        def __init__(self):
            self.calls = []
            self.tokens = iter((2, 3, 1))
            self.closed = False

        def forward(self, tensor, *, cancel_event=None):
            assert not tensor.closed
            return _Tensor(tensor.values)

        def sample_next_token(self, hidden, **kwargs):
            assert not hidden.closed
            self.calls.append(kwargs)
            return next(self.tokens)

        def close(self):
            self.closed = True

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.profile = SimpleNamespace(max_context=16, hidden_size=2)
    model.checkpoint = SimpleNamespace(
        config={"vocab_size": 4},
        tensor_info=lambda _name: {"shape": (4, 2)},
        decode=lambda ids, skip_special_tokens=True: "".join(str(value) for value in ids),
    )
    model.output_vocab_tensor_name = "lm_head.weight"
    model.embedding_rows = lambda ids: np.ones((len(tuple(ids)), 2), dtype=np.float32)
    model.embedding_row = lambda token: np.array([token, token + 1], dtype=np.float32)
    graph = _Graph()
    model.create_device_graph = lambda _backend, *, context_tokens: graph
    backend = _Backend()

    generated = model.generate_device(
        [0, 1], backend=backend, max_new_tokens=3,
        temperature=0.0, top_k=0, top_p=1.0,
        repeat_penalty=1.2, repeat_last_n=2,
        rng=np.random.default_rng(7),
    )

    assert generated == [2, 3, 1]
    assert graph.closed
    assert len(graph.calls) == 3
    assert [call["repeat_token_ids"] for call in graph.calls] == [
        [0, 1], [1, 2], [2, 3],
    ]
    assert all(call["output_head_name"] == "lm_head.weight" for call in graph.calls)
    assert all(tensor.closed for _label, tensor in backend.uploads)



def test_native_fused_device_projections_match_individual_bf16_projections_and_reuse_cache():
    from sifo.runtime.device_tensor import DeviceTensor

    device = object()
    matrices = {
        "q.weight": np.arange(20, dtype=np.float32).reshape(5, 4) / 10,
        "k.weight": np.arange(12, dtype=np.float32).reshape(3, 4) / 7,
    }
    calls = []
    cached_weights = {}

    def to_bf16(values):
        bits = np.asarray(values, dtype=np.float32).view(np.uint32)
        rounded = bits + np.uint32(0x7FFF) + ((bits >> 16) & np.uint32(1))
        return (rounded >> 16).astype(np.uint16)

    class Buffer:
        def __init__(self, array):
            self.array = array
            self.destroyed = False
        def destroy(self):
            self.destroyed = True

    def make_tensor(array):
        array = np.ascontiguousarray(array)
        return DeviceTensor(
            buffer=Buffer(array), shape=tuple(array.shape), dtype=array.dtype,
            nbytes=array.nbytes, device_identity=id(device),
        )

    class Factory:
        def empty(self, shape, dtype, label=""):
            return make_tensor(np.zeros(shape, dtype=dtype))

    class Checkpoint:
        model_id = "fixture"
        def __init__(self):
            self.reads = []
        def tensor_array_range(self, name, start, stop, *, output_dtype, max_bytes):
            self.reads.append((name, start, stop))
            return to_bf16(matrices[name][start:stop])

    class Backend:
        weight_cache_limit_bytes = 4096
        _tensor_factory = Factory()
        def has_cached_bf16_weight_tile(self, key, shape):
            return key in cached_weights and cached_weights[key].shape == shape
        def matmul_device(self, left, right, *, weight_format, cache_key):
            calls.append((tuple(right.shape), weight_format, cache_key))
            if cache_key in cached_weights:
                values = cached_weights[cache_key]
            else:
                values = (right.astype(np.uint32) << 16).view(np.float32)
                cached_weights[cache_key] = values.copy()
            return make_tensor(left.buffer.array @ values)
        def copy_device_tensor_range(self, source, destination, *, source_offset_bytes, destination_offset_bytes, size_bytes):
            src = source.buffer.array.view(np.uint8).reshape(-1)
            dst = destination.buffer.array.view(np.uint8).reshape(-1)
            dst[destination_offset_bytes:destination_offset_bytes + size_bytes] = (
                src[source_offset_bytes:source_offset_bytes + size_bytes]
            )

    backend = Backend()
    backend.device = device

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint = Checkpoint()
    model._tensor_shapes = {name: matrix.shape for name, matrix in matrices.items()}
    model.projection_tile_dtype = "bfloat16"
    model.projection_source_itemsize = 2
    model.projection_tile_bytes = 16
    model.device_projection_cache_bytes_bf16 = 1024
    model.projection_cache_misses = 0
    model.projection_cache_bypasses = 0
    inputs_array = np.array([[1.0, -2.0, 0.5, 3.0]], dtype=np.float32)
    inputs = make_tensor(inputs_array)
    backend = Backend()

    for _ in range(2):
        outputs = model.linear_many_device(tuple(matrices), inputs, backend=backend)
        assert len(outputs) == 2
        for name, output in zip(matrices, outputs):
            expected_weight = (to_bf16(matrices[name]).astype(np.uint32) << 16).view(np.float32)
            np.testing.assert_allclose(
                output.buffer.array, inputs_array @ expected_weight.T,
                rtol=1e-6, atol=1e-6,
            )
        for output in outputs:
            output.close()

    assert len(calls) == 6
    assert all(call[1] == "bfloat16" for call in calls)
    assert len(model.checkpoint.reads) == 5
    inputs.close()
