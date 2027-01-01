import pytest
from sifo.runtime.adaptive import AdaptiveRuntimeController, ExecutionMode, HardwareSnapshot, MemoryAdmissionError, ModelMemoryConfig
from sifo.runtime.tiling import TilingError, choose_matmul_tile, estimate_matmul_tile_bytes
MiB = 1024 * 1024

def cfg(**kw):
    d=dict(num_layers=16,num_kv_heads=16,head_dim=64,bytes_per_kv_element=2,bytes_per_weight_layer=300*MiB,bytes_per_cpu_layer=300*MiB,max_context=2048); d.update(kw); return ModelMemoryConfig(**d)

def test_kv_estimate():
    assert AdaptiveRuntimeController.estimate_kv_cache(cfg(),1024)==64*MiB

def test_vulkan_admission():
    p=AdaptiveRuntimeController(HardwareSnapshot(4*1024**3,3*1024**3,device_local_budget_bytes=2*1024**3),runtime_device_bytes=64*MiB)
    assert p.plan_execution(cfg(),prompt_tokens=128,max_new_tokens=128,activation_bytes=64*MiB).mode is ExecutionMode.VULKAN

def test_no_cpu_fallback_when_vulkan_budget_is_insufficient():
    p=AdaptiveRuntimeController(HardwareSnapshot(4*1024**3,3*1024**3,device_local_budget_bytes=256*MiB),runtime_host_bytes=64*MiB)
    with pytest.raises(MemoryAdmissionError, match="Mesa Lavapipe/llvmpipe"):
        p.plan_execution(cfg(),prompt_tokens=128,max_new_tokens=128,activation_bytes=64*MiB)

def test_reject_when_no_budget():
    p=AdaptiveRuntimeController(HardwareSnapshot(2*1024**3,256*MiB,device_local_budget_bytes=256*MiB),runtime_host_bytes=128*MiB,runtime_device_bytes=128*MiB)
    with pytest.raises(MemoryAdmissionError): p.plan_execution(cfg(),prompt_tokens=512,max_new_tokens=512,activation_bytes=128*MiB)

def test_uma_does_not_add_pools():
    p=AdaptiveRuntimeController(HardwareSnapshot(4*1024**3,2*1024**3,device_local_budget_bytes=2*1024**3,is_uma=True),runtime_host_bytes=128*MiB,runtime_device_bytes=128*MiB)
    plan=p.plan_execution(cfg(bytes_per_weight_layer=256*MiB),prompt_tokens=128,max_new_tokens=128,activation_bytes=64*MiB)
    assert plan.host_budget_bytes <= 2*1024**3

def test_context_limit():
    p=AdaptiveRuntimeController(HardwareSnapshot(4*1024**3,3*1024**3))
    with pytest.raises(MemoryAdmissionError,match="exceeds model limit"): p.plan_execution(cfg(),prompt_tokens=2048,max_new_tokens=1,activation_bytes=0)

def test_tile_estimator():
    one=estimate_matmul_tile_bytes(32,64,16,a_bytes=2,b_bytes=2)
    two=estimate_matmul_tile_bytes(32,64,16,a_bytes=2,b_bytes=2,double_buffer=True)
    assert two>one
    tile=choose_matmul_tile(1024,2048,512,256*1024)
    assert tile.required_bytes<=256*1024

def test_no_tile_fits():
    with pytest.raises(TilingError): choose_matmul_tile(4096,4096,4096,8,candidates=(256,128,64))
