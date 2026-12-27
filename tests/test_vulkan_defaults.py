from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_vulkan_is_the_default_native_backend():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    startup = (ROOT / "packaging/start.sh").read_text(encoding="utf-8")
    installer = (ROOT / "packaging/install.sh").read_text(encoding="utf-8")

    assert cli.count('default="vulkan"') == 3
    assert 'BACKEND="vulkan"' in startup
    assert 'SIFO_BACKEND || true' in startup
    assert '$ROOT[import,inference,vulkan,websearch]' in installer


def test_vulkan_default_does_not_silently_fall_back_to_cpu():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    assert 'if args.backend == "vulkan":' in cli
    assert "Vulkan backend requested but unavailable" in cli
    assert 'if args.backend == "auto":' not in cli


def test_legacy_gguf_gpu_layer_default_is_unchanged():
    cli = (ROOT / "src/sifo/cli.py").read_text(encoding="utf-8")
    assert 'model_serve_gguf.add_argument("--gpu-layers", default="auto")' in cli
