from __future__ import annotations

import hashlib

import numpy as np

from sifo.runtime.projection_file_cache import SQLiteProjectionFileCache


def _inventory(matrix: np.ndarray) -> dict[str, dict[str, object]]:
    return {
        "model.layers.0.test.weight": {
            "shape": list(matrix.shape),
            "dtype": "BF16",
            "byte_length": matrix.nbytes,
            "sha256": "a" * 64,
        }
    }


def test_projection_file_cache_round_trips_bf16_tile_across_instances(tmp_path):
    matrix = np.arange(32, dtype=np.uint16).reshape(8, 4)
    inventory = _inventory(matrix)
    root = tmp_path / "projection-cache"

    cache = SQLiteProjectionFileCache(
        root, model_id="fixture", tensors=inventory, reserve_bytes=0,
    )
    expected = matrix[2:5].copy()
    assert cache.write("model.layers.0.test.weight", 2, 5, expected)
    stats = cache.cache_stats()
    assert stats["enabled"] is True
    assert stats["writes"] == 1
    assert stats["bytes_written"] == expected.nbytes
    cache.close()

    reopened = SQLiteProjectionFileCache(
        root, model_id="fixture", tensors=inventory, reserve_bytes=0,
    )
    actual = reopened.read("model.layers.0.test.weight", 2, 5)
    assert actual is not None
    np.testing.assert_array_equal(actual, expected)
    assert reopened.cache_stats()["hits"] == 1
    reopened.close()


def test_projection_file_cache_invalidates_corrupt_tile_and_rebuilds(tmp_path):
    matrix = np.arange(32, dtype=np.uint16).reshape(8, 4)
    inventory = _inventory(matrix)
    root = tmp_path / "projection-cache"
    name = "model.layers.0.test.weight"

    cache = SQLiteProjectionFileCache(
        root, model_id="fixture", tensors=inventory, reserve_bytes=0,
    )
    expected = matrix[1:3].copy()
    assert cache.write(name, 1, 3, expected)
    cache.close()

    data_path = root / (hashlib.sha256(name.encode("utf-8")).hexdigest() + ".bf16")
    with data_path.open("r+b") as stream:
        stream.seek(2 * 4 * 2)
        stream.write(b"\x00\x00")

    reopened = SQLiteProjectionFileCache(
        root, model_id="fixture", tensors=inventory, reserve_bytes=0,
    )
    assert reopened.read(name, 1, 3) is None
    assert reopened.cache_stats()["corruptions"] == 1
    assert reopened.write(name, 1, 3, expected)
    rebuilt = reopened.read(name, 1, 3)
    assert rebuilt is not None
    np.testing.assert_array_equal(rebuilt, expected)
    reopened.close()


def test_projection_file_cache_rejects_insufficient_disk_reserve(tmp_path):
    matrix = np.arange(16, dtype=np.uint16).reshape(4, 4)
    cache = SQLiteProjectionFileCache(
        tmp_path / "projection-cache",
        model_id="fixture",
        tensors=_inventory(matrix),
        reserve_bytes=10**18,
    )
    assert cache.cache_stats()["enabled"] is False
    assert "insufficient free disk space" in cache.cache_stats()["reason"]
    assert cache.write("model.layers.0.test.weight", 0, 2, matrix[:2]) is False
    assert cache.read("model.layers.0.test.weight", 0, 2) is None
    cache.close()


def test_native_projection_uses_file_cache_after_sqlite_tile_is_warmed(tmp_path):
    from collections import OrderedDict
    from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model

    matrix = np.arange(32, dtype=np.uint16).reshape(8, 4)
    name = "model.layers.0.test.weight"

    class Checkpoint:
        model_id = "fixture"

        def __init__(self):
            self.calls = 0

        def tensor_array_range(self, tensor_name, start, stop, *, output_dtype, max_bytes):
            assert tensor_name == name
            assert output_dtype == "bfloat16"
            self.calls += 1
            return matrix[start:stop].copy()

    model = object.__new__(SQLiteNativeOLMo3Model)
    model.checkpoint = Checkpoint()
    model.projection_tile_dtype = "bfloat16"
    model.projection_cache_admitted = False
    model.projection_cache_limit = 0
    model.projection_cache_bypasses = 0
    model.projection_cache_misses = 0
    model.projection_cache_hits = 0
    model.projection_cache_evictions = 0
    model._projection_cache = OrderedDict()
    model._projection_cache_bytes = 0
    model._projection_file_cache = SQLiteProjectionFileCache(
        tmp_path / "projection-cache",
        model_id="fixture",
        tensors=_inventory(matrix),
        reserve_bytes=0,
    )
    class Stager:
        def clear(self):
            return None
    model.stager = Stager()

    first = model._projection_tile(name, 2, 5, max_read_bytes=1024)
    second = model._projection_tile(name, 2, 5, max_read_bytes=1024)
    np.testing.assert_array_equal(first, matrix[2:5])
    np.testing.assert_array_equal(second, matrix[2:5])
    assert model.checkpoint.calls == 1
    assert model.projection_cache_hits == 1
    assert model._projection_file_cache.cache_stats()["writes"] == 1
    assert model._projection_file_cache.cache_stats()["hits"] == 1
    model.close()
