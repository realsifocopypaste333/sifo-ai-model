from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


_SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "acceptance"
    / "olmo3_full_checkpoint_software_vulkan.py"
)
_SPEC = importlib.util.spec_from_file_location("p6_software_acceptance", _SCRIPT)
assert _SPEC is not None and _SPEC.loader is not None
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)


def test_p6_accepts_mesa_llvmpipe_vulkan_adapter() -> None:
    _MODULE._validate_software_adapter(
        {
            "adapter_type": "CPU",
            "backend_type": "Vulkan",
            "description": "Mesa 26.2.4 (LLVM 22.1.2)",
            "device": "llvmpipe (LLVM 22.1.2, 256 bits)",
            "vendor": "llvmpipe",
        }
    )


def test_p6_accepts_mesa_lavapipe_vulkan_adapter() -> None:
    _MODULE._validate_software_adapter(
        {
            "adapter_type": "CPU",
            "backend_type": "Vulkan",
            "description": "Mesa lavapipe",
            "device": "llvmpipe",
            "vendor": "Mesa",
        }
    )


@pytest.mark.parametrize(
    "adapter, message",
    [
        (
            {"adapter_type": "CPU", "backend_type": "OpenGL", "description": "Mesa llvmpipe"},
            "Vulkan backend",
        ),
        (
            {"adapter_type": "DiscreteGpu", "backend_type": "Vulkan", "description": "Mesa"},
            "software Vulkan adapter",
        ),
        (
            {
                "adapter_type": "CPU",
                "backend_type": "Vulkan",
                "description": "SwiftShader",
                "device": "SwiftShader Device",
            },
            "Mesa Lavapipe/llvmpipe",
        ),
    ],
)
def test_p6_rejects_non_mesa_or_non_software_vulkan(
    adapter: dict[str, str], message: str
) -> None:
    with pytest.raises(RuntimeError, match=message):
        _MODULE._validate_software_adapter(adapter)
