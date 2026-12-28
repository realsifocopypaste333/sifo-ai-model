from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_native_launcher_defaults_to_auto_backend():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    startup = (ROOT / "packaging/start.sh").read_text(encoding="utf-8")
    installer = (ROOT / "packaging/install.sh").read_text(encoding="utf-8")

    assert 'ollama_native_serve.add_argument("--backend", choices=("auto", "cpu", "vulkan"), default="auto")' in cli
    assert 'BACKEND="auto"' in startup
    assert 'SIFO_BACKEND || true' in startup
    assert 'START_TIMEOUT="${SIFO_START_TIMEOUT:-120}"' in startup
    assert '$ROOT[import,inference,vulkan,websearch,attachments]' in installer


def test_native_auto_backend_falls_back_to_cpu_only_when_requested():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    assert 'if args.backend == "vulkan":' in cli
    assert "Vulkan backend requested but unavailable" in cli
    assert 'if args.backend != "cpu":' in cli
    assert "Vulkan unavailable; using CPU reference backend" in cli


def test_legacy_gguf_gpu_layer_default_is_unchanged():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    assert 'model_serve_gguf.add_argument("--gpu-layers", default="auto")' in cli


def test_installer_probes_real_vulkan_adapter_without_installing_drivers():
    installer = (ROOT / "packaging/install.sh").read_text(encoding="utf-8")
    assert 'WGPU_BACKEND_TYPE=Vulkan' in installer
    assert 'power_preference="high-performance"' in installer
    assert 'SIFO_REQUIRE_VULKAN' in installer
    assert 'sudo apt install libvulkan1 mesa-vulkan-drivers vulkan-tools' in installer
    assert 'apt-get install' not in installer


def test_vulkan_backend_uses_persistent_weight_cache_and_batch_one_kernel():
    backend = (ROOT / "src/sifo/runtime/vulkan_backend.py").read_text(encoding="utf-8")
    assert 'power_preference="high-performance"' in backend
    assert "matmul_weighted" in backend
    assert "SIFO_VULKAN_WEIGHT_CACHE_MIB" in backend
    assert "weight_cache_evictions" in backend
    assert 'entry_point": "matvec"' in backend
    assert "queue.write_buffer" in backend
    assert "_ensure_scratch" in backend
