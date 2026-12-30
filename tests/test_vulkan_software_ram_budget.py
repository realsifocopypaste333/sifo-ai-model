"""Opt-in host-memory admission tests for Mesa software Vulkan."""

import sys
import types

import pytest


def _make_software_backend(monkeypatch):
    from sifo.runtime import adaptive
    from sifo.runtime import vulkan_backend as module
    from sifo.runtime.vulkan_backend import VulkanComputeBackend

    class Device:
        limits = {
            "max_buffer_size": 8 * 1024**3,
            "max_storage_buffer_binding_size": 1024 * 1024**2,
            "max_compute_workgroups_per_dimension": 65535,
        }
        queue = object()

        def destroy(self):
            pass

    class Adapter:
        info = {
            "adapter_type": "CPU",
            "description": "Mesa Vulkan",
            "device": "llvmpipe (LLVM)",
        }
        is_software = True

        def request_device_sync(self):
            return Device()

    adapter = Adapter()
    monkeypatch.setitem(
        sys.modules,
        "wgpu",
        types.SimpleNamespace(
            gpu=types.SimpleNamespace(
                request_adapter_sync=lambda **kwargs: adapter
            )
        ),
    )
    monkeypatch.setattr(module, "_probe_linux_vulkan_memory", lambda _info: None)
    monkeypatch.setattr(
        adaptive, "read_linux_ram",
        lambda: (16 * 1024**3, 8 * 1024**3),
    )
    monkeypatch.setattr(
        VulkanComputeBackend, "_create_pipeline",
        lambda self: (None, None, None, None),
    )
    return VulkanComputeBackend


def test_software_vulkan_keeps_conservative_ram_budget_by_default(monkeypatch):
    monkeypatch.delenv("SIFO_VULKAN_SOFTWARE_RAM_BUDGET_MIB", raising=False)
    monkeypatch.delenv("SIFO_VULKAN_WEIGHT_CACHE_MIB", raising=False)
    backend_type = _make_software_backend(monkeypatch)

    backend = backend_type()
    assert backend.device_memory_budget_bytes == 512 * 1024**2
    assert backend.memory_budget_source == "linux-host-ram-staging-budget"


def test_software_vulkan_opt_in_ram_budget_is_bounded_by_memavailable(monkeypatch):
    monkeypatch.setenv("SIFO_VULKAN_ALLOW_SOFTWARE", "1")
    monkeypatch.setenv("SIFO_VULKAN_SOFTWARE_RAM_BUDGET_MIB", "4096")
    monkeypatch.delenv("SIFO_VULKAN_WEIGHT_CACHE_MIB", raising=False)
    backend_type = _make_software_backend(monkeypatch)

    backend = backend_type()
    assert backend.device_memory_budget_bytes == 4096 * 1024**2
    assert backend.memory_budget_source == "linux-host-ram-software-cache-budget"
    assert backend.weight_cache_limit_bytes > 2500 * 1024**2
    assert backend.weight_cache_limit_bytes <= int(
        backend.device_allocation_limit_bytes * 0.75
    )


def test_software_vulkan_opt_in_budget_never_exceeds_memavailable_cap(monkeypatch):
    from sifo.runtime import adaptive

    monkeypatch.setenv("SIFO_VULKAN_ALLOW_SOFTWARE", "1")
    monkeypatch.setenv("SIFO_VULKAN_SOFTWARE_RAM_BUDGET_MIB", "8192")
    monkeypatch.delenv("SIFO_VULKAN_WEIGHT_CACHE_MIB", raising=False)
    backend_type = _make_software_backend(monkeypatch)
    monkeypatch.setattr(
        adaptive, "read_linux_ram",
        lambda: (16 * 1024**3, 4 * 1024**3),
    )

    backend = backend_type()
    assert backend.device_memory_budget_bytes == 3 * 1024**3
