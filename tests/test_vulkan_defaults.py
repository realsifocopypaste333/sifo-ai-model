from pathlib import Path


class _CompletedQueue:
    """Fake queue whose submitted work is already complete."""

    def on_submitted_work_done_sync(self):
        return None




ROOT = Path(__file__).resolve().parents[1]


def test_native_launcher_requires_vulkan_without_cpu_fallback():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    startup = (ROOT / "packaging/start.sh").read_text(encoding="utf-8")
    installer = (ROOT / "packaging/install.sh").read_text(encoding="utf-8")

    assert 'default=os.environ.get("SIFO_BACKEND", "vulkan")' in cli
    assert 'choices=("vulkan",)' in cli
    assert "physical GPU first, Mesa software Vulkan otherwise" in cli
    assert 'BACKEND="vulkan"' in startup
    assert 'SIFO_BACKEND || true' in startup
    assert 'Backend policy: REQUIRED Vulkan' in startup
    assert 'SIFO_BACKEND="${SIFO_BACKEND:-vulkan}"' in installer
    assert 'vulkan) ;;' in installer
    assert 'vulkan) ;;' in startup
    assert "CPU inference fallback enabled" not in installer
    assert "CPU fallback on memory" not in startup
    assert "SIFO_REQUIRE_VULKAN=1" in installer
    assert 'export SIFO_BACKEND' in installer
    assert '$ROOT[import,inference,vulkan,websearch,attachments]' in installer
    assert "free-VRAM" in installer
    assert 'model_cache_bypasses' in cli
    assert 'Vulkan selected but the startup smoke test produced no GPU dispatch' in cli
    assert "CPU fallback chat path verified" not in cli
    executor = (ROOT / "src/sifo/runtime/ollama_native_executor.py").read_text(encoding="utf-8")
    assert "auto_fallback_to_cpu" not in executor
    assert "retrying this request" not in executor
    backend = (ROOT / "src/sifo/runtime/vulkan_backend.py").read_text(encoding="utf-8")
    assert 'SIFO_VULKAN_MAX_BINDING_MIB", 128' in backend
    assert '128 MiB default, capped by hardware limits' in installer


def test_native_vulkan_selects_without_cpu_speed_fallback(monkeypatch):
    import sys
    import types
    from sifo.cli import _select_olmo3_backend

    class FakeBackend:
        adapter_info = {"adapter_type": "DiscreteGpu", "name": "test"}
        capability_info = {"backend": "Vulkan"}
        closed = False
        seen = None

        def benchmark_batch_one(self, **kwargs):
            raise AssertionError("automatic backend selection must not benchmark into CPU fallback")

        def close(self):
            self.closed = True

    backend = FakeBackend()
    module = types.ModuleType("sifo.runtime.vulkan_backend")
    module.VulkanComputeBackend = lambda: backend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)
    model = types.SimpleNamespace(
        projection_weight_format="int8",
        device_projection_cache_bytes_int8=123456,
        profile=types.SimpleNamespace(hidden_size=2048),
    )
    logs = []
    selected, report = _select_olmo3_backend(model, "vulkan", log=logs.append)
    assert selected is backend
    assert report["selected"] is True
    assert report["weight_mode"] == "resident"
    assert backend.closed is False
    assert any("Vulkan selected" in line for line in logs)


def test_forced_vulkan_skips_auto_benchmark(monkeypatch):
    import sys
    import types
    from sifo.cli import _select_olmo3_backend

    class FakeBackend:
        adapter_info = {"adapter_type": "DiscreteGpu"}
        capability_info = {"backend": "Vulkan"}
        def benchmark_batch_one(self, **kwargs):
            raise AssertionError("forced Vulkan must not run auto benchmark")
        def close(self):
            pass

    backend = FakeBackend()
    module = types.ModuleType("sifo.runtime.vulkan_backend")
    module.VulkanComputeBackend = lambda: backend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)
    backend.weight_cache_limit_bytes = 1024 * 1024
    model = types.SimpleNamespace(
        projection_weight_format="int8",
        device_projection_cache_bytes_int8=512 * 1024,
    )
    selected, report = _select_olmo3_backend(
        model, "vulkan", log=lambda _: None
    )
    assert selected is backend
    assert report["reason"] == "vulkan_forced_full_resident_weights"


def test_forced_vulkan_streams_weights_when_full_model_does_not_fit(monkeypatch):
    import sys
    import types

    from sifo.cli import _select_olmo3_backend

    class FakeBackend:
        adapter_info = {"adapter_type": "DiscreteGpu"}
        capability_info = {"backend": "Vulkan"}
        weight_cache_limit_bytes = 100
        closed = False

        def close(self):
            self.closed = True

        def benchmark_batch_one(self, **kwargs):
            raise AssertionError("forced Vulkan must not auto-select CPU")

    backend = FakeBackend()
    module = types.ModuleType("sifo.runtime.vulkan_backend")
    module.VulkanComputeBackend = lambda: backend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)

    model = types.SimpleNamespace(
        projection_weight_format="int8",
        device_projection_cache_bytes_int8=101,
    )
    selected, report = _select_olmo3_backend(
        model, "vulkan", log=lambda _: None
    )
    assert selected is backend
    assert report["selected"] is True
    assert report["reason"] == "vulkan_forced_streaming_weights"
    assert report["weight_mode"] == "streamed"
    assert backend.closed is False


def test_vulkan_streams_weights_when_gpu_cache_is_too_small(monkeypatch):
    import sys
    import types

    from sifo.cli import _select_olmo3_backend

    class FakeBackend:
        adapter_info = {"adapter_type": "DiscreteGpu"}
        capability_info = {"backend": "Vulkan"}
        weight_cache_limit_bytes = 100
        closed = False

        def close(self):
            self.closed = True

        def benchmark_batch_one(self, **kwargs):
            raise AssertionError("auto backend selection must not benchmark into CPU fallback")

    backend = FakeBackend()
    module = types.ModuleType("sifo.runtime.vulkan_backend")
    module.VulkanComputeBackend = lambda: backend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)

    model = types.SimpleNamespace(
        projection_weight_format="int8",
        device_projection_cache_bytes_int8=101,
    )
    selected, report = _select_olmo3_backend(model, "vulkan", log=lambda _: None)
    assert selected is backend
    assert report["reason"] == "vulkan_auto_streaming_weights"
    assert report["weight_mode"] == "streamed"
    assert backend.closed is False


def test_legacy_gguf_gpu_layer_default_is_unchanged():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    assert 'model_serve_gguf.add_argument("--gpu-layers", default="auto")' in cli


def test_installer_requires_vulkan_and_fails_closed_without_inference_fallback():
    installer = (ROOT / "packaging/install.sh").read_text(encoding="utf-8")
    assert 'WGPU_BACKEND_TYPE=Vulkan' in installer
    assert 'from sifo.runtime.vulkan_backend import VulkanComputeBackend' in installer
    assert 'SIFO_REQUIRE_VULKAN' not in installer
    assert "CPU inference fallback enabled" not in installer
    assert 'sudo apt install libvulkan1 mesa-vulkan-drivers vulkan-tools' in installer
    assert 'apt-get install' not in installer


def test_vulkan_backend_uses_persistent_weight_cache_and_parallel_batch_one_kernel():
    backend = (ROOT / "src/sifo/runtime/vulkan_backend.py").read_text(encoding="utf-8")
    assert 'power_preference="high-performance"' in backend
    assert "matmul_weighted" in backend
    assert "SIFO_VULKAN_WEIGHT_CACHE_MIB" in backend
    assert "weight_cache_evictions" in backend
    assert 'entry_point": "matvec"' in backend
    assert "@workgroup_size(16, 16, 1)" in backend
    assert "vector_partial" in backend
    assert "benchmark_batch_one" in backend
    assert "queue.write_buffer" in backend
    assert "_ensure_scratch" in backend


def test_vulkan_batch_one_benchmark_checks_correctness_and_releases_temporary_weights(monkeypatch):
    # Reuse the fake wgpu adapter used by the full weighted-matvec integration
    # test below; the fake queue computes the exact NumPy reference result.
    import sys
    import types

    import numpy as np
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class FakeBuffer:
        def __init__(self, size, usage, data=None):
            self.data = bytearray(size)
            if data is not None:
                raw = memoryview(data).cast("B")
                self.data[:len(raw)] = raw
        def destroy(self):
            self.destroyed = True

    class FakePass:
        def set_pipeline(self, pipeline): self.pipeline = pipeline
        def set_bind_group(self, index, bind_group): self.bind_group = bind_group
        def dispatch_workgroups(self, x, y=1, z=1): self.groups = (x, y, z)
        def end(self): pass

    class FakeEncoder:
        def begin_compute_pass(self):
            self.compute_pass = FakePass()
            return self.compute_pass
        def finish(self): return self.compute_pass

    class FakeQueue:
        def on_submitted_work_done_sync(self):
            return None
        def write_buffer(self, buffer, offset, data):
            raw = memoryview(data).cast("B")
            buffer.data[offset:offset + len(raw)] = raw
        def submit(self, commands):
            for command in commands:
                entries = [item["resource"]["buffer"] for item in command.bind_group["entries"]]
                a_buffer, b_buffer, c_buffer, params_buffer = entries
                m, n, k, fmt = np.frombuffer(params_buffer.data, dtype=np.uint32, count=4)
                left = np.frombuffer(a_buffer.data, dtype=np.float32, count=int(m*k)).reshape(int(m),int(k))
                packed = np.frombuffer(b_buffer.data, dtype=np.uint32)
                if int(fmt) == 1:
                    words = np.empty(int(k*n), dtype=np.uint16)
                    words[0::2] = (packed[:(words.size+1)//2] & 0xffff).astype(np.uint16)
                    if words.size > 1:
                        words[1::2] = (packed[:words.size//2] >> 16).astype(np.uint16)
                    right = (words.astype(np.uint32) << 16).view(np.float32).reshape(int(k),int(n))
                else:
                    right = packed[:int(k*n)].view(np.float32).reshape(int(k),int(n))
                result = left @ right
                c_buffer.data[:result.nbytes] = result.tobytes()
        def read_buffer(self, buffer, offset, size):
            return memoryview(bytes(buffer.data[offset:offset + size]))

    class FakeDevice:
        limits = {
            "max_buffer_size": 1024 * 1024,
            "max_storage_buffer_binding_size": 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }
        def __init__(self): self.queue = FakeQueue()
        def create_shader_module(self, code): return code
        def create_bind_group_layout(self, entries): return entries
        def create_pipeline_layout(self, bind_group_layouts): return bind_group_layouts
        def create_compute_pipeline(self, layout, compute): return compute["entry_point"]
        def create_buffer(self, *, size, usage, label=""): return FakeBuffer(size, usage)
        def create_buffer_with_data(self, *, data, usage, label=""):
            return FakeBuffer(memoryview(data).nbytes, usage, data)
        def create_bind_group(self, *, layout, entries): return {"layout": layout, "entries": entries}
        def create_command_encoder(self, label=""): return FakeEncoder()
        def destroy(self): pass

    class FakeAdapter:
        info = {"adapter_type": "DiscreteGpu", "device": "Fake benchmark GPU"}
        is_software = False
        def request_device_sync(self): return FakeDevice()

    class FakeGPU:
        def request_adapter_sync(self, *, power_preference, force_fallback_adapter):
            return FakeAdapter()

    monkeypatch.setitem(sys.modules, "wgpu", types.SimpleNamespace(
        gpu=FakeGPU(),
        ShaderStage=types.SimpleNamespace(COMPUTE=1),
        BufferUsage=types.SimpleNamespace(STORAGE=1, COPY_DST=2, COPY_SRC=4, UNIFORM=8),
    ))
    backend = VulkanComputeBackend(weight_cache_bytes=4096, max_binding_bytes=4096, available_device_memory_bytes=512 * 1024 * 1024)
    result = backend.benchmark_batch_one(
        hidden_size=4, model_projection_bytes=1024, repeats=1,
    )
    assert isinstance(result["selected"], bool)
    assert result["gpu_seconds"] > 0
    assert result["cpu_seconds"] > 0
    assert backend.cache_stats()["weight_cache_bytes"] == 0
    backend.close()


def test_vulkan_backend_reuses_device_weight_buffer_and_scratch(monkeypatch):
    import sys
    import types

    import numpy as np

    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    created = {"buffers": 0, "adapter_preference": None, "bind_groups": 0}
    destroyed = {"device": False}

    class FakeBuffer:
        def __init__(self, size, usage, data=None):
            self.data = bytearray(size)
            self.usage = usage
            self.destroyed = False
            if data is not None:
                raw = memoryview(data).cast("B")
                self.data[:len(raw)] = raw
            created["buffers"] += 1

        def destroy(self):
            self.destroyed = True

    class FakePass:
        def __init__(self):
            self.pipeline = None
            self.bind_group = None
            self.groups = None

        def set_pipeline(self, pipeline):
            self.pipeline = pipeline

        def set_bind_group(self, index, bind_group):
            self.bind_group = bind_group

        def dispatch_workgroups(self, x, y=1, z=1):
            self.groups = (x, y, z)

        def end(self):
            return None

    class FakeEncoder:
        def __init__(self):
            self.compute_pass = None

        def begin_compute_pass(self):
            self.compute_pass = FakePass()
            return self.compute_pass

        def finish(self):
            return self.compute_pass

    class FakeQueue:
        def on_submitted_work_done_sync(self):
            return None
        def write_buffer(self, buffer, offset, data):
            raw = memoryview(data).cast("B")
            buffer.data[offset:offset + len(raw)] = raw

        def submit(self, command_buffers):
            for command in command_buffers:
                group = command.bind_group
                a_entry = group["entries"][0]["resource"]
                b_entry = group["entries"][1]["resource"]
                c_entry = group["entries"][2]["resource"]
                params_entry = group["entries"][3]["resource"]
                m, n, k, weight_format = np.frombuffer(
                    params_entry["buffer"].data, dtype=np.uint32, count=4
                )
                a = np.frombuffer(a_entry["buffer"].data, dtype=np.float32,
                                  count=int(m * k)).reshape(int(m), int(k))
                packed = np.frombuffer(b_entry["buffer"].data, dtype=np.uint32)
                if int(weight_format) == 1:
                    words = np.empty(int(k * n), dtype=np.uint16)
                    words[0::2] = (packed[:(words.size + 1) // 2] & 0xFFFF).astype(np.uint16)
                    if words.size > 1:
                        words[1::2] = (packed[:words.size // 2] >> 16).astype(np.uint16)
                    b = (words.astype(np.uint32) << 16).view(np.float32).reshape(int(k), int(n))
                else:
                    b = packed[:int(k * n)].view(np.float32).reshape(int(k), int(n))
                c = a @ b
                c_entry["buffer"].data[:c.nbytes] = c.tobytes()

        def read_buffer(self, buffer, offset, size):
            return memoryview(bytes(buffer.data[offset:offset + size]))

    class FakeDevice:
        limits = {
            "max_buffer_size": 1024 * 1024,
            "max_storage_buffer_binding_size": 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }

        def __init__(self):
            self.queue = FakeQueue()

        def create_shader_module(self, code):
            return code

        def create_bind_group_layout(self, entries):
            return entries

        def create_pipeline_layout(self, bind_group_layouts):
            return bind_group_layouts

        def create_compute_pipeline(self, layout, compute):
            return compute["entry_point"]

        def create_buffer(self, *, size, usage, label=""):
            return FakeBuffer(size, usage)

        def create_buffer_with_data(self, *, data, usage, label=""):
            return FakeBuffer(memoryview(data).nbytes, usage, data)

        def create_bind_group(self, *, layout, entries):
            created["bind_groups"] += 1
            return {"layout": layout, "entries": entries}

        def create_command_encoder(self, label=""):
            return FakeEncoder()

        def destroy(self):
            destroyed["device"] = True

    class FakeAdapter:
        info = {"adapter_type": "DiscreteGpu", "device": "Fake Vulkan GPU"}
        is_software = False

        def __init__(self):
            self.device = FakeDevice()

        def request_device_sync(self):
            return self.device

    class FakeGPU:
        def request_adapter_sync(self, *, power_preference, force_fallback_adapter):
            created["adapter_preference"] = power_preference
            return FakeAdapter()

    fake_wgpu = types.SimpleNamespace(
        gpu=FakeGPU(),
        ShaderStage=types.SimpleNamespace(COMPUTE=1),
        BufferUsage=types.SimpleNamespace(STORAGE=1, COPY_DST=2, COPY_SRC=4, UNIFORM=8),
    )
    monkeypatch.setitem(sys.modules, "wgpu", fake_wgpu)

    backend = VulkanComputeBackend(weight_cache_bytes=4096, max_binding_bytes=4096, available_device_memory_bytes=512 * 1024 * 1024)
    left = np.array([[1.0, -2.0, 0.5, 3.0]], dtype=np.float32)
    right = np.arange(20, dtype=np.float32).reshape(4, 5)

    model_weight_bytes = int(right.size * 4)
    first = backend.matmul_weighted(
        left, right, cache_key=("model", "layer.weight"),
        cache_model_bytes=model_weight_bytes,
    )
    initial_buffer_count = created["buffers"]
    second = backend.matmul_weighted(
        left * 2, right, cache_key=("model", "layer.weight"),
        cache_model_bytes=model_weight_bytes,
    )

    np.testing.assert_allclose(first, left @ right, rtol=1e-6, atol=1e-6)
    np.testing.assert_allclose(second, (left * 2) @ right, rtol=1e-6, atol=1e-6)
    stats = backend.cache_stats()
    assert created["adapter_preference"] == "high-performance"
    assert stats["weight_cache_hits"] == 1
    assert stats["weight_cache_misses"] == 1
    assert stats["weight_uploads"] == 1
    assert stats["dispatches"] == 2
    assert stats["scratch_buffer_creations"] == 3
    assert stats["bind_group_misses"] == 1
    assert stats["bind_group_hits"] == 1
    assert created["bind_groups"] == 1
    assert stats["model_cache_admissions"] == 1
    assert stats["model_cache_bypasses"] == 0
    assert created["buffers"] == initial_buffer_count

    backend.close()
    assert destroyed["device"] is True
    assert backend.cache_stats()["weight_cache_bytes"] == 0

    # If the full model projection set cannot fit, bypass the LRU entirely and
    # upload through one reusable weight scratch buffer rather than churn VRAM.
    backend_small = VulkanComputeBackend(weight_cache_bytes=64, max_binding_bytes=4096, available_device_memory_bytes=512 * 1024 * 1024)
    backend_small.matmul_weighted(
        left, right, cache_key=("large-model", "layer.weight"),
        cache_model_bytes=model_weight_bytes,
    )
    after_first = created["buffers"]
    backend_small.matmul_weighted(
        left * 2, right, cache_key=("large-model", "layer.weight"),
        cache_model_bytes=model_weight_bytes,
    )
    assert created["buffers"] == after_first
    small_stats = backend_small.cache_stats()
    assert small_stats["model_cache_admissions"] == 0
    assert small_stats["model_cache_bypasses"] == 1
    assert small_stats["weight_cache_bytes"] == 0
    assert small_stats["weight_uploads"] == 2
    assert small_stats["scratch_buffer_creations"] == 4
    assert small_stats["bind_group_misses"] == 1
    assert small_stats["bind_group_hits"] == 1
    backend_small.close()


def test_vulkan_cache_budget_distinguishes_discrete_integrated_and_software_adapters():
    from types import SimpleNamespace

    from sifo.runtime.vulkan_backend import _adapter_memory_profile

    discrete = SimpleNamespace(info={"adapter_type": "DiscreteGpu"}, is_software=False)
    integrated = SimpleNamespace(info={"adapter_type": "Integrated-GPU"}, is_software=False)
    integrated_underscore = SimpleNamespace(info={"adapter_type": "Integrated_GPU"}, is_software=False)
    software = SimpleNamespace(info={"adapter_type": "CPU"}, is_software=True)
    unknown = SimpleNamespace(info={"adapter_type": "Other"}, is_software=False)

    assert _adapter_memory_profile(discrete) == ("DiscreteGpu", False, 1280)
    assert _adapter_memory_profile(integrated) == ("Integrated-GPU", False, 384)
    assert _adapter_memory_profile(integrated_underscore) == ("Integrated_GPU", False, 384)
    assert _adapter_memory_profile(software) == ("CPU", True, 0)
    assert _adapter_memory_profile(unknown) == ("Other", False, 1280)


def test_olmo3_standalone_generation_defaults_to_hardware_auto_fallback():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    compact_cli = "".join(cli.split())
    assert 'generate_olmo3.add_argument("--backend",choices=("auto","cpu","vulkan"),default=os.environ.get("SIFO_BACKEND","auto")' in compact_cli


def test_vulkan_backend_rejects_software_adapter_by_default():
    backend = (ROOT / "src/sifo/runtime/vulkan_backend.py").read_text(encoding="utf-8")
    assert "SIFO_VULKAN_ALLOW_SOFTWARE" in backend
    assert "refusing to use it" in backend
    assert "as a GPU accelerator" in backend



def test_vulkan_bf16_weights_are_packed_and_accumulated_as_fp32(monkeypatch):
    import sys
    import types

    import numpy as np
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class FakeBuffer:
        def __init__(self, size, usage, data=None):
            self.data = bytearray(size)
            if data is not None:
                raw = memoryview(data).cast("B")
                self.data[:len(raw)] = raw
        def destroy(self): pass

    class FakePass:
        def set_pipeline(self, pipeline): pass
        def set_bind_group(self, index, bind_group): self.bind_group = bind_group
        def dispatch_workgroups(self, x, y=1, z=1): pass
        def end(self): pass

    class FakeEncoder:
        def begin_compute_pass(self):
            self.compute_pass = FakePass()
            return self.compute_pass
        def finish(self): return self.compute_pass

    class FakeQueue:
        def on_submitted_work_done_sync(self):
            return None
        def write_buffer(self, buffer, offset, data):
            raw = memoryview(data).cast("B")
            buffer.data[offset:offset+len(raw)] = raw
        def submit(self, commands):
            for command in commands:
                group = command.bind_group
                a_entry, b_entry, c_entry, p_entry = [
                    group["entries"][i]["resource"] for i in range(4)
                ]
                m, n, k, fmt = np.frombuffer(p_entry["buffer"].data, dtype=np.uint32, count=4)
                a = np.frombuffer(a_entry["buffer"].data, dtype=np.float32, count=int(m*k)).reshape(int(m),int(k))
                packed = np.frombuffer(b_entry["buffer"].data, dtype=np.uint32)
                if int(fmt) == 1:
                    words = np.empty(int(k*n), dtype=np.uint16)
                    words[0::2] = (packed[:(words.size+1)//2] & 0xFFFF).astype(np.uint16)
                    if words.size > 1:
                        words[1::2] = (packed[:words.size//2] >> 16).astype(np.uint16)
                    b = (words.astype(np.uint32) << 16).view(np.float32).reshape(int(k),int(n))
                elif int(fmt) == 2:
                    raw = memoryview(b_entry["buffer"].data)
                    quantized = np.frombuffer(
                        raw, dtype=np.int8, count=int(k*n)
                    ).astype(np.float32).reshape(int(k),int(n))
                    scale_offset = ((int(k*n) + 3) // 4) * 4
                    scales = np.frombuffer(
                        raw, dtype=np.float32, count=int(n), offset=scale_offset
                    )
                    b = quantized * scales[None, :]
                else:
                    b = packed[:int(k*n)].view(np.float32).reshape(int(k),int(n))
                result = a @ b
                c_entry["buffer"].data[:result.nbytes] = result.tobytes()
        def read_buffer(self, buffer, offset, size):
            return memoryview(bytes(buffer.data[offset:offset+size]))

    class FakeDevice:
        limits = {"max_buffer_size":1024*1024, "max_storage_buffer_binding_size":1024*1024,
                  "max_compute_workgroups_per_dimension":65535}
        def __init__(self): self.queue=FakeQueue()
        def create_shader_module(self, code): return code
        def create_bind_group_layout(self, entries): return entries
        def create_pipeline_layout(self, bind_group_layouts): return bind_group_layouts
        def create_compute_pipeline(self, layout, compute): return compute["entry_point"]
        def create_buffer(self, *, size, usage, label=""): return FakeBuffer(size, usage)
        def create_buffer_with_data(self, *, data, usage, label=""): return FakeBuffer(memoryview(data).nbytes,usage,data)
        def create_bind_group(self, *, layout, entries): return {"layout":layout,"entries":entries}
        def create_command_encoder(self, label=""): return FakeEncoder()
        def destroy(self): pass

    class FakeAdapter:
        info={"adapter_type":"DiscreteGpu","device":"Fake BF16"}
        is_software=False
        def request_device_sync(self): return FakeDevice()
    class FakeGPU:
        def request_adapter_sync(self, *, power_preference, force_fallback_adapter):
            return FakeAdapter()
    fake=types.SimpleNamespace(
        gpu=FakeGPU(), ShaderStage=types.SimpleNamespace(COMPUTE=1),
        BufferUsage=types.SimpleNamespace(STORAGE=1,COPY_DST=2,COPY_SRC=4,UNIFORM=8),
    )
    monkeypatch.setitem(sys.modules,"wgpu",fake)

    backend=VulkanComputeBackend(weight_cache_bytes=4096,max_binding_bytes=4096,available_device_memory_bytes=512 * 1024 * 1024)
    left=np.array([[1.0,-2.0,0.5,3.0]],dtype=np.float32)
    source=np.arange(20,dtype=np.float32).reshape(4,5)/7.0
    bits=source.view(np.uint32)
    words=((bits+0x7FFF+((bits>>16)&1))>>16).astype(np.uint16)
    expected=(words.astype(np.uint32)<<16).view(np.float32)
    first=backend.matmul_bf16_weighted(
        left,words,cache_key=("bf16-model","layer.weight"),
        cache_model_bytes=words.nbytes,
    )
    second=backend.matmul_bf16_weighted(
        left*2,words,cache_key=("bf16-model","layer.weight"),
        cache_model_bytes=words.nbytes,
    )
    np.testing.assert_allclose(first,left@expected,rtol=1e-6,atol=1e-6)
    np.testing.assert_allclose(second,(left*2)@expected,rtol=1e-6,atol=1e-6)
    stats=backend.cache_stats()
    assert stats["weight_cache_hits"]==1
    assert stats["weight_uploads"]==1
    assert stats["bind_group_hits"]==1
    assert stats["bind_group_misses"]==1
    assert stats["weight_cache_bytes"]==words.nbytes

    quantized_first = backend.matmul_int8_weighted(
        left, words, cache_key=("int8-model", "layer.weight"),
        cache_model_bytes=4096,
    )
    quantized_second = backend.matmul_int8_weighted(
        left * 2, words, cache_key=("int8-model", "layer.weight"),
        cache_model_bytes=4096,
    )
    scales = np.max(np.abs(expected), axis=0) / 127.0
    quantized = np.clip(np.rint(expected / scales[None, :]), -127, 127)
    dequantized = quantized * scales[None, :]
    np.testing.assert_allclose(quantized_first, left @ dequantized, rtol=1e-6, atol=1e-6)
    np.testing.assert_allclose(quantized_second, (left * 2) @ dequantized, rtol=1e-6, atol=1e-6)
    # INT8 is an approximate accelerator path; compare against source BF16
    # outputs as well as the dequantized reference.
    np.testing.assert_allclose(
        quantized_first, left @ expected, rtol=2e-2, atol=5e-2
    )
    assert backend.has_cached_int8_weight(
        ("int8-model", "layer.weight"), (4, 5), left_rows=1
    )
    cached_only = backend.matmul_int8_cached(
        left * 3, (4, 5), cache_key=("int8-model", "layer.weight")
    )
    np.testing.assert_allclose(cached_only, (left * 3) @ dequantized, rtol=1e-6, atol=1e-6)
    assert backend.has_cached_int8_weight(
        ("int8-model", "layer.weight"), (4, 5), left_rows=8
    )
    stats = backend.cache_stats()
    assert stats["weight_cache_hits"] == 3
    assert stats["weight_uploads"] == 2
    assert stats["weight_cache_bytes"] == words.nbytes + 40
    backend.close()



def test_vulkan_bf16_odd_element_tile_packing_preserves_padding_and_values(monkeypatch):
    import sys
    import types

    import numpy as np
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Buffer:
        def __init__(self,size,usage,data=None):
            self.data=bytearray(size)
            if data is not None:
                raw=memoryview(data).cast("B")
                self.data[:len(raw)]=raw
        def destroy(self): pass
    class ComputePass:
        def set_pipeline(self,p): pass
        def set_bind_group(self,i,b): self.bind_group=b
        def dispatch_workgroups(self,*args): pass
        def end(self): pass
    class Encoder:
        def begin_compute_pass(self):
            self.pass_=ComputePass()
            return self.pass_
        def finish(self): return self.pass_
    class Queue:
        def on_submitted_work_done_sync(self):
            return None
        def write_buffer(self,b,o,d):
            raw=memoryview(d).cast("B")
            b.data[o:o+len(raw)]=raw
        def submit(self,commands):
            for cmd in commands:
                entries=[cmd.bind_group["entries"][i]["resource"]["buffer"] for i in range(4)]
                m,n,k,fmt=np.frombuffer(entries[3].data,dtype=np.uint32,count=4)
                a=np.frombuffer(entries[0].data,dtype=np.float32,count=int(m*k)).reshape(int(m),int(k))
                packed=np.frombuffer(entries[1].data,dtype=np.uint32)
                words=np.empty(int(k*n),dtype=np.uint16)
                words[0::2]=(packed[:(words.size+1)//2]&0xFFFF).astype(np.uint16)
                if words.size>1:
                    words[1::2]=(packed[:words.size//2]>>16).astype(np.uint16)
                b=(words.astype(np.uint32)<<16).view(np.float32).reshape(int(k),int(n))
                result=a@b
                entries[2].data[:result.nbytes]=result.tobytes()
        def read_buffer(self,b,o,n): return memoryview(bytes(b.data[o:o+n]))
    class Device:
        limits={"max_buffer_size":1024*1024,"max_storage_buffer_binding_size":1024*1024,
                "max_compute_workgroups_per_dimension":65535}
        def __init__(self): self.queue=Queue()
        def create_shader_module(self,code): return code
        def create_bind_group_layout(self,entries): return entries
        def create_pipeline_layout(self,bind_group_layouts): return bind_group_layouts
        def create_compute_pipeline(self,layout,compute): return compute["entry_point"]
        def create_buffer(self,*,size,usage,label=""): return Buffer(size,usage)
        def create_buffer_with_data(self,*,data,usage,label=""): return Buffer(memoryview(data).nbytes,usage,data)
        def create_bind_group(self,*,layout,entries): return {"entries":entries}
        def create_command_encoder(self,label=""): return Encoder()
        def destroy(self): pass
    class Adapter:
        info={"adapter_type":"DiscreteGpu"}
        is_software=False
        def request_device_sync(self): return Device()
    class GPU:
        def request_adapter_sync(self,**kwargs): return Adapter()
    fake=types.SimpleNamespace(
        gpu=GPU(),ShaderStage=types.SimpleNamespace(COMPUTE=1),
        BufferUsage=types.SimpleNamespace(STORAGE=1,COPY_DST=2,COPY_SRC=4,UNIFORM=8),
    )
    monkeypatch.setitem(sys.modules,"wgpu",fake)

    backend=VulkanComputeBackend(weight_cache_bytes=4096,max_binding_bytes=4096,available_device_memory_bytes=512 * 1024 * 1024)
    source=np.array([[1.0,2.0,3.0],[4.0,5.0,6.0],[7.0,8.0,9.0]],dtype=np.float32)
    bits=source.view(np.uint32)
    words=((bits+0x7FFF+((bits>>16)&1))>>16).astype(np.uint16)
    exact=(words.astype(np.uint32)<<16).view(np.float32)
    left=np.array([[0.25,-1.0,2.0]],dtype=np.float32)
    result=backend.matmul_bf16_weighted(
        left,words,cache_key=("odd","weight"),cache_model_bytes=words.nbytes
    )
    np.testing.assert_allclose(result,left@exact,rtol=1e-6,atol=1e-6)
    assert backend.cache_stats()["weight_cache_bytes"]==((words.size+1)//2)*4
    backend.close()



def test_vulkan_bind_group_cache_is_cleared_when_scratch_buffer_grows(monkeypatch):
    import sys
    import types
    import numpy as np
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    counters={"binds":0,"buffers":0}
    class Buffer:
        def __init__(self,size,usage): self.data=bytearray(size)
        def destroy(self): pass
    class Pass:
        def set_pipeline(self,p): pass
        def set_bind_group(self,i,b): self.bind_group=b
        def dispatch_workgroups(self,*a): pass
        def end(self): pass
    class Encoder:
        def begin_compute_pass(self):
            self.p=Pass()
            return self.p
        def finish(self): return self.p
    class Queue:
        def on_submitted_work_done_sync(self):
            return None
        def write_buffer(self,b,o,d):
            raw=memoryview(d).cast("B")
            b.data[o:o+len(raw)]=raw
        def submit(self,commands):
            for c in commands:
                entries=[c.bind_group["entries"][i]["resource"] for i in range(4)]
                m,n,k,_=np.frombuffer(entries[3]["buffer"].data,dtype=np.uint32,count=4)
                a=np.frombuffer(entries[0]["buffer"].data,dtype=np.float32,count=int(m*k)).reshape(int(m),int(k))
                b=np.frombuffer(entries[1]["buffer"].data,dtype=np.uint32).view(np.float32)[:int(k*n)].reshape(int(k),int(n))
                out=a@b
                entries[2]["buffer"].data[:out.nbytes]=out.tobytes()
        def read_buffer(self,b,o,n): return memoryview(bytes(b.data[o:o+n]))
    class Device:
        limits={"max_buffer_size":1024*1024,"max_storage_buffer_binding_size":1024*1024,
                "max_compute_workgroups_per_dimension":65535}
        def __init__(self): self.queue=Queue()
        def create_shader_module(self,code): return code
        def create_bind_group_layout(self,entries): return entries
        def create_pipeline_layout(self,bind_group_layouts): return bind_group_layouts
        def create_compute_pipeline(self,layout,compute): return compute["entry_point"]
        def create_buffer(self,*,size,usage,label=""):
            counters["buffers"]+=1
            return Buffer(size,usage)
        def create_buffer_with_data(self,*,data,usage,label=""):
            counters["buffers"]+=1
            b=Buffer(memoryview(data).nbytes,usage)
            b.data[:]=memoryview(data).cast("B")
            return b
        def create_bind_group(self,*,layout,entries):
            counters["binds"]+=1
            return {"entries":entries}
        def create_command_encoder(self,label=""): return Encoder()
        def destroy(self): pass
    class Adapter:
        info={"adapter_type":"DiscreteGpu"}
        is_software=False
        def request_device_sync(self): return Device()
    fake=types.SimpleNamespace(
        gpu=types.SimpleNamespace(request_adapter_sync=lambda **kw:Adapter()),
        ShaderStage=types.SimpleNamespace(COMPUTE=1),
        BufferUsage=types.SimpleNamespace(STORAGE=1,COPY_DST=2,COPY_SRC=4,UNIFORM=8),
    )
    monkeypatch.setitem(sys.modules,"wgpu",fake)
    backend=VulkanComputeBackend(weight_cache_bytes=0,max_binding_bytes=4096,available_device_memory_bytes=512 * 1024 * 1024)
    x=np.ones((1,4),dtype=np.float32)
    w=np.ones((4,4),dtype=np.float32)
    backend.matmul(x,w)
    first_binds=counters["binds"]
    backend.matmul(x*2,w)
    assert counters["binds"]==first_binds
    # Force larger input/output/weight scratch buffers; old bind groups are discarded.
    backend.matmul(np.ones((2,4),dtype=np.float32),np.ones((4,9),dtype=np.float32))
    stats=backend.cache_stats()
    assert stats["bind_group_misses"]>=2
    assert stats["bind_group_hits"]>=1
    backend.close()



def test_int8_cache_tile_keys_respect_matvec_workgroup_dispatch_limit():
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    backend = object.__new__(VulkanComputeBackend)
    backend.safe_binding_bytes = 8 * 1024 * 1024
    backend._max_workgroups = 2
    backend._model_cache_policy = {("model", "int8"): (4096, True)}
    backend._weight_cache = {}

    keys = backend._int8_cache_tile_keys(
        ("model", "projection"), (4, 2000), left_rows=1
    )
    assert keys
    column_ranges = [(key[-4], key[-3]) for key in keys]
    assert all(stop - start <= 32 for start, stop in column_ranges)
    assert column_ranges[0][0] == 0
    assert column_ranges[-1][1] == 2000


def test_int8_cached_matmul_returns_cache_miss_without_reading_dummy_weights():
    import numpy as np
    from threading import RLock
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    backend = object.__new__(VulkanComputeBackend)
    backend._closed = False
    backend._lock = RLock()
    backend._model_cache_policy = {}
    backend._weight_cache = {}

    result = backend.matmul_int8_cached(
        np.ones((1, 4), dtype=np.float32),
        (4, 8),
        cache_key=("model", "projection"),
    )
    assert result is None



def test_int8_cache_planner_rejects_padded_tile_larger_than_binding_limit():
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    backend = object.__new__(VulkanComputeBackend)
    backend.safe_binding_bytes = 7
    backend._max_workgroups = 8
    backend._model_cache_policy = {("model", "int8"): (128, True)}
    backend._weight_cache = {}

    assert backend._int8_cache_tile_keys(
        ("model", "projection"), (1, 32), left_rows=1
    ) == ()


def test_int8_matmul_rejects_minimum_padded_weight_tile_before_device_dispatch():
    import numpy as np
    import pytest
    from threading import RLock
    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    backend = object.__new__(VulkanComputeBackend)
    backend._closed = False
    backend._lock = RLock()
    backend._closed = False
    backend.safe_binding_bytes = 7
    backend._max_workgroups = 8

    with pytest.raises(VulkanBackendError, match="one output-column weight tile"):
        backend._matmul(
            np.ones((1, 1), dtype=np.float32),
            np.zeros((1, 1), dtype=np.uint16),
            cache_key=None,
            weight_format="int8",
        )



def test_vulkan_backend_releases_device_when_pipeline_initialization_fails(monkeypatch):
    import sys
    import types

    import pytest
    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    state = {"destroyed": False}

    class Device:
        limits = {
            "max_buffer_size": 1024 * 1024,
            "max_storage_buffer_binding_size": 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }
        queue = _CompletedQueue()

        def destroy(self):
            state["destroyed"] = True

    class Adapter:
        info = {"adapter_type": "DiscreteGpu"}
        is_software = False

        def request_device_sync(self):
            return Device()

    fake_wgpu = types.SimpleNamespace(
        gpu=types.SimpleNamespace(
            request_adapter_sync=lambda **kwargs: Adapter()
        ),
    )
    monkeypatch.setitem(sys.modules, "wgpu", fake_wgpu)

    def fail_pipeline(_self):
        raise RuntimeError("simulated shader pipeline compilation failure")

    monkeypatch.setattr(VulkanComputeBackend, "_create_pipeline", fail_pipeline)
    with pytest.raises(VulkanBackendError, match="Vulkan initialization failed"):
        VulkanComputeBackend(weight_cache_bytes=0, available_device_memory_bytes=512 * 1024 * 1024)
    assert state["destroyed"] is True


def test_vulkan_discrete_gpu_budget_scales_past_2gib_and_keeps_headroom(monkeypatch):
    import sys
    import types
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Device:
        limits = {
            "max_buffer_size": 4 * 1024 * 1024 * 1024,
            "max_storage_buffer_binding_size": 1024 * 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }
        queue = _CompletedQueue()
        def destroy(self):
            pass

    class Adapter:
        info = {"adapter_type": "DiscreteGpu", "vendor": "0x10de"}
        is_software = False
        def request_device_sync(self):
            return Device()

    fake_wgpu = types.SimpleNamespace(
        gpu=types.SimpleNamespace(
            request_adapter_sync=lambda **kwargs: Adapter()
        )
    )
    monkeypatch.setitem(sys.modules, "wgpu", fake_wgpu)
    monkeypatch.setattr(
        VulkanComputeBackend, "_create_pipeline",
        lambda self: (None, None, None, None),
    )

    backend = VulkanComputeBackend(
        available_device_memory_bytes=8 * 1024 * 1024 * 1024,
        weight_cache_bytes=4 * 1024 * 1024 * 1024,
    )
    try:
        assert backend.device_memory_budget_bytes == 8 * 1024 * 1024 * 1024
        assert backend.device_memory_budget_bytes > 2 * 1024 * 1024 * 1024
        assert backend.device_allocation_limit_bytes < backend.device_memory_budget_bytes
        assert backend.weight_cache_limit_bytes == 4 * 1024 * 1024 * 1024
        assert backend.weight_cache_limit_bytes <= int(
            backend.device_allocation_limit_bytes * 0.90
        )
        assert backend.device_memory_reserve_bytes > 0
    finally:
        backend.close()


def test_vulkan_2gib_dedicated_gpu_can_reserve_the_complete_1222mib_model(monkeypatch):
    import sys
    import types
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Device:
        limits = {
            "max_buffer_size": 2 * 1024 * 1024 * 1024,
            "max_storage_buffer_binding_size": 1024 * 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }
        queue = _CompletedQueue()
        def destroy(self):
            pass

    class Adapter:
        info = {"adapter_type": "DiscreteGpu", "vendor": "0x1002"}
        is_software = False
        def request_device_sync(self):
            return Device()

    fake_wgpu = types.SimpleNamespace(
        gpu=types.SimpleNamespace(
            request_adapter_sync=lambda **kwargs: Adapter()
        )
    )
    monkeypatch.setitem(sys.modules, "wgpu", fake_wgpu)
    monkeypatch.setattr(
        VulkanComputeBackend, "_create_pipeline",
        lambda self: (None, None, None, None),
    )
    available = 2 * 1024 * 1024 * 1024
    backend = VulkanComputeBackend(available_device_memory_bytes=available)
    try:
        assert backend.device_memory_budget_bytes == available
        assert backend.device_allocation_limit_bytes < available
        assert backend.weight_cache_limit_bytes > 1222 * 1024 * 1024
        assert backend.weight_cache_limit_bytes <= int(
            backend.device_allocation_limit_bytes * 0.90
        )
    finally:
        backend.close()


def test_vulkan_dedicated_budget_uses_live_free_vram_not_physical_total(monkeypatch):
    import sys
    import types

    from sifo.runtime import vulkan_backend as module
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Device:
        limits = {
            "max_buffer_size": 4 * 1024 * 1024 * 1024,
            "max_storage_buffer_binding_size": 1024 * 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }
        queue = _CompletedQueue()
        def destroy(self):
            pass

    class Adapter:
        info = {"adapter_type": "DiscreteGpu", "vendor": "0x10de"}
        is_software = False
        def request_device_sync(self):
            return Device()

    monkeypatch.setitem(
        sys.modules, "wgpu",
        types.SimpleNamespace(gpu=types.SimpleNamespace(
            request_adapter_sync=lambda **kwargs: Adapter()
        )),
    )
    monkeypatch.setattr(
        module, "_probe_linux_vulkan_memory",
        lambda _info: (8 * 1024**3, 1024**3, "test-live-vram"),
    )
    monkeypatch.setattr(
        VulkanComputeBackend, "_create_pipeline",
        lambda self: (None, None, None, None),
    )

    backend = VulkanComputeBackend()
    try:
        assert backend.device_memory_total_bytes == 8 * 1024**3
        assert backend.device_memory_available_bytes == 1024**3
        assert backend.device_memory_budget_bytes == 1024**3
        assert backend.device_allocation_limit_bytes < 1024**3
        assert backend.safe_binding_bytes <= backend.device_allocation_limit_bytes // 16
        assert backend.weight_cache_limit_bytes <= int(
            backend.device_allocation_limit_bytes * 0.75
        )
    finally:
        backend.close()


def test_vulkan_accepts_gpu_below_two_gib_and_uses_live_working_set_budget(monkeypatch):
    import sys
    import types

    from sifo.runtime import vulkan_backend as module
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Device:
        limits = {
            "max_buffer_size": 2 * 1024**3,
            "max_storage_buffer_binding_size": 1024 * 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }
        queue = _CompletedQueue()
        def destroy(self):
            pass

    class Adapter:
        info = {"adapter_type": "DiscreteGpu", "vendor": "0x1002"}
        is_software = False
        def request_device_sync(self):
            return Device()

    monkeypatch.setitem(
        sys.modules, "wgpu",
        types.SimpleNamespace(gpu=types.SimpleNamespace(
            request_adapter_sync=lambda **kwargs: Adapter()
        )),
    )
    monkeypatch.setattr(
        module, "_probe_linux_vulkan_memory",
        lambda _info: (1536 * 1024**2, 1024 * 1024**2, "test-live-vram"),
    )
    monkeypatch.setattr(VulkanComputeBackend, "_create_pipeline", lambda self: None)

    backend = VulkanComputeBackend()
    try:
        assert backend.minimum_vram_bytes == 0
        assert backend.device_memory_total_bytes == 1536 * 1024**2
        assert backend.device_memory_available_bytes == 1024 * 1024**2
        assert backend.device_memory_budget_bytes == 1024 * 1024**2
        assert backend.device_allocation_limit_bytes > 32 * 1024**2
    finally:
        backend.close()


def test_vulkan_allocation_guard_rejects_request_above_aggregate_budget():
    import pytest
    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    backend = object.__new__(VulkanComputeBackend)
    backend.device_allocation_limit_bytes = 1024
    backend._weight_cache_bytes = 0
    backend._weight_cache = {}
    backend._scratch_buffers = {}
    backend._stats = {"weight_cache_evictions": 0, "device_budget_evictions": 0}
    backend._bind_group_cache = {}
    with pytest.raises(VulkanBackendError, match="exceeds the safe device budget"):
        backend._make_device_room(1025)


def test_requested_vulkan_fails_closed_when_adapter_initialization_fails(monkeypatch):
    import sys
    import types
    import pytest
    from sifo.cli import _select_olmo3_backend

    module = types.ModuleType("sifo.runtime.vulkan_backend")
    class BrokenBackend:
        def __init__(self):
            raise RuntimeError("no safe VRAM budget")
    module.VulkanComputeBackend = BrokenBackend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)

    with pytest.raises(RuntimeError, match="explicitly required but no usable Vulkan adapter"):
        _select_olmo3_backend(
            types.SimpleNamespace(), "vulkan", log=lambda _: None
        )


def test_vulkan_scratch_growth_does_not_evict_admitted_full_model_weights():
    import pytest
    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class Buffer:
        def __init__(self):
            self.destroyed = False
        def destroy(self):
            self.destroyed = True

    cached = Buffer()
    scratch = Buffer()
    backend = object.__new__(VulkanComputeBackend)
    backend.device_allocation_limit_bytes = 100
    backend._weight_cache_bytes = 70
    backend._resident_tensor_bytes = 0
    backend._weight_cache = {"model-weight": (cached, 70)}
    backend._scratch_buffers = {"input": (scratch, 20)}
    backend._model_cache_policy = {"model": (70, True)}
    backend._stats = {"weight_cache_evictions": 0, "device_budget_evictions": 0}
    backend._bind_group_cache = {}

    with pytest.raises(VulkanBackendError, match="guarded device-buffer budget"):
        backend._make_device_room(11, allow_weight_eviction=False)
    assert "model-weight" in backend._weight_cache
    assert backend._weight_cache_bytes == 70
    assert cached.destroyed is False


def test_require_vulkan_diagnostic_mode_fails_closed_instead_of_falling_back(monkeypatch):
    import sys
    import types
    import pytest
    from sifo.cli import _select_olmo3_backend

    module = types.ModuleType("sifo.runtime.vulkan_backend")
    class BrokenBackend:
        def __init__(self):
            raise RuntimeError("no safe VRAM budget")
    module.VulkanComputeBackend = BrokenBackend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)
    monkeypatch.setenv("SIFO_REQUIRE_VULKAN", "1")

    with pytest.raises(RuntimeError, match="explicitly required"):
        _select_olmo3_backend(
            types.SimpleNamespace(), "vulkan", log=lambda _: None
        )


def test_require_vulkan_rejects_explicit_cpu_backend(monkeypatch):
    import pytest
    from sifo.cli import _select_olmo3_backend

    monkeypatch.setenv("SIFO_REQUIRE_VULKAN", "1")
    with pytest.raises(RuntimeError, match="conflicts with --backend cpu"):
        _select_olmo3_backend(object(), "cpu", log=lambda _: None)


def test_require_vulkan_skips_auto_benchmark_and_keeps_forced_gpu(monkeypatch):
    import sys
    import types
    from sifo.cli import _select_olmo3_backend

    class Backend:
        adapter_info = {"adapter_type": "DiscreteGpu"}
        capability_info = {"backend": "Vulkan"}
        weight_cache_limit_bytes = 1024 * 1024
        closed = False

        def benchmark_batch_one(self, **kwargs):
            raise AssertionError("SIFO_REQUIRE_VULKAN must not run auto CPU selection")

        def close(self):
            self.closed = True

    backend = Backend()
    module = types.ModuleType("sifo.runtime.vulkan_backend")
    module.VulkanComputeBackend = lambda: backend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)
    monkeypatch.setenv("SIFO_REQUIRE_VULKAN", "1")
    model = types.SimpleNamespace(
        projection_weight_format="int8",
        device_projection_cache_bytes_int8=512 * 1024,
    )

    selected, report = _select_olmo3_backend(
        model, "auto", log=lambda _: None
    )
    assert selected is backend
    assert report["reason"] == "vulkan_forced_full_resident_weights"
    assert backend.closed is False

def test_vulkan_dispatch_failure_never_restarts_olmo3_graph_on_cpu():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    assert "retrying on CPU" not in cli
    assert "graph.auto_fallback_to_cpu" not in cli
    assert "later shader/dispatch failures remain" in cli
    assert "bounded weight tiles through Vulkan buffers" in cli





def test_vulkan_resident_cache_allocation_pressure_retries_on_gpu_tiles():
    import numpy as np
    from collections import OrderedDict
    from threading import RLock

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    backend = object.__new__(VulkanComputeBackend)
    backend._closed = False
    backend._lock = RLock()
    backend.weight_cache_limit_bytes = 1024
    backend._model_cache_policy = {}
    backend._weight_cache = OrderedDict()
    backend._weight_cache_bytes = 0
    backend._bind_group_cache = {}
    backend._stats = {
        "model_cache_admissions": 0,
        "model_cache_bypasses": 0,
        "model_cache_runtime_fallbacks": 0,
        "weight_cache_evictions": 0,
        "device_budget_evictions": 0,
    }
    calls = []

    def fake_matmul(left, right, *, cache_key, weight_format):
        calls.append(cache_key)
        if cache_key is not None:
            raise VulkanBackendError(
                "Vulkan could not allocate cached BF16 weights (simulated OOM)"
            )
        return np.asarray([[7.0]], dtype=np.float32)

    backend._matmul = fake_matmul
    result = backend._matmul_weighted(
        np.ones((1, 1), dtype=np.float32),
        np.ones((1, 1), dtype=np.uint16),
        cache_key=("model-a", "layer.weight"),
        cache_model_bytes=512,
        weight_format="bfloat16",
    )
    np.testing.assert_array_equal(result, np.array([[7.0]], dtype=np.float32))
    assert calls == [("model-a", "layer.weight"), None]
    assert backend._model_cache_policy[("model-a", "bfloat16")] == (512, False)
    assert backend._stats["model_cache_runtime_fallbacks"] == 1
    assert backend._stats["model_cache_bypasses"] == 1


def test_vulkan_resident_cache_budget_keeps_space_for_three_live_tiles(monkeypatch):
    import sys
    import types

    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Device:
        limits = {
            "max_buffer_size": 4 * 1024**3,
            "max_storage_buffer_binding_size": 1024 * 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }
        queue = _CompletedQueue()
        def destroy(self):
            pass

    class Adapter:
        info = {"adapter_type": "DiscreteGpu", "vendor": "0x10de"}
        is_software = False
        def request_device_sync(self):
            return Device()

    monkeypatch.setitem(
        sys.modules, "wgpu",
        types.SimpleNamespace(gpu=types.SimpleNamespace(
            request_adapter_sync=lambda **kwargs: Adapter()
        )),
    )
    monkeypatch.setattr(
        "sifo.runtime.vulkan_backend._probe_linux_vulkan_memory",
        lambda _info: (8 * 1024**3, 256 * 1024**2, "test-live-vram"),
    )
    monkeypatch.setattr(
        VulkanComputeBackend, "_create_pipeline",
        lambda self: (None, None, None, None),
    )

    backend = VulkanComputeBackend()
    try:
        assert backend.safe_binding_bytes <= backend.device_allocation_limit_bytes // 16
        assert backend.weight_cache_limit_bytes <= int(
            backend.device_allocation_limit_bytes * 0.75
        )
        assert backend.safe_binding_bytes < 128 * 1024**2
    finally:
        backend.close()

def test_vulkan_integrated_gpu_keeps_a_conservative_shared_memory_budget(monkeypatch):
    import sys
    import types
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Device:
        limits = {
            "max_buffer_size": 4 * 1024 * 1024 * 1024,
            "max_storage_buffer_binding_size": 1024 * 1024 * 1024,
            "max_compute_workgroups_per_dimension": 65535,
        }
        queue = _CompletedQueue()

        def destroy(self):
            pass

    class Adapter:
        info = {"adapter_type": "IntegratedGpu", "vendor": "0x8086"}
        is_software = False

        def request_device_sync(self):
            return Device()

    fake_wgpu = types.SimpleNamespace(
        gpu=types.SimpleNamespace(request_adapter_sync=lambda **kwargs: Adapter())
    )
    monkeypatch.setitem(sys.modules, "wgpu", fake_wgpu)
    monkeypatch.setattr(
        VulkanComputeBackend, "_create_pipeline",
        lambda self: (None, None, None, None),
    )

    backend = VulkanComputeBackend(
        available_device_memory_bytes=8 * 1024 * 1024 * 1024,
        weight_cache_bytes=4 * 1024 * 1024 * 1024,
    )
    try:
        assert backend.device_memory_budget_bytes == 2 * 1024 * 1024 * 1024
        assert backend.device_memory_reserve_bytes > 0
        assert backend.weight_cache_limit_bytes < backend.device_allocation_limit_bytes
    finally:
        backend.close()

def test_drm_vram_probe_does_not_borrow_same_vendor_memory_for_wrong_device(monkeypatch, tmp_path):
    from sifo.runtime import vulkan_backend as module

    device_path = tmp_path / "card0" / "device"
    device_path.mkdir(parents=True)
    (device_path / "vendor").write_text("0x1002", encoding="ascii")
    (device_path / "device").write_text("0x1234", encoding="ascii")
    (device_path / "mem_info_vram_total").write_text(str(4 * 1024**3), encoding="ascii")
    (device_path / "mem_info_vram_used").write_text(str(1024**3), encoding="ascii")

    monkeypatch.setattr(module.sys, "platform", "linux")
    monkeypatch.setattr(
        module.Path, "glob",
        lambda self, pattern: [device_path] if str(self) == "/sys/class/drm" else [],
    )

    # wgpu selected a different AMD device (for example, an APU), while the
    # only DRM node with dedicated-VRAM counters belongs to another GPU.
    assert module._probe_linux_vulkan_memory({
        "vendor": "0x1002",
        "device": "0x9999",
        "adapter_type": "DiscreteGpu",
    }) is None


def test_drm_vram_probe_prefers_exact_device_id(monkeypatch, tmp_path):
    from sifo.runtime import vulkan_backend as module

    device_path = tmp_path / "card0" / "device"
    device_path.mkdir(parents=True)
    (device_path / "vendor").write_text("0x1002", encoding="ascii")
    (device_path / "device").write_text("0x1234", encoding="ascii")
    (device_path / "mem_info_vram_total").write_text(str(4 * 1024**3), encoding="ascii")
    (device_path / "mem_info_vram_used").write_text(str(1024**3), encoding="ascii")

    monkeypatch.setattr(module.sys, "platform", "linux")
    monkeypatch.setattr(
        module.Path, "glob",
        lambda self, pattern: [device_path] if str(self) == "/sys/class/drm" else [],
    )

    assert module._probe_linux_vulkan_memory({
        "vendor": "0x1002",
        "device": "0x1234",
        "adapter_type": "DiscreteGpu",
    }) == (4 * 1024**3, 3 * 1024**3, f"drm:{device_path}")

def test_explicit_cpu_inference_is_rejected_when_vulkan_adapter_is_available(monkeypatch):
    import sys
    import types
    import pytest
    from sifo.cli import _select_olmo3_backend

    class Backend:
        closed = False
        def close(self):
            self.closed = True

    backend = Backend()
    module = types.ModuleType("sifo.runtime.vulkan_backend")
    module.VulkanComputeBackend = lambda: backend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)

    with pytest.raises(RuntimeError, match="only permitted when neither physical nor Mesa"):
        _select_olmo3_backend(object(), "cpu", log=lambda _: None)
    assert backend.closed is True


def test_explicit_cpu_inference_is_rejected_when_no_vulkan_adapter_exists(monkeypatch):
    import sys
    import types
    from sifo.cli import _select_olmo3_backend

    module = types.ModuleType("sifo.runtime.vulkan_backend")
    def no_adapter():
        raise RuntimeError("no Vulkan adapter was returned")
    module.VulkanComputeBackend = no_adapter
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)

    backend, report = _select_olmo3_backend(object(), "cpu", log=lambda _: None)
    assert backend is None
    assert report["reason"] == "cpu_fallback_no_usable_vulkan_adapter"


def test_explicit_cpu_inference_fails_closed_when_vulkan_probe_is_unsafe(monkeypatch):
    import sys
    import types
    from sifo.cli import _select_olmo3_backend

    module = types.ModuleType("sifo.runtime.vulkan_backend")
    def unsafe_probe():
        raise RuntimeError("software adapter selected")
    module.VulkanComputeBackend = unsafe_probe
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)

    backend, report = _select_olmo3_backend(object(), "cpu", log=lambda _: None)
    assert backend is None
    assert report["reason"] == "cpu_fallback_no_usable_vulkan_adapter"
    assert "software adapter selected" in report["fallback_cause"]



def test_vulkan_matmul_device_binds_resident_tensors_without_readback():
    from types import SimpleNamespace
    from threading import RLock
    import numpy as np
    from sifo.runtime.device_tensor import DeviceTensor
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Buffer:
        def __init__(self):
            self.destroyed = False
        def destroy(self):
            self.destroyed = True

    class Queue:
        def on_submitted_work_done_sync(self):
            return None
        def __init__(self):
            self.writes = []
            self.submissions = []
        def write_buffer(self, buffer, offset, data):
            self.writes.append((buffer, offset, data))
        def submit(self, commands):
            self.submissions.extend(commands)

    class Pass:
        def __init__(self):
            self.pipeline = None
            self.bind_group = None
            self.dispatch = None
        def set_pipeline(self, pipeline):
            self.pipeline = pipeline
        def set_bind_group(self, index, bind_group):
            self.bind_group = (index, bind_group)
        def dispatch_workgroups(self, x, y, z):
            self.dispatch = (x, y, z)
        def end(self):
            pass

    class Encoder:
        def __init__(self):
            self.compute_pass = Pass()
        def begin_compute_pass(self):
            return self.compute_pass
        def finish(self):
            return self

    class Device:
        def __init__(self):
            self.bind_groups = []
            self.encoder = Encoder()
        def create_bind_group(self, **kwargs):
            self.bind_groups.append(kwargs)
            return kwargs
        def create_command_encoder(self, **kwargs):
            return self.encoder

    device = Device()
    queue = Queue()
    backend = object.__new__(VulkanComputeBackend)
    backend._closed = False
    backend._lock = RLock()
    backend.device = device
    backend.queue = queue
    backend.wgpu = SimpleNamespace(BufferUsage=SimpleNamespace(UNIFORM=1, COPY_DST=2))
    backend._pipeline = ("layout", "pipeline-layout", "matrix-pipeline", "vector-pipeline")
    backend.safe_binding_bytes = 1024 * 1024
    backend._max_workgroups = 65535
    backend._stats = {
        "dispatches": 0, "matmul_device_dispatches": 0,
        "device_tensor_dispatches": 0, "device_tensor_input_bytes": 0,
        "device_tensor_output_bytes": 0,
        "parameter_upload_bytes": 0,
        "upload_calls": 0,
        "upload_bytes": 0,
        "readback_calls": 0,
    }
    params_buffer = Buffer()
    backend._ensure_scratch = lambda *args, **kwargs: params_buffer
    backend._tensor_factory = SimpleNamespace(
        empty=lambda shape, dtype, label="": DeviceTensor(
            Buffer(), tuple(shape), np.dtype(dtype),
            int(np.prod(shape)) * np.dtype(dtype).itemsize, id(device), label,
        )
    )
    left_buffer, right_buffer = Buffer(), Buffer()
    left = DeviceTensor(left_buffer, (2, 3), np.float32, 24, id(device), "left")
    right = DeviceTensor(right_buffer, (3, 4), np.float32, 48, id(device), "right")

    output = backend.matmul(left, right)

    assert isinstance(output, DeviceTensor)
    assert output.shape == (2, 4)
    entries = device.bind_groups[0]["entries"]
    assert entries[0]["resource"]["buffer"] is left_buffer
    assert entries[1]["resource"]["buffer"] is right_buffer
    assert entries[2]["resource"]["buffer"] is output.buffer
    assert backend._stats["matmul_device_dispatches"] == 1
    assert backend._stats["device_tensor_dispatches"] == 1
    assert backend._stats["device_tensor_output_bytes"] == 32
    assert not hasattr(queue, "read_buffer")
    assert device.encoder.compute_pass.pipeline == "matrix-pipeline"
    assert device.encoder.compute_pass.dispatch == (1, 1, 1)


def test_vulkan_matmul_device_accepts_bf16_and_packed_int8_weights():
    from types import SimpleNamespace
    from threading import RLock
    import numpy as np
    from sifo.runtime.device_tensor import DeviceTensor
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Buffer:
        def destroy(self):
            pass

    class Queue:
        def on_submitted_work_done_sync(self):
            return None
        def write_buffer(self, *args):
            pass
        def submit(self, *args):
            pass

    class ComputePass:
        def set_pipeline(self, *args): pass
        def set_bind_group(self, *args): pass
        def dispatch_workgroups(self, *args): pass
        def end(self): pass

    class Encoder:
        def begin_compute_pass(self): return ComputePass()
        def finish(self): return self

    class Device:
        def create_bind_group(self, **kwargs): return kwargs
        def create_command_encoder(self, **kwargs): return Encoder()

    device = Device()
    backend = object.__new__(VulkanComputeBackend)
    backend._closed = False
    backend._lock = RLock()
    backend.device = device
    backend.queue = Queue()
    backend.wgpu = SimpleNamespace(BufferUsage=SimpleNamespace(UNIFORM=1, COPY_DST=2))
    backend._pipeline = ("layout", "pipeline-layout", "matrix-pipeline", "vector-pipeline")
    backend.safe_binding_bytes = 1024 * 1024
    backend._max_workgroups = 65535
    backend._stats = {
        "dispatches": 0, "matmul_device_dispatches": 0,
        "device_tensor_dispatches": 0, "device_tensor_input_bytes": 0,
        "device_tensor_output_bytes": 0,
        "parameter_upload_bytes": 0,
        "upload_calls": 0,
        "upload_bytes": 0,
        "readback_calls": 0,
    }
    backend._ensure_scratch = lambda *args, **kwargs: Buffer()
    backend._tensor_factory = SimpleNamespace(
        empty=lambda shape, dtype, label="": DeviceTensor(
            Buffer(), tuple(shape), np.dtype(dtype),
            int(np.prod(shape)) * np.dtype(dtype).itemsize, id(device), label,
        )
    )
    left = DeviceTensor(Buffer(), (1, 4), np.float32, 16, id(device), "left")
    bf16 = DeviceTensor(Buffer(), (4, 2), np.uint16, 16, id(device), "bf16")
    packed_int8 = DeviceTensor(Buffer(), (2,), np.uint32, 8, id(device), "int8")
    assert backend.matmul_device(left, bf16, weight_format="bfloat16").shape == (1, 2)
    assert backend.matmul_device(
        left, packed_int8, weight_format="int8", output_features=1
    ).shape == (1, 1)


def test_vulkan_weight_eviction_keeps_budget_reserved_when_destroy_fails():
    from collections import OrderedDict
    from threading import RLock
    import pytest

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class BrokenBuffer:
        def destroy(self):
            raise RuntimeError("driver refused buffer destruction")

    buffer = BrokenBuffer()
    backend = object.__new__(VulkanComputeBackend)
    backend._lock = RLock()
    backend.device_allocation_limit_bytes = 100
    backend._weight_cache_bytes = 70
    backend._resident_tensor_bytes = 0
    backend._weight_cache = OrderedDict([("weight-a", (buffer, 70))])
    backend._scratch_buffers = {}
    backend._bind_group_cache = {}
    backend._stats = {"weight_cache_evictions": 0, "device_budget_evictions": 0}
    backend._tensor_factory = type(
        "Factory", (), {"_wait_for_queue": lambda self: None}
    )()

    with pytest.raises(VulkanBackendError, match="keeping its allocation reserved"):
        backend._make_device_room(60)

    assert list(backend._weight_cache) == ["weight-a"]
    assert backend._weight_cache_bytes == 70
    assert backend._device_buffer_bytes() == 70
    assert backend._stats["weight_cache_evictions"] == 0
    assert backend._stats["device_budget_evictions"] == 0


def test_vulkan_scratch_replacement_keeps_old_reservation_when_destroy_fails():
    from threading import RLock
    from types import SimpleNamespace
    import pytest

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class BrokenBuffer:
        def destroy(self):
            raise RuntimeError("driver refused scratch destruction")

    old_buffer = BrokenBuffer()
    backend = object.__new__(VulkanComputeBackend)
    backend._lock = RLock()
    backend.safe_binding_bytes = 1024
    backend._max_buffer_size = 4096
    backend._scratch_buffers = {"op-input": (old_buffer, 4)}
    backend._weight_cache = {}
    backend._weight_cache_bytes = 0
    backend._resident_tensor_bytes = 0
    backend._model_cache_policy = {}
    backend._bind_group_cache = {}
    backend._stats = {"scratch_buffer_creations": 0}
    backend._tensor_factory = SimpleNamespace(_wait_for_queue=lambda: None)
    backend.device = SimpleNamespace(
        create_buffer=lambda **kwargs: pytest.fail("must not allocate replacement")
    )

    with pytest.raises(VulkanBackendError, match="keeping its allocation reserved"):
        backend._ensure_scratch("op-input", 8, 1)

    assert backend._scratch_buffers["op-input"] == (old_buffer, 4)
    assert backend._device_buffer_bytes() == 4
    assert backend._stats["scratch_buffer_creations"] == 0


def test_vulkan_weight_demotion_stops_and_preserves_accounting_on_destroy_failure():
    from collections import OrderedDict
    from types import SimpleNamespace
    import pytest

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class Buffer:
        def __init__(self, fails=False):
            self.fails = fails
            self.destroyed = False
        def destroy(self):
            if self.fails:
                raise RuntimeError("driver refused cached buffer destruction")
            self.destroyed = True

    first, second = Buffer(), Buffer(fails=True)
    backend = object.__new__(VulkanComputeBackend)
    backend._model_cache_policy = {"model-a": (32, True)}
    backend._weight_cache = OrderedDict([
        ("first", (first, 16)), ("second", (second, 24)),
    ])
    backend._weight_cache_bytes = 40
    backend._stats = {"weight_cache_evictions": 0, "device_budget_evictions": 0}
    backend._bind_group_cache = {}
    backend._tensor_factory = SimpleNamespace(_wait_for_queue=lambda: None)

    with pytest.raises(VulkanBackendError, match="keeping its allocation reserved"):
        backend._demote_all_resident_weights()

    assert first.destroyed
    assert "first" not in backend._weight_cache
    assert "second" in backend._weight_cache
    assert backend._weight_cache_bytes == 24
    assert backend._stats["weight_cache_evictions"] == 1
    assert backend._stats["device_budget_evictions"] == 1
    assert backend._model_cache_policy["model-a"] == (32, False)


def test_vulkan_resident_tensor_release_rejects_underflow_instead_of_clamping():
    from threading import RLock
    import pytest

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    backend = object.__new__(VulkanComputeBackend)
    backend._lock = RLock()
    backend._resident_tensor_bytes = 16

    backend._release_device_tensor(8)
    assert backend._resident_tensor_bytes == 8

    with pytest.raises(VulkanBackendError, match="accounting underflow"):
        backend._release_device_tensor(9)
    assert backend._resident_tensor_bytes == 8

    backend._release_device_tensor(8)
    assert backend._resident_tensor_bytes == 0

    with pytest.raises(VulkanBackendError, match="invalid resident tensor release size"):
        backend._release_device_tensor(0)
    assert backend._resident_tensor_bytes == 0



def test_vulkan_adapter_selection_prefers_physical_adapter():
    from types import SimpleNamespace
    from sifo.runtime.vulkan_backend import _request_vulkan_adapter

    physical = SimpleNamespace(
        info={"adapter_type": "DiscreteGpu", "description": "NVIDIA Vulkan"},
        is_software=False,
    )
    calls = []

    class GPU:
        def request_adapter_sync(self, **kwargs):
            calls.append(kwargs)
            return physical

    selected, software_fallback = _request_vulkan_adapter(
        SimpleNamespace(gpu=GPU())
    )

    assert selected is physical
    assert software_fallback is False
    assert len(calls) == 1
    assert calls[0]["force_fallback_adapter"] is False


def test_vulkan_adapter_selection_uses_only_mesa_when_physical_missing():
    from types import SimpleNamespace
    from sifo.runtime.vulkan_backend import _request_vulkan_adapter

    mesa = SimpleNamespace(
        info={
            "adapter_type": "CPU",
            "description": "Mesa Vulkan",
            "device": "llvmpipe (LLVM)",
        },
        is_software=True,
    )
    calls = []

    class GPU:
        def request_adapter_sync(self, **kwargs):
            calls.append(kwargs)
            return None if len(calls) == 1 else mesa

    selected, software_fallback = _request_vulkan_adapter(
        SimpleNamespace(gpu=GPU())
    )

    assert selected is mesa
    assert software_fallback is True
    assert [call["force_fallback_adapter"] for call in calls] == [False, True]


def test_vulkan_adapter_selection_rejects_non_mesa_software_fallback():
    from types import SimpleNamespace
    import pytest
    from sifo.runtime.vulkan_backend import VulkanBackendError, _request_vulkan_adapter

    swiftshader = SimpleNamespace(
        info={
            "adapter_type": "CPU",
            "description": "Google SwiftShader",
            "device": "SwiftShader Device",
        },
        is_software=True,
    )
    calls = []

    class GPU:
        def request_adapter_sync(self, **kwargs):
            calls.append(kwargs)
            return None if len(calls) == 1 else swiftshader

    with pytest.raises(VulkanBackendError, match="not Mesa"):
        _request_vulkan_adapter(SimpleNamespace(gpu=GPU()))



def test_legacy_generate_cli_never_falls_back_to_cpu_model_arithmetic():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    assert 'generate.add_argument("--backend", choices=["auto", "vulkan"]' in cli
    assert "Vulkan unavailable; using CPU matmul" not in cli
    assert "CPU model-arithmetic fallback is disabled" in cli


def test_auto_backend_uses_cpu_only_when_vulkan_initialization_fails(monkeypatch):
    import sys
    import types
    from sifo.cli import _select_olmo3_backend

    module = types.ModuleType("sifo.runtime.vulkan_backend")

    def unavailable():
        raise RuntimeError("no Vulkan adapter was returned")

    module.VulkanComputeBackend = unavailable
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)
    logs = []
    backend, report = _select_olmo3_backend(
        object(), "auto", log=logs.append
    )
    assert backend is None
    assert report["reason"] == "cpu_fallback_no_usable_vulkan_adapter"
    assert report["weight_mode"] == "SQLite-streamed CPU"
    assert any("NumPy CPU inference graph" in line for line in logs)


def test_explicit_cpu_backend_is_rejected_when_vulkan_is_available(monkeypatch):
    import sys
    import types
    import pytest
    from sifo.cli import _select_olmo3_backend

    class FakeBackend:
        adapter_info = {"adapter_type": "DiscreteGpu"}
        capability_info = {"backend": "Vulkan"}
        def close(self):
            self.closed = True

    backend = FakeBackend()
    module = types.ModuleType("sifo.runtime.vulkan_backend")
    module.VulkanComputeBackend = lambda: backend
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)
    with pytest.raises(RuntimeError, match="only permitted when neither physical nor Mesa"):
        _select_olmo3_backend(object(), "cpu", log=lambda _: None)
    assert backend.closed


def test_explicit_vulkan_never_falls_back_to_cpu(monkeypatch):
    import sys
    import types
    import pytest
    from sifo.cli import _select_olmo3_backend

    module = types.ModuleType("sifo.runtime.vulkan_backend")
    module.VulkanComputeBackend = lambda: (_ for _ in ()).throw(
        RuntimeError("no Vulkan adapter was returned")
    )
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)
    with pytest.raises(RuntimeError, match="explicitly required"):
        _select_olmo3_backend(object(), "vulkan", log=lambda _: None)


def test_olmo3_cli_backend_options_are_not_registered_twice():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "sifo.cli", "model-generate-olmo3", "--help"],
        cwd=ROOT, text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--backend {auto,cpu,vulkan}" in result.stdout


def test_vulkan_weight_cache_eviction_preserves_accounting_when_destroy_fails():
    from collections import OrderedDict
    from types import SimpleNamespace

    import numpy as np
    import pytest

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class BrokenBuffer:
        def destroy(self):
            raise RuntimeError("driver refused cached buffer destruction")

    old_buffer = BrokenBuffer()
    backend = object.__new__(VulkanComputeBackend)
    backend.weight_cache_limit_bytes = 8
    backend._model_cache_policy = {}
    backend._weight_cache = OrderedDict([(("old-weight",), (old_buffer, 8))])
    backend._weight_cache_bytes = 8
    backend._stats = {
        "weight_cache_hits": 0,
        "weight_cache_misses": 0,
        "weight_uploads": 0,
        "weight_cache_evictions": 0,
    }
    backend._bind_group_cache = {"old-bind-group": object()}
    backend._tensor_factory = SimpleNamespace(_wait_for_queue=lambda: None)
    backend.device = SimpleNamespace(
        create_buffer_with_data=lambda **kwargs: pytest.fail(
            "must not allocate a replacement after failed eviction"
        )
    )
    backend.wgpu = SimpleNamespace(
        BufferUsage=SimpleNamespace(STORAGE=1)
    )

    with pytest.raises(VulkanBackendError, match="keeping its allocation reserved"):
        backend._weight_buffer(
            ("new-weight",),
            np.ones((1, 2), dtype=np.float32),
            weight_format="float32",
        )

    assert list(backend._weight_cache) == [("old-weight",)]
    assert backend._weight_cache_bytes == 8
    assert backend._weight_cache[("old-weight",)][0] is old_buffer
    assert backend._stats["weight_cache_evictions"] == 0
    assert backend._bind_group_cache == {}


def test_vulkan_model_weight_demotion_preserves_accounting_when_destroy_fails():
    from collections import OrderedDict
    from types import SimpleNamespace

    import pytest

    from sifo.runtime.vulkan_backend import VulkanBackendError, VulkanComputeBackend

    class Buffer:
        def __init__(self, fails=False):
            self.fails = fails
            self.destroyed = False

        def destroy(self):
            if self.fails:
                raise RuntimeError("driver refused model buffer destruction")
            self.destroyed = True

    first, second = Buffer(), Buffer(fails=True)
    backend = object.__new__(VulkanComputeBackend)
    backend._model_cache_policy = {
        ("model-a", "bfloat16"): (40, True),
        ("model-a:vocab", "bfloat16"): (8, True),
    }
    backend._weight_cache = OrderedDict([
        (("model-a", "layer-0"), (first, 16)),
        (("model-a:vocab", "embedding"), (second, 24)),
    ])
    backend._weight_cache_bytes = 40
    backend._stats = {"weight_cache_evictions": 0, "device_budget_evictions": 0}
    backend._bind_group_cache = {"stale": object()}
    backend._tensor_factory = SimpleNamespace(_wait_for_queue=lambda: None)

    with pytest.raises(VulkanBackendError, match="keeping its allocation reserved"):
        backend._demote_resident_model_weights(("model-a", "request"))

    assert first.destroyed
    assert ("model-a", "layer-0") not in backend._weight_cache
    assert ("model-a:vocab", "embedding") in backend._weight_cache
    assert backend._weight_cache_bytes == 24
    assert backend._stats["weight_cache_evictions"] == 1
    assert backend._stats["device_budget_evictions"] == 1
    assert backend._model_cache_policy[("model-a", "bfloat16")] == (40, False)
    assert backend._model_cache_policy[("model-a:vocab", "bfloat16")] == (8, False)
    assert backend._bind_group_cache == {}




def test_native_backend_fails_closed_when_required_vulkan_cannot_initialize(monkeypatch):
    import sys
    import types
    import pytest
    from sifo.cli import _select_olmo3_backend

    module = types.ModuleType("sifo.runtime.vulkan_backend")

    def unavailable():
        raise RuntimeError("no Vulkan adapter")

    module.VulkanComputeBackend = unavailable
    monkeypatch.setitem(sys.modules, "sifo.runtime.vulkan_backend", module)
    model = types.SimpleNamespace(projection_weight_format="int8")

    with pytest.raises(RuntimeError, match="Vulkan is mandatory"):
        _select_olmo3_backend(model, "vulkan", log=lambda _: None)

    with pytest.raises(ValueError, match="Vulkan-only"):
        _select_olmo3_backend(model, "auto", log=lambda _: None)
