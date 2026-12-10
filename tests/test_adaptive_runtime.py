import pytest

from sifo.runtime.adaptive import (
    AdaptiveRuntimeController, ExecutionMode, HardwareSnapshot,
    MemoryAdmissionError, ModelMemoryConfig,
)
from sifo.runtime.tiling import TilingError, choose_matmul_tile, estimate_matmul_tile_bytes

MiB = 1024 * 1024


def model_config(**overrides):
    values = dict(num_layers=16, num_kv_heads=16, head_dim=64,
                  bytes_per_kv_element=2, bytes_per_weight_layer=300 * MiB,
                  bytes_per_cpu_layer=300 * MiB, max_context=2048)
    values.update(overrides)
    return ModelMemoryConfig(**values)


def test_kv_cache_estimate_includes_key_value_all_layers():
    assert AdaptiveRuntimeController.estimate_kv_cache(model_config(), 1024) == 256 * MiB


def test_selects_vulkan_when_device_budget_fits():
    hw = HardwareSnapshot(4 * 1024**3, 3 * 1024**3,
                          device_local_budget_bytes=2 * 1024**3)
    planner = AdaptiveRuntimeController(hw, runtime_device_bytes=64 * MiB)
    plan = planner.plan_execution(model_config(), prompt_tokens=128, max_new_tokens=128,
                                  activation_bytes=64 * MiB)
    assert plan.mode is ExecutionMode.VULKAN
    assert plan.context_tokens == 256


def test_cpu_fallback_when_vulkan_budget_does_not_fit():
    hw = HardwareSnapshot(4 * 1024**3, 3 * 1024**3,
                          device_local_budget_bytes=256 * MiB)
    planner = AdaptiveRuntimeController(hw, runtime_host_bytes=64 * MiB)
    plan = planner.plan_execution(model_config(), prompt_tokens=128, max_new_tokens=128,
                                  activation_bytes=64 * MiB)
    assert plan.mode is ExecutionMode.CPU


def test_rejects_when_neither_host_nor_device_fits():
    hw = HardwareSnapshot(2 * 1024**3, 256 * MiB,
                          device_local_budget_bytes=256 * MiB)
    planner = AdaptiveRuntimeController(hw, runtime_host_bytes=128 * MiB,
                                        runtime_device_bytes=128 * MiB)
    with pytest.raises(MemoryAdmissionError):
        planner.plan_execution(model_config(), prompt_tokens=512, max_new_tokens=512,
                               activation_bytes=128 * MiB)


def test_uma_uses_shared_pool_not_ram_plus_vram():
    hw = HardwareSnapshot(4 * 1024**3, 2 * 1024**3,
                          device_local_budget_bytes=2 * 1024**3, is_uma=True)
    planner = AdaptiveRuntimeController(hw, runtime_host_bytes=128 * MiB,
                                        runtime_device_bytes=128 * MiB)
    plan = planner.plan_execution(model_config(bytes_per_weight_layer=256 * MiB),
        prompt_tokens=128, max_new_tokens=128, activation_bytes=64 * MiB)
    assert plan.mode in (ExecutionMode.CPU, ExecutionMode.VULKAN)
    assert plan.host_budget_bytes <= 2 * 1024**3


def test_context_limit_is_checked_before_admission():
    planner = AdaptiveRuntimeController(HardwareSnapshot(4 * 1024**3, 3 * 1024**3))
    with pytest.raises(MemoryAdmissionError, match="exceeds model limit"):
        planner.plan_execution(model_config(), prompt_tokens=2048, max_new_tokens=1,
                               activation_bytes=0)


def test_tile_estimator_accounts_for_dtype_and_double_buffer():
    one = estimate_matmul_tile_bytes(32, 64, 16, a_bytes=2, b_bytes=2)
    two = estimate_matmul_tile_bytes(32, 64, 16, a_bytes=2, b_bytes=2, double_buffer=True)
    assert two > one
    tile = choose_matmul_tile(1024, 2048, 512, 256 * 1024)
    assert tile.required_bytes <= 256 * 1024
    assert tile.m <= 1024 and tile.n <= 2048 and tile.k <= 512


def test_tiling_rejects_when_no_candidate_fits():
    with pytest.raises(TilingError):
        choose_matmul_tile(4096, 4096, 4096, 8, candidates=(256, 128, 64))
