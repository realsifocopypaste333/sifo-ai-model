from types import SimpleNamespace

import pytest

from sifo.runtime import virtual_gguf


def test_vulkan_preflight_detects_available_vulkan_device(monkeypatch):
    monkeypatch.setattr(
        virtual_gguf.subprocess, "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0, stdout="Available devices:\\n  Vulkan0: AMD Radeon Graphics\\n",
            stderr="",
        ),
    )
    assert virtual_gguf._require_vulkan_device(
        "/usr/bin/llama-server", "--list-devices --model --port"
    ) == ["Vulkan0: AMD Radeon Graphics"]


def test_vulkan_preflight_rejects_cpu_only_build(monkeypatch):
    monkeypatch.setattr(
        virtual_gguf.subprocess, "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0, stdout="Available devices:\\n  CPU: x86_64\\n", stderr="",
        ),
    )
    with pytest.raises(virtual_gguf.VirtualGGUFError, match="no Vulkan device"):
        virtual_gguf._require_vulkan_device(
            "/usr/bin/llama-server", "--list-devices --model --port"
        )


def test_vulkan_preflight_rejects_unverifiable_build():
    with pytest.raises(virtual_gguf.VirtualGGUFError, match="lacks --list-devices"):
        virtual_gguf._require_vulkan_device("/usr/bin/llama-server", "--model --port")
