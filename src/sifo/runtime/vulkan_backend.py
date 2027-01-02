"""Vulkan compute backend for SIFO.

Model weights are sourced from SQLite and streamed through bounded host-RAM
tiles. Compatibility NumPy entry points coexist with a DeviceTensor path:
GPU buffers bind directly to subsequent dispatches until explicit readback.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# This backend explicitly means Vulkan; set wgpu selection before importing it.
os.environ["WGPU_BACKEND_TYPE"] = "Vulkan"

from collections import OrderedDict
from contextlib import ExitStack, contextmanager
from statistics import median
from threading import RLock
from time import perf_counter
from typing import Any, Iterable

import numpy as np

from sifo.runtime.device_tensor import DeviceTensor, DeviceTensorError, DeviceTensorFactory


_MIB = 1024 * 1024
_GIB = 1024 * _MIB
_MAX_UMA_DEVICE_BUDGET_BYTES = 2 * _GIB
_DEVICE_RUNTIME_RESERVE_BYTES = 128 * _MIB


def _device_id(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    if value is None:
        return None
    try:
        return int(str(value).strip(), 0)
    except ValueError:
        normalized = str(value).strip().casefold()
        named_vendors = {
            "nvidia": 0x10DE,
            "amd": 0x1002,
            "advanced micro devices": 0x1002,
            "intel": 0x8086,
        }
        for name, vendor_id in named_vendors.items():
            if normalized == name or normalized.startswith(name + " "):
                return vendor_id
        return None


def _adapter_vendor_id(adapter_info: dict[str, Any]) -> int | None:
    """Read the PCI vendor ID exposed by wgpu-py, with text compatibility."""
    explicit_id = _device_id(adapter_info.get("vendor_id"))
    if explicit_id is not None:
        return explicit_id
    return _device_id(adapter_info.get("vendor"))


def _adapter_device_id(adapter_info: dict[str, Any]) -> int | None:
    """Read wgpu-py's numeric PCI device_id, not its human-readable device name."""
    explicit_id = _device_id(adapter_info.get("device_id"))
    if explicit_id is not None:
        return explicit_id
    # Older wgpu-py builds may expose a numeric value in device. Only accept it
    # when it parses as an ID; device names remain non-identifying.
    return _device_id(adapter_info.get("device"))


def _probe_linux_vulkan_memory(adapter_info: dict[str, Any]):
    """Return (total, currently-free, source) only when the adapter can be matched safely.

    wgpu does not expose VK_EXT_memory_budget. On Linux, use a unique DRM
    device's VRAM counters, or nvidia-smi for a single/matched NVIDIA adapter.
    UMA adapters use MemAvailable with a deliberately small shared-memory cap.
    Unknown or ambiguous devices are rejected; auto mode may choose CPU, while
    forced Vulkan reports the admission failure instead of silently switching.
    """
    if not sys.platform.startswith("linux"):
        return None
    vendor = _adapter_vendor_id(adapter_info)
    device_id = _adapter_device_id(adapter_info)
    adapter_type = str(adapter_info.get("adapter_type", "unknown")).lower()
    normalized_type = adapter_type.replace(" ", "").replace("_", "").replace("-", "")

    drm_devices = []
    for device_path in Path("/sys/class/drm").glob("card[0-9]*/device"):
        try:
            raw_vendor = (device_path / "vendor").read_text(encoding="ascii").strip()
            raw_device = (device_path / "device").read_text(encoding="ascii").strip()
            drm_vendor = _device_id(raw_vendor)
            drm_device = _device_id(raw_device)
            total_path = device_path / "mem_info_vram_total"
            used_path = device_path / "mem_info_vram_used"
            if drm_vendor != vendor or not total_path.is_file() or not used_path.is_file():
                continue
            total = int(total_path.read_text(encoding="ascii").strip())
            used = int(used_path.read_text(encoding="ascii").strip())
            if total > 0 and 0 <= used <= total:
                drm_devices.append((drm_device, total, total - used, str(device_path)))
        except (OSError, ValueError):
            continue

    # Match the exact adapter when wgpu exposes a PCI/device ID. A
    # vendor-only match is unsafe: systems can contain an integrated and a
    # discrete GPU from the same vendor, and the sole DRM node exposing VRAM
    # counters is not necessarily the adapter selected by wgpu.
    if device_id is not None:
        matched = [item for item in drm_devices if item[0] == device_id]
        if len(matched) == 1:
            _, total, available, source = matched[0]
            return total, available, "drm:" + source
        # Missing or ambiguous exact matches must not borrow another device's
        # memory budget. Continue only to a separately exact NVIDIA match or
        # fail closed below.
    elif len(drm_devices) == 1:
        _, total, available, source = drm_devices[0]
        return total, available, "drm:" + source

    # nvidia-smi has a live free-memory counter on proprietary NVIDIA drivers.
    if vendor == 0x10DE:
        try:
            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,memory.total,memory.used",
                    "--format=csv,noheader,nounits",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=2.0,
            )
            rows = []
            for line in result.stdout.splitlines():
                fields = [field.strip() for field in line.split(",")]
                if len(fields) != 3:
                    continue
                try:
                    total_mib, used_mib = int(fields[1]), int(fields[2])
                except ValueError:
                    continue
                if total_mib > 0 and 0 <= used_mib <= total_mib:
                    rows.append((fields[0], total_mib * _MIB, (total_mib - used_mib) * _MIB))
            description = str(
                adapter_info.get("description") or adapter_info.get("name") or ""
            ).casefold()
            matched = [row for row in rows if description and row[0].casefold() in description]
            selected = matched if len(matched) == 1 else rows if len(rows) == 1 else []
            if len(selected) == 1:
                name, total, available = selected[0]
                return total, available, "nvidia-smi:" + name
        except (OSError, subprocess.SubprocessError):
            pass

    # Integrated GPUs share system RAM. Limit them to a conservative fraction
    # of MemAvailable rather than treating nominal system RAM as dedicated VRAM.
    if normalized_type == "integratedgpu":
        try:
            from sifo.runtime.adaptive import read_linux_ram
            total_ram, available_ram = read_linux_ram()
        except Exception:
            total_ram, available_ram = 0, 0
        if total_ram > 0 and available_ram > 0:
            return total_ram, min(available_ram, total_ram), "linux-memavailable-uma"
    return None


def _is_mesa_software_adapter(adapter: Any) -> bool:
    """Identify Mesa's Vulkan CPU adapter; reject generic software renderers."""
    info = dict(getattr(adapter, "info", {}) or {})
    adapter_type = str(info.get("adapter_type", "")).strip().lower()
    identity = " ".join(
        str(info.get(key, "")) for key in ("description", "device", "vendor", "name")
    ).casefold()
    normalized_type = adapter_type.replace(" ", "").replace("_", "").replace("-", "")
    return (
        normalized_type in {"cpu", "software"}
        and "mesa" in identity
        and any(driver in identity for driver in ("lavapipe", "llvmpipe"))
    )


def _request_vulkan_adapter(
    wgpu: Any, *, force_fallback_adapter: bool = False
) -> tuple[Any, bool]:
    """Select physical Vulkan first, then Mesa Lavapipe as the only software fallback.

    The boolean result is true only when the normal physical-first selection
    explicitly fell through to Mesa software Vulkan. Forced fallback remains
    an opt-in qualification path and does not alter production policy.
    """
    if force_fallback_adapter:
        adapter = wgpu.gpu.request_adapter_sync(
            power_preference="low-power", force_fallback_adapter=True,
        )
        if adapter is None:
            raise VulkanBackendError("no Vulkan fallback adapter was returned")
        return adapter, False

    preferred = wgpu.gpu.request_adapter_sync(
        power_preference="high-performance", force_fallback_adapter=False,
    )
    if preferred is not None:
        _, software, _ = _adapter_memory_profile(preferred)
        if not software:
            return preferred, False
        if _is_mesa_software_adapter(preferred):
            return preferred, True

    fallback = wgpu.gpu.request_adapter_sync(
        power_preference="low-power", force_fallback_adapter=True,
    )
    if fallback is not None and _is_mesa_software_adapter(fallback):
        return fallback, True

    if preferred is not None or fallback is not None:
        raise VulkanBackendError(
            "no physical Vulkan compute GPU is available and the software fallback "
            "is not Mesa Lavapipe/llvmpipe"
        )
    raise VulkanBackendError("no Vulkan adapter was returned")


class VulkanBackendError(RuntimeError):
    """Vulkan adapter/device/dispatch failure."""


def _env_mib(name: str, default: int, *, allow_zero: bool = False) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise VulkanBackendError(f"{name} must be an integer number of MiB") from exc
    minimum = 0 if allow_zero else 1
    if value < minimum:
        raise VulkanBackendError(f"{name} must be >= {minimum}")
    return value


def _round_capacity(size: int) -> int:
    """Grow reusable buffers geometrically while retaining four-byte alignment."""
    required = max(4, (int(size) + 3) & ~3)
    return 1 << (required - 1).bit_length()


def _quantize_bf16_per_output_channel(values: np.ndarray) -> np.ndarray:
    """Pack a [K,N] BF16 matrix as signed INT8 plus one FP32 scale per output."""
    source = np.asarray(values)
    if source.ndim != 2 or source.dtype != np.uint16:
        raise ValueError("INT8 Vulkan quantization expects a two-dimensional BF16 matrix")
    weights = (source.astype(np.uint32, copy=False) << 16).view(np.float32)
    if not np.isfinite(weights).all():
        raise ValueError("INT8 Vulkan weights must contain only finite values")
    maxima = np.max(np.abs(weights), axis=0)
    scales = np.where(maxima > 0.0, maxima / 127.0, 1.0).astype(np.float32)
    quantized = np.clip(np.rint(weights / scales[None, :]), -127, 127).astype(np.int8)
    raw = np.ascontiguousarray(quantized).view(np.uint8).reshape(-1)
    padding = (-raw.size) % 4
    if padding:
        raw = np.pad(raw, (0, padding), mode="constant")
    packed_weights = raw.view(np.uint32)
    packed_scales = np.ascontiguousarray(scales, dtype=np.float32).view(np.uint32)
    return np.concatenate((packed_weights, packed_scales))


def _adapter_memory_profile(adapter: Any) -> tuple[str, bool, int]:
    """Return normalized adapter type, software flag, and legacy cache hint."""
    info = dict(adapter.info)
    adapter_type = str(info.get("adapter_type", "unknown"))
    normalized = (
        adapter_type.lower()
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
    )
    software = bool(getattr(adapter, "is_software", False)) or (
        normalized in {"cpu", "software"}
    )
    default_cache_mib = (
        0 if software
        else 384 if normalized == "integratedgpu"
        else 1280
    )
    return adapter_type, software, default_cache_mib


class VulkanComputeBackend:
    """Synchronous Vulkan compute backend with bounded working-set allocations.

    SQLite/host RAM hold the full model. Only active tiles and reusable scratch
    buffers need device memory; no minimum dedicated-VRAM capacity is required.
    When free device memory cannot be queried, a conservative host-RAM staging
    budget is used and Vulkan allocation errors remain authoritative.
    """

    def __init__(
        self,
        *,
        force_fallback_adapter: bool = False,
        weight_cache_bytes: int | None = None,
        max_binding_bytes: int | None = None,
        allow_software_adapter: bool | None = None,
        available_device_memory_bytes: int | None = None,
    ):
        try:
            import wgpu
        except ImportError as exc:
            raise VulkanBackendError(
                "Vulkan backend requires the optional 'wgpu' package; install sifo-ai-model[vulkan]"
            ) from exc

        self.wgpu = wgpu
        self._lock = RLock()
        try:
            self.adapter, automatic_mesa_fallback = _request_vulkan_adapter(
                wgpu, force_fallback_adapter=force_fallback_adapter,
            )
            self.software_fallback_selected = automatic_mesa_fallback
            self.device = self.adapter.request_device_sync()
            self.queue = self.device.queue
            self.adapter_info = dict(self.adapter.info)
            self.device_limits = dict(getattr(self.device, "limits", {}) or {})
            self._max_buffer_size = int(
                self.device_limits.get("max_buffer_size", 256 * _MIB)
            )
            self._max_storage_binding = int(
                self.device_limits.get("max_storage_buffer_binding_size", 128 * _MIB)
            )
            configured_binding = (
                int(max_binding_bytes)
                if max_binding_bytes is not None
                else _env_mib("SIFO_VULKAN_MAX_BINDING_MIB", 128) * _MIB
            )
            self._configured_binding_bytes = min(
                configured_binding, self._max_buffer_size, self._max_storage_binding
            )
            self.safe_binding_bytes = self._configured_binding_bytes
            if self.safe_binding_bytes < 4:
                raise VulkanBackendError("Vulkan storage-buffer limit is too small for FP32")
            self._max_workgroups = int(
                self.device_limits.get("max_compute_workgroups_per_dimension", 65535)
            )
            if self._max_workgroups < 1:
                raise VulkanBackendError(
                    "Vulkan device reports an invalid compute workgroup dispatch limit"
                )
            adapter_type, software_adapter, _ = _adapter_memory_profile(self.adapter)
            if allow_software_adapter is None:
                explicit_software_opt_in = os.environ.get(
                    "SIFO_VULKAN_ALLOW_SOFTWARE", "0"
                ).strip().lower() in {"1", "true", "yes"}
                allow_software_adapter = (
                    automatic_mesa_fallback or explicit_software_opt_in
                )
            if software_adapter and not allow_software_adapter:
                raise VulkanBackendError(
                    "wgpu selected a software/CPU Vulkan adapter; refusing to use it "
                    "as a GPU accelerator. Set SIFO_VULKAN_ALLOW_SOFTWARE=1 only for debugging."
                )
            memory_profile = (
                (
                    int(available_device_memory_bytes),
                    int(available_device_memory_bytes),
                    "explicit-test-or-embedding-budget",
                )
                if available_device_memory_bytes is not None
                else _probe_linux_vulkan_memory(self.adapter_info)
            )
            if memory_profile is None:
                # Vulkan compute does not require the entire model to fit in VRAM.
                # When the driver exposes no portable free-VRAM counter, use a
                # conservative host-RAM staging budget and let real Vulkan buffer
                # allocations decide whether the active working set fits.
                try:
                    from sifo.runtime.adaptive import read_linux_ram
                    total_ram, available_ram = read_linux_ram()
                except Exception:
                    total_ram, available_ram = 0, 0
                if total_ram <= 0 or available_ram <= 0:
                    raise VulkanBackendError(
                        "cannot establish a safe RAM staging budget for Vulkan"
                    )
                # Mesa Lavapipe/llvmpipe stores Vulkan allocations in host RAM.
                # Keep the conservative 512 MiB default unchanged. An explicit
                # opt-in budget allows controlled experiments with a resident
                # projection working set, while reserving at least 25% of
                # MemAvailable for the OS and unrelated processes.
                software_budget_setting = os.environ.get(
                    "SIFO_VULKAN_SOFTWARE_RAM_BUDGET_MIB", ""
                ).strip()
                if software_adapter and software_budget_setting:
                    requested_software_budget = (
                        _env_mib("SIFO_VULKAN_SOFTWARE_RAM_BUDGET_MIB", 512) * _MIB
                    )
                    safe_available_budget = available_ram * 3 // 4
                    host_budget = min(requested_software_budget, safe_available_budget)
                    memory_source = "linux-host-ram-software-cache-budget"
                else:
                    host_budget = min(512 * _MIB, max(64 * _MIB, available_ram // 8))
                    memory_source = "linux-host-ram-staging-budget"
                memory_profile = (
                    int(host_budget),
                    int(host_budget),
                    memory_source,
                )
            self.device_memory_total_bytes, self.device_memory_available_bytes, memory_source = memory_profile
            if self.device_memory_total_bytes <= 0:
                raise VulkanBackendError("Vulkan adapter reports an invalid total device-memory size")
            if not 0 <= self.device_memory_available_bytes <= self.device_memory_total_bytes:
                raise VulkanBackendError(
                    "Vulkan adapter reports an inconsistent memory profile: "
                    f"{self.device_memory_available_bytes} bytes available of "
                    f"{self.device_memory_total_bytes} total"
                )
            normalized_adapter_type = (
                adapter_type.lower().replace(" ", "").replace("_", "").replace("-", "")
            )
            # Do not impose a minimum dedicated-VRAM size. Model weights and
            # KV state are streamed/staged from host RAM; Vulkan only needs enough
            # device memory for the active dispatch working set. Actual buffer
            # allocation failures remain authoritative and are reported as Vulkan
            # errors rather than silently falling back to CPU.
            self.minimum_vram_bytes = 0
            if self.device_memory_available_bytes <= 0:
                raise VulkanBackendError(
                    "Vulkan adapter has no currently free device memory; "
                    "close GPU workloads and retry"
                )
            # Dedicated-GPU allocations are capped by the LIVE free-VRAM
            # snapshot, never by nominal/total VRAM. Memory used by the
            # desktop, driver, and other processes is therefore unavailable
            # to SIFO. UMA keeps its separate shared-memory policy.
            if normalized_adapter_type == "integratedgpu":
                self.device_memory_budget_bytes = min(
                    _MAX_UMA_DEVICE_BUDGET_BYTES,
                    int(self.device_memory_available_bytes * 0.50),
                )
                self.device_memory_reserve_bytes = min(
                    _DEVICE_RUNTIME_RESERVE_BYTES,
                    max(16 * _MIB, int(self.device_memory_budget_bytes * 0.15)),
                )
            else:
                self.device_memory_budget_bytes = int(self.device_memory_available_bytes)
                self.device_memory_reserve_bytes = min(
                    _DEVICE_RUNTIME_RESERVE_BYTES,
                    max(32 * _MIB, int(self.device_memory_budget_bytes * 0.05)),
                )
            self.device_allocation_limit_bytes = (
                self.device_memory_budget_bytes - self.device_memory_reserve_bytes
            )
            if self.device_allocation_limit_bytes < 32 * _MIB:
                adapter_label = (
                    self.adapter_info.get("device")
                    or self.adapter_info.get("description")
                    or self.adapter_info.get("name")
                    or "unknown adapter"
                )
                raise VulkanBackendError(
                    "Vulkan currently free-memory budget is too small for a safe compute "
                    "working set (less than 32 MiB after reserve); "
                    f"adapter={adapter_label!r}, type={adapter_type!r}, "
                    f"memory_source={memory_source!r}, "
                    f"free={self.device_memory_available_bytes / _MIB:.1f} MiB, "
                    f"reserve={self.device_memory_reserve_bytes / _MIB:.1f} MiB, "
                    f"usable={self.device_allocation_limit_bytes / _MIB:.1f} MiB. "
                    "Verify that wgpu selected the intended GPU and close active GPU workloads."
                )
            # Limit each upload/dispatch binding relative to actual free VRAM.
            # Three large bindings (input, active weight, output) coexist in the
            # projection kernel, so this prevents a single tile from consuming
            # the whole budget on low-free-memory GPUs.
            dynamic_binding_ceiling = max(
                4 * _MIB, self.device_allocation_limit_bytes // 16
            )
            self.safe_binding_bytes = min(
                self._configured_binding_bytes,
                dynamic_binding_ceiling,
                self._max_buffer_size,
                self._max_storage_binding,
            )
            if self.safe_binding_bytes < 4:
                raise VulkanBackendError(
                    "Vulkan device storage-buffer limit is too small for FP32"
                )
            default_cache_mib = int(
                (self.device_allocation_limit_bytes * 0.75) // _MIB
            )
            requested_cache_bytes = (
                int(weight_cache_bytes)
                if weight_cache_bytes is not None
                else _env_mib(
                    "SIFO_VULKAN_WEIGHT_CACHE_MIB",
                    default_cache_mib,
                    allow_zero=True,
                ) * _MIB
            )
            if requested_cache_bytes < 0:
                raise VulkanBackendError("weight_cache_bytes cannot be negative")
            # Reserve 25% of the safe free-VRAM budget for scratch buffers,
            # staging, and transient compute allocations. Up to 75% is available
            # for persistent model weights; larger models use bounded GPU tiles.
            self.weight_cache_fraction = 0.75
            self.weight_cache_limit_bytes = min(
                requested_cache_bytes,
                int(self.device_allocation_limit_bytes * self.weight_cache_fraction),
            )
            self.memory_budget_source = memory_source
            self._weight_cache: OrderedDict[tuple[Any, ...], tuple[Any, int]] = OrderedDict()
            self._weight_cache_bytes = 0
            self._model_cache_policy: dict[Any, tuple[int | None, bool]] = {}
            self._scratch_buffers: dict[str, tuple[Any, int]] = {}
            self._bind_group_cache: OrderedDict[tuple[Any, ...], Any] = OrderedDict()
            self._bind_group_cache_limit = 256
            self._closed = False
            self._close_lock = RLock()
            self._close_complete = False
            self._factory_closed = False
            self._stats = {
                "weight_cache_hits": 0,
                "weight_cache_misses": 0,
                "weight_cache_evictions": 0,
                "model_cache_admissions": 0,
                "model_cache_bypasses": 0,
                "weight_uploads": 0,
                "scratch_buffer_creations": 0,
                "bind_group_hits": 0,
                "bind_group_misses": 0,
                "dispatches": 0,
                "readback_bytes": 0,
                "upload_calls": 0,
                "upload_bytes": 0,
                "readback_calls": 0,
                "parameter_upload_bytes": 0,
                "device_budget_evictions": 0,
                "model_cache_runtime_fallbacks": 0,
                "operator_dispatches": 0,
                "operator_rms_norm_dispatches": 0,
                "operator_silu_dispatches": 0,
                "operator_binary_dispatches": 0,
                "operator_rope_dispatches": 0,
                "operator_attention_dispatches": 0,
                "operator_attention_device_dispatches": 0,
                "operator_sample_dispatches": 0,
                "matmul_device_dispatches": 0,
                "device_tensor_dispatches": 0,
                "device_tensor_input_bytes": 0,
                "device_tensor_output_bytes": 0,
                "peak_device_buffer_bytes": 0,
                "peak_host_staging_bytes": 0,
                "host_staging_samples": 0,
                "host_kv_bytes": 0,
                "peak_host_kv_bytes": 0,
            }
            self._telemetry_phase = "unspecified"
            self._pipeline = self._create_pipeline()
            self._operator_pipelines = None
            self._resident_tensor_bytes = 0
            self._tensor_factory = DeviceTensorFactory(
                self.device, self.queue, self.wgpu,
                on_allocate=self._reserve_device_tensor,
                on_release=self._release_device_tensor,
            )
        except VulkanBackendError:
            device = getattr(self, "device", None)
            if device is not None:
                try:
                    device.destroy()
                except Exception:
                    pass
            raise
        except Exception as exc:
            device = getattr(self, "device", None)
            if device is not None:
                try:
                    device.destroy()
                except Exception:
                    pass
            raise VulkanBackendError(f"Vulkan initialization failed: {exc}") from exc

        self.capability_info = {
            "backend": "Vulkan",
            "adapter_type": adapter_type,
            "safe_storage_binding_bytes": self.safe_binding_bytes,
            "max_buffer_size": self._max_buffer_size,
            "max_compute_workgroups_per_dimension": self._max_workgroups,
            "weight_cache_limit_bytes": self.weight_cache_limit_bytes,
            "device_memory_total_bytes": self.device_memory_total_bytes,
            "device_memory_available_bytes_at_start": self.device_memory_available_bytes,
            "device_memory_budget_bytes": self.device_memory_budget_bytes,
            "device_memory_reserve_bytes": self.device_memory_reserve_bytes,
            "device_allocation_limit_bytes": self.device_allocation_limit_bytes,
            "minimum_vram_bytes": self.minimum_vram_bytes,
            "weight_cache_fraction": self.weight_cache_fraction,
            "memory_budget_source": self.memory_budget_source,
            "software_adapter": software_adapter,
        }

    @contextmanager
    def _hold_device_tensor_lifetimes(self, tensors):
        """Lease input allocations until their GPU command has been submitted."""
        ordered = tuple(sorted(tensors, key=id))
        with ExitStack() as stack:
            for tensor in ordered:
                if not isinstance(tensor, DeviceTensor):
                    raise TypeError("Vulkan device inputs must be DeviceTensor instances")
                stack.enter_context(tensor._lifecycle_lock)
            for tensor in ordered:
                tensor.require_device(self.device)
            yield

    def _create_pipeline(self):
        wgpu = self.wgpu
        module = self.device.create_shader_module(code=_MATMUL_WGSL)
        layout = self.device.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": wgpu.ShaderStage.COMPUTE,
             "buffer": {"type": "read-only-storage"}},
            {"binding": 1, "visibility": wgpu.ShaderStage.COMPUTE,
             "buffer": {"type": "read-only-storage"}},
            {"binding": 2, "visibility": wgpu.ShaderStage.COMPUTE,
             "buffer": {"type": "storage"}},
            {"binding": 3, "visibility": wgpu.ShaderStage.COMPUTE,
             "buffer": {"type": "uniform"}},
        ])
        pipeline_layout = self.device.create_pipeline_layout(bind_group_layouts=[layout])
        matrix_pipeline = self.device.create_compute_pipeline(
            layout=pipeline_layout,
            compute={"module": module, "entry_point": "main"},
        )
        # Batch-1 decode uses a workgroup reduction across the input width;
        # this avoids a long serial K-loop in every output-neuron invocation.
        vector_pipeline = self.device.create_compute_pipeline(
            layout=pipeline_layout,
            compute={"module": module, "entry_point": "matvec"},
        )
        return layout, pipeline_layout, matrix_pipeline, vector_pipeline


    def _ensure_operator_pipelines(self) -> None:
        """Compile the Vulkan compute kernels for non-projection OLMo operators."""
        if self._operator_pipelines is not None:
            return
        wgpu = self.wgpu
        kernels = {
            "rms_norm": (_RMS_NORM_WGSL, 4, "main"),
            "silu": (_SILU_WGSL, 3, "main"),
            "binary": (_BINARY_WGSL, 4, "main"),
            "rope": (_ROPE_WGSL, 6, "main"),
            "attention": (_ATTENTION_WGSL, 5, "main"),
            "attention_device": (_ATTENTION_WGSL, 5, "main"),
            "sample": (_SAMPLE_WGSL, 4, "main"),
        }
        compiled = {}
        try:
            for name, (source, binding_count, entry_point) in kernels.items():
                module = self.device.create_shader_module(code=source)
                entries = []
                output_bindings = {
                    "rms_norm": {2},
                    "silu": {1},
                    "binary": {2},
                    "rope": {3, 4},
                    "attention": {3},
                    "attention_device": {3},
                    "sample": {2},
                }[name]
                for index in range(binding_count):
                    is_uniform = index == binding_count - 1
                    buffer_type = (
                        "uniform" if is_uniform else
                        "storage" if index in output_bindings else
                        "read-only-storage"
                    )
                    entries.append({
                        "binding": index,
                        "visibility": wgpu.ShaderStage.COMPUTE,
                        "buffer": {"type": buffer_type},
                    })
                layout = self.device.create_bind_group_layout(entries=entries)
                pipeline_layout = self.device.create_pipeline_layout(
                    bind_group_layouts=[layout]
                )
                pipeline = self.device.create_compute_pipeline(
                    layout=pipeline_layout,
                    compute={"module": module, "entry_point": entry_point},
                )
                compiled[name] = (layout, pipeline)
        except Exception as exc:
            raise VulkanBackendError(
                f"Vulkan OLMo operator shader initialization failed: {exc}"
            ) from exc
        self._operator_pipelines = compiled

    def _demote_all_resident_weights(self) -> None:
        """Free persistent model weight buffers when operator scratch needs room."""
        for policy_key, (size, _admitted) in tuple(self._model_cache_policy.items()):
            self._model_cache_policy[policy_key] = (size, False)
        # Invalidate bind groups before any buffer is destroyed. If a later
        # destroy fails, no cached bind group may retain an earlier dead buffer.
        self._bind_group_cache.clear()
        if self._weight_cache:
            self._tensor_factory._wait_for_queue()
        for key, (buffer, size) in tuple(self._weight_cache.items()):
            try:
                buffer.destroy()
            except Exception as exc:
                raise VulkanBackendError(
                    f"Vulkan could not destroy cached weight buffer {key!r}; "
                    "keeping its allocation reserved"
                ) from exc
            self._weight_cache.pop(key, None)
            self._weight_cache_bytes -= int(size)
            self._stats["weight_cache_evictions"] += 1
            self._stats["device_budget_evictions"] += 1
        self._bind_group_cache.clear()

    def set_telemetry_phase(self, phase: str) -> None:
        """Label subsequent transfer counters with a caller-defined phase."""
        value = str(phase).strip().lower().replace("-", "_")
        if not value or not value.replace("_", "").isalnum():
            raise ValueError("telemetry phase must contain only letters, digits, and underscores")
        with self._lock:
            self._telemetry_phase = value

    def _record_transfer(self, operator: str, direction: str, nbytes: int) -> None:
        """Record tensor payload movement without retaining tensor contents."""
        if direction not in {"upload", "readback"}:
            raise ValueError("transfer direction must be upload or readback")
        size = int(nbytes)
        if size < 0:
            raise ValueError("transfer byte count cannot be negative")
        phase = getattr(self, "_telemetry_phase", "unspecified")
        safe_operator = str(operator).strip().lower().replace("-", "_")
        if not safe_operator or not safe_operator.replace("_", "").isalnum():
            safe_operator = "other"
        self._stats[f"{direction}_calls"] += 1
        self._stats[f"{direction}_bytes"] = self._stats.get(f"{direction}_bytes", 0) + size
        self._stats[f"transfer_{phase}_{safe_operator}_{direction}_calls"] = (
            self._stats.get(f"transfer_{phase}_{safe_operator}_{direction}_calls", 0) + 1
        )
        self._stats[f"transfer_{phase}_{safe_operator}_{direction}_bytes"] = (
            self._stats.get(f"transfer_{phase}_{safe_operator}_{direction}_bytes", 0) + size
        )

    def _record_timing(self, operator: str, started: float) -> None:
        """Record wall time for a synchronous operator boundary in microseconds."""
        phase = getattr(self, "_telemetry_phase", "unspecified")
        safe_operator = str(operator).strip().lower().replace("-", "_")
        if not safe_operator or not safe_operator.replace("_", "").isalnum():
            safe_operator = "other"
        elapsed_us = max(0, int((perf_counter() - started) * 1_000_000))
        calls_key = f"operator_{phase}_{safe_operator}_latency_calls"
        time_key = f"operator_{phase}_{safe_operator}_latency_us"
        self._stats[calls_key] = self._stats.get(calls_key, 0) + 1
        self._stats[time_key] = self._stats.get(time_key, 0) + elapsed_us

    def _record_queue_wait(self, operator: str, started: float) -> None:
        """Record blocking host wait time at synchronous readback boundaries."""
        phase = getattr(self, "_telemetry_phase", "unspecified")
        safe_operator = str(operator).strip().lower().replace("-", "_")
        if not safe_operator or not safe_operator.replace("_", "").isalnum():
            safe_operator = "other"
        elapsed_us = max(0, int((perf_counter() - started) * 1_000_000))
        calls_key = f"queue_wait_{phase}_{safe_operator}_calls"
        time_key = f"queue_wait_{phase}_{safe_operator}_us"
        self._stats[calls_key] = self._stats.get(calls_key, 0) + 1
        self._stats[time_key] = self._stats.get(time_key, 0) + elapsed_us

    def _dispatch_operator(
        self,
        name: str,
        inputs: tuple[np.ndarray, ...],
        params: np.ndarray,
        output_shapes: tuple[tuple[int, ...], ...],
        workgroups: int,
    ) -> tuple[np.ndarray, ...]:
        """Upload operator inputs, dispatch Vulkan compute, and read bounded outputs."""
        operator_started = perf_counter()
        with self._lock:
            if self._closed:
                raise VulkanBackendError("Vulkan backend is closed")
            if int(workgroups) < 1 or int(workgroups) > self._max_workgroups:
                raise VulkanBackendError(
                    f"Vulkan {name} dispatch requests {workgroups} workgroups; "
                    f"device limit is {self._max_workgroups}"
                )
            self._ensure_operator_pipelines()
            try:
                layout, pipeline = self._operator_pipelines[name]
                usage = self.wgpu.BufferUsage.STORAGE | self.wgpu.BufferUsage.COPY_DST
                output_usage = self.wgpu.BufferUsage.STORAGE | self.wgpu.BufferUsage.COPY_SRC
                buffers = []
                bind_entries = []
                input_arrays = tuple(
                    np.ascontiguousarray(array, dtype=np.float32)
                    for array in inputs
                )
                self._record_host_staging(sum(int(array.nbytes) for array in input_arrays))
                for index, array in enumerate(input_arrays):
                    if array.nbytes > self.safe_binding_bytes:
                        raise VulkanBackendError(
                            f"Vulkan {name} input {index} requires {array.nbytes} bytes, "
                            f"safe storage-binding budget is {self.safe_binding_bytes}"
                        )
                    buffer = self._ensure_scratch(
                        f"op-input-{index}", array.nbytes, usage
                    )
                    self.queue.write_buffer(buffer, 0, array)
                    self._record_transfer(name, "upload", array.nbytes)
                    buffers.append(buffer)
                    bind_entries.append({
                        "binding": index,
                        "resource": {"buffer": buffer, "offset": 0, "size": array.nbytes},
                    })
                outputs = []
                for index, shape in enumerate(output_shapes):
                    count = int(np.prod(shape, dtype=np.int64))
                    if count < 1:
                        outputs.append(np.empty(shape, dtype=np.float32))
                        # An empty output is not dispatched; callers handle
                        # empty tensors before entering this helper.
                        continue
                    output_bytes = count * 4
                    if output_bytes > self.safe_binding_bytes:
                        raise VulkanBackendError(
                            f"Vulkan {name} output requires {output_bytes} bytes, "
                            f"safe storage-binding budget is {self.safe_binding_bytes}"
                        )
                    buffer = self._ensure_scratch(
                        f"op-output-{index}", output_bytes, output_usage
                    )
                    buffers.append(buffer)
                    bind_entries.append({
                        "binding": len(inputs) + index,
                        "resource": {"buffer": buffer, "offset": 0, "size": output_bytes},
                    })
                    outputs.append(None)
                packed_params = np.ascontiguousarray(params, dtype=np.uint32)
                params_buffer = self._ensure_scratch(
                    "op-params",
                    packed_params.nbytes,
                    self.wgpu.BufferUsage.UNIFORM | self.wgpu.BufferUsage.COPY_DST,
                )
                self.queue.write_buffer(params_buffer, 0, packed_params)
                self._stats["parameter_upload_bytes"] += packed_params.nbytes
                self._record_transfer(f"{name}_params", "upload", packed_params.nbytes)
                bind_entries.append({
                    "binding": len(inputs) + len(output_shapes),
                    "resource": {
                        "buffer": params_buffer, "offset": 0,
                        "size": packed_params.nbytes,
                    },
                })
                bind_group = self.device.create_bind_group(
                    layout=layout, entries=bind_entries
                )
                encoder = self.device.create_command_encoder(label=f"sifo-{name}")
                compute_pass = encoder.begin_compute_pass()
                compute_pass.set_pipeline(pipeline)
                compute_pass.set_bind_group(0, bind_group)
                compute_pass.dispatch_workgroups(max(1, int(workgroups)), 1, 1)
                compute_pass.end()
                self.queue.submit([encoder.finish()])
                resolved = []
                for index, shape in enumerate(output_shapes):
                    if int(np.prod(shape, dtype=np.int64)) == 0:
                        resolved.append(outputs[index])
                        continue
                    buffer = buffers[len(inputs) + index]
                    byte_count = int(np.prod(shape, dtype=np.int64)) * 4
                    wait_started = perf_counter()
                    raw = self.queue.read_buffer(buffer, 0, byte_count)
                    self._record_queue_wait(name, wait_started)
                    resolved.append(
                        np.frombuffer(raw, dtype=np.float32).reshape(shape).copy()
                    )
                    self._record_transfer(name, "readback", byte_count)
                self._stats["dispatches"] += 1
                self._stats["operator_dispatches"] += 1
                self._stats[f"operator_{name}_dispatches"] += 1
                self._record_timing(name, operator_started)
                return tuple(resolved)
            except VulkanBackendError as exc:
                # A full resident projection cache is optional; the GPU operator
                # working set is not. Free resident weights once and retry the
                # current operator before reporting an actual device failure.
                if self._weight_cache and self._is_weight_cache_pressure(exc):
                    self._demote_all_resident_weights()
                    try:
                        return self._dispatch_operator(
                            name, inputs, params, output_shapes, workgroups
                        )
                    except VulkanBackendError:
                        raise
                raise
            except Exception as exc:
                raise VulkanBackendError(
                    f"Vulkan {name} operator dispatch failed: {exc}"
                ) from exc


    def upload_tensor(self, values: Any, *, label: str = "") -> DeviceTensor:
        """Upload once at the graph boundary and return an owned GPU tensor."""
        with self._lock:
            if self._closed:
                raise VulkanBackendError("Vulkan backend is closed")
            tensor = self._tensor_factory.upload(values, label=label)
            if tensor.nbytes > self.safe_binding_bytes:
                tensor.close()
                raise VulkanBackendError(
                    f"Vulkan tensor upload requires {tensor.nbytes} bytes, "
                    f"safe storage-binding budget is {self.safe_binding_bytes}"
                )
            self._stats["device_tensor_input_bytes"] += tensor.nbytes
            self._record_host_staging(tensor.nbytes)
            self._record_transfer("device_tensor", "upload", tensor.nbytes)
            return tensor

    def readback_tensor(self, tensor: DeviceTensor) -> np.ndarray:
        """Explicit graph-output/debug boundary; never called by device dispatch."""
        with self._lock:
            if self._closed:
                raise VulkanBackendError("Vulkan backend is closed")
            wait_started = perf_counter()
            result = self._tensor_factory.readback(tensor)
            self._record_queue_wait("device_tensor", wait_started)
            self._record_transfer("device_tensor", "readback", tensor.nbytes)
            return result

    def dispatch_device_operator(
        self, name: str, inputs: tuple[DeviceTensor, ...], params: np.ndarray,
        output_shapes: tuple[tuple[int, ...], ...], workgroups: int,
    ) -> tuple[DeviceTensor, ...]:
        """Run a Vulkan operator with resident buffers; no tensor payload readback."""
        with self._lock, self._hold_device_tensor_lifetimes(inputs):
            if self._closed:
                raise VulkanBackendError("Vulkan backend is closed")
            if name not in {"rms_norm", "silu", "binary", "rope", "attention", "attention_device", "sample"}:
                raise ValueError(f"unsupported Vulkan device operator: {name}")
            if not inputs:
                raise ValueError("Vulkan device operator requires at least one input tensor")
            if int(workgroups) < 1 or int(workgroups) > self._max_workgroups:
                raise VulkanBackendError(
                    f"Vulkan {name} dispatch requests {workgroups} workgroups; "
                    f"device limit is {self._max_workgroups}"
                )
            outputs: list[DeviceTensor] = []
            try:
                self._ensure_operator_pipelines()
                layout, pipeline = self._operator_pipelines[name]
                bind_entries = []
                input_bytes = 0
                for index, tensor in enumerate(inputs):
                    if not isinstance(tensor, DeviceTensor):
                        raise TypeError("device operator inputs must be DeviceTensor instances")
                    tensor.require_device(self.device)
                    if tensor.nbytes > self.safe_binding_bytes:
                        raise VulkanBackendError(
                            f"Vulkan {name} input {index} requires {tensor.nbytes} bytes, "
                            f"safe storage-binding budget is {self.safe_binding_bytes}"
                        )
                    input_bytes += tensor.nbytes
                    bind_entries.append({
                        "binding": index,
                        "resource": {"buffer": tensor.buffer, "offset": 0, "size": tensor.nbytes},
                    })
                for index, shape in enumerate(output_shapes):
                    shape = tuple(int(d) for d in shape)
                    if not shape or any(d <= 0 for d in shape):
                        raise ValueError("Vulkan device operator output shapes must be non-empty")
                    output_bytes = int(np.prod(shape, dtype=np.int64)) * 4
                    if output_bytes > self.safe_binding_bytes:
                        raise VulkanBackendError(
                            f"Vulkan {name} output requires {output_bytes} bytes, "
                            f"safe storage-binding budget is {self.safe_binding_bytes}"
                        )
                    output = self._tensor_factory.empty(
                        shape, np.float32, label=f"sifo-{name}-output-{index}"
                    )
                    outputs.append(output)
                    bind_entries.append({
                        "binding": len(inputs) + index,
                        "resource": {"buffer": output.buffer, "offset": 0, "size": output.nbytes},
                    })
                packed_params = np.ascontiguousarray(params, dtype=np.uint32)
                if packed_params.nbytes == 0 or packed_params.nbytes > 256:
                    raise ValueError("Vulkan operator uniform block must contain 1..64 uint32 values")
                params_buffer = self._ensure_scratch(
                    "op-device-params", packed_params.nbytes,
                    self.wgpu.BufferUsage.UNIFORM | self.wgpu.BufferUsage.COPY_DST,
                )
                self.queue.write_buffer(params_buffer, 0, packed_params)
                self._stats["parameter_upload_bytes"] += packed_params.nbytes
                self._record_transfer(f"{name}_params", "upload", packed_params.nbytes)
                bind_entries.append({
                    "binding": len(inputs) + len(output_shapes),
                    "resource": {"buffer": params_buffer, "offset": 0, "size": packed_params.nbytes},
                })
                bind_group = self.device.create_bind_group(layout=layout, entries=bind_entries)
                encoder = self.device.create_command_encoder(label=f"sifo-{name}-device-resident")
                compute_pass = encoder.begin_compute_pass()
                compute_pass.set_pipeline(pipeline)
                compute_pass.set_bind_group(0, bind_group)
                compute_pass.dispatch_workgroups(int(workgroups), 1, 1)
                compute_pass.end()
                self.queue.submit([encoder.finish()])
                self._stats["dispatches"] += 1
                self._stats["operator_dispatches"] += 1
                self._stats[f"operator_{name}_dispatches"] += 1
                self._stats["device_tensor_dispatches"] += 1
                self._stats["device_tensor_input_bytes"] += input_bytes
                self._stats["device_tensor_output_bytes"] += sum(t.nbytes for t in outputs)
                return tuple(outputs)
            except Exception as exc:
                for output in outputs:
                    output.close()
                if isinstance(exc, (DeviceTensorError, VulkanBackendError, ValueError, TypeError)):
                    raise
                raise VulkanBackendError(
                    f"Vulkan {name} device-resident dispatch failed: {exc}"
                ) from exc

    def silu_device(self, values: DeviceTensor) -> DeviceTensor:
        """SiLU without crossing the GPU/host boundary."""
        values.require_device(self.device)
        count = int(np.prod(values.shape, dtype=np.int64))
        if values.dtype != np.dtype(np.float32) or count < 1:
            raise ValueError("Vulkan SiLU device input must be non-empty FP32")
        params = np.array([count, 0], dtype=np.uint32)
        return self.dispatch_device_operator(
            "silu", (values,), params, (values.shape,), (count + 255) // 256
        )[0]

    def binary_op_device(
        self, left: DeviceTensor, right: DeviceTensor, *, operation: str,
        broadcast_last_dim: bool = False,
    ) -> DeviceTensor:
        """Binary tensor operator using only existing Vulkan allocations."""
        left.require_device(self.device)
        right.require_device(self.device)
        if left.dtype != np.dtype(np.float32) or right.dtype != np.dtype(np.float32):
            raise ValueError("Vulkan binary device inputs must be FP32")
        if operation not in {"add", "multiply"}:
            raise ValueError("Vulkan binary operation must be add or multiply")
        if broadcast_last_dim:
            if right.ndim != 1 or left.ndim < 1 or right.shape[0] != left.shape[-1]:
                raise ValueError("Vulkan last-dimension broadcast shapes are invalid")
        elif left.shape != right.shape:
            raise ValueError("Vulkan binary operation requires equal tensor shapes")
        count = int(np.prod(left.shape, dtype=np.int64))
        if count < 1:
            raise ValueError("Vulkan binary device tensors must be non-empty")
        params = np.array(
            [count, int(broadcast_last_dim), int(np.prod(right.shape)), 0 if operation == "add" else 1],
            dtype=np.uint32,
        )
        return self.dispatch_device_operator(
            "binary", (left, right), params, (left.shape,), (count + 255) // 256
        )[0]

    def add_device(self, left: DeviceTensor, right: DeviceTensor) -> DeviceTensor:
        return self.binary_op_device(left, right, operation="add")

    def multiply_device(self, left: DeviceTensor, right: DeviceTensor) -> DeviceTensor:
        return self.binary_op_device(left, right, operation="multiply")

    def rms_norm_device(
        self, values: DeviceTensor, weight: DeviceTensor, eps: float,
    ) -> DeviceTensor:
        """RMSNorm with both activation and scale resident on Vulkan."""
        values.require_device(self.device)
        weight.require_device(self.device)
        if values.dtype != np.dtype(np.float32) or weight.dtype != np.dtype(np.float32):
            raise ValueError("Vulkan RMSNorm device inputs must be FP32")
        if values.ndim < 1 or weight.ndim != 1 or values.shape[-1] != weight.shape[0] or eps <= 0:
            raise ValueError("Vulkan RMSNorm dimensions or epsilon are invalid")
        width = int(values.shape[-1])
        rows = int(np.prod(values.shape, dtype=np.int64) // width)
        if rows < 1 or rows > self._max_workgroups:
            raise VulkanBackendError("Vulkan RMSNorm device row count is outside dispatch limits")
        params = np.array(
            [width, rows, np.asarray([eps], dtype=np.float32).view(np.uint32)[0], 0],
            dtype=np.uint32,
        )
        return self.dispatch_device_operator(
            "rms_norm", (values, weight), params, (values.shape,), rows
        )[0]

    def add_bias_device(self, values: DeviceTensor, bias: DeviceTensor) -> DeviceTensor:
        """Add a resident last-dimension bias without staging either tensor."""
        return self.binary_op_device(
            values, bias, operation="add", broadcast_last_dim=True
        )

    def apply_rope_device(
        self, query: DeviceTensor, key: DeviceTensor, inv_freq: DeviceTensor,
        *, start_position: int, attention_factor: float = 1.0,
    ) -> tuple[DeviceTensor, DeviceTensor]:
        """Apply RoPE to resident [tokens, heads, dim] query and key tensors."""
        query.require_device(self.device)
        key.require_device(self.device)
        inv_freq.require_device(self.device)
        if any(t.dtype != np.dtype(np.float32) for t in (query, key, inv_freq)):
            raise ValueError("Vulkan resident RoPE inputs must be FP32")
        if query.ndim != 3 or key.ndim != 3 or inv_freq.ndim != 1:
            raise ValueError("Vulkan resident RoPE expects Q/K [tokens,heads,dim] and 1-D frequencies")
        if (
            query.shape[0] != key.shape[0] or query.shape[2] != key.shape[2]
            or query.shape[2] % 2 or inv_freq.shape[0] * 2 != query.shape[2]
            or start_position < 0 or not np.isfinite(attention_factor)
        ):
            raise ValueError("Vulkan resident RoPE dimensions or parameters are invalid")
        q_count, k_count = int(np.prod(query.shape)), int(np.prod(key.shape))
        groups = (max(q_count, k_count) + 255) // 256
        params = np.asarray([
            q_count, k_count, int(query.shape[1]), int(key.shape[1]),
            int(query.shape[2]), int(start_position),
            np.asarray([attention_factor], dtype=np.float32).view(np.uint32)[0], 0,
        ], dtype=np.uint32)
        outputs = self.dispatch_device_operator(
            "rope", (query, key, inv_freq), params,
            (query.shape, key.shape), groups,
        )
        return outputs[0], outputs[1]

    def reshape_device(self, values: DeviceTensor, shape: tuple[int, ...]) -> DeviceTensor:
        """Copy a contiguous resident tensor into a new logical shape on-device."""
        values.require_device(self.device)
        target = tuple(int(dim) for dim in shape)
        if not target or any(dim < 1 for dim in target):
            raise ValueError("resident reshape dimensions must be positive")
        if int(np.prod(target, dtype=np.int64)) != int(np.prod(values.shape, dtype=np.int64)):
            raise ValueError("resident reshape must preserve the element count")
        output = self._tensor_factory.empty(target, values.dtype, label="sifo-device-reshape")
        try:
            self.copy_device_tensor_range(
                values, output, source_offset_bytes=0,
                destination_offset_bytes=0, size_bytes=values.nbytes,
            )
            return output
        except Exception:
            output.close()
            raise

    def cast_device(self, values: DeviceTensor, dtype: Any) -> DeviceTensor:
        """Cast FP32 activations to packed FP16 storage without host readback."""
        values.require_device(self.device)
        target_dtype = np.dtype(dtype)
        if values.dtype == target_dtype:
            return self.reshape_device(values, values.shape)
        if values.dtype != np.dtype(np.float32) or target_dtype != np.dtype(np.float16):
            raise ValueError("resident Vulkan cast currently supports FP32 to FP16 only")
        count = int(np.prod(values.shape, dtype=np.int64))
        if count < 2 or count % 2:
            raise ValueError("resident FP32-to-FP16 cast requires an even element count")
        if values.nbytes > self.safe_binding_bytes:
            raise VulkanBackendError("resident cast input exceeds safe binding budget")
        output = self._tensor_factory.empty(values.shape, np.float16, label="sifo-device-fp16-cast")
        params = np.asarray([count, 0, 0, 0], dtype=np.uint32)
        try:
            with self._lock, self._hold_device_tensor_lifetimes((values,)):
                if self._closed:
                    raise VulkanBackendError("Vulkan backend is closed")
                if not hasattr(self, "_fp16_cast_pipeline"):
                    source = """
                    struct Params { count: u32, pad0: u32, pad1: u32, pad2: u32 };
                    @group(0) @binding(0) var<storage, read> input_values: array<f32>;
                    @group(0) @binding(1) var<storage, read_write> output_values: array<u32>;
                    @group(0) @binding(2) var<uniform> params: Params;
                    @compute @workgroup_size(256)
                    fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
                        let i = gid.x * 2u;
                        if (i + 1u < params.count) {
                            output_values[gid.x] = pack2x16float(
                                vec2<f32>(input_values[i], input_values[i + 1u])
                            );
                        }
                    }
                    """
                    module = self.device.create_shader_module(code=source)
                    layout = self.device.create_bind_group_layout(entries=[
                        {"binding": 0, "visibility": self.wgpu.ShaderStage.COMPUTE,
                         "buffer": {"type": "read-only-storage"}},
                        {"binding": 1, "visibility": self.wgpu.ShaderStage.COMPUTE,
                         "buffer": {"type": "storage"}},
                        {"binding": 2, "visibility": self.wgpu.ShaderStage.COMPUTE,
                         "buffer": {"type": "uniform"}},
                    ])
                    pipeline_layout = self.device.create_pipeline_layout(bind_group_layouts=[layout])
                    pipeline = self.device.create_compute_pipeline(
                        layout=pipeline_layout, compute={"module": module, "entry_point": "main"}
                    )
                    self._fp16_cast_pipeline = (layout, pipeline)
                layout, pipeline = self._fp16_cast_pipeline
                params_buffer = self._ensure_scratch(
                    "fp16-cast-params", params.nbytes,
                    self.wgpu.BufferUsage.UNIFORM | self.wgpu.BufferUsage.COPY_DST,
                )
                self.queue.write_buffer(params_buffer, 0, params)
                bind_group = self.device.create_bind_group(layout=layout, entries=[
                    {"binding": 0, "resource": {"buffer": values.buffer, "offset": 0, "size": values.nbytes}},
                    {"binding": 1, "resource": {"buffer": output.buffer, "offset": 0, "size": output.nbytes}},
                    {"binding": 2, "resource": {"buffer": params_buffer, "offset": 0, "size": 16}},
                ])
                encoder = self.device.create_command_encoder(label="sifo-fp16-cast")
                compute_pass = encoder.begin_compute_pass()
                compute_pass.set_pipeline(pipeline)
                compute_pass.set_bind_group(0, bind_group)
                compute_pass.dispatch_workgroups((count // 2 + 255) // 256, 1, 1)
                compute_pass.end()
                self.queue.submit([encoder.finish()])
                self._stats["dispatches"] += 1
                self._stats["device_tensor_dispatches"] += 1
                self._stats["device_tensor_input_bytes"] += values.nbytes
                self._stats["device_tensor_output_bytes"] += output.nbytes
                return output
        except Exception as exc:
            output.close()
            if isinstance(exc, (DeviceTensorError, VulkanBackendError, ValueError, TypeError)):
                raise
            raise VulkanBackendError(f"resident FP16 cast failed: {exc}") from exc

    def rms_norm(
        self, values: np.ndarray | DeviceTensor, weight: np.ndarray | DeviceTensor,
        eps: float,
    ) -> np.ndarray | DeviceTensor:
        if isinstance(values, DeviceTensor) or isinstance(weight, DeviceTensor):
            if not isinstance(values, DeviceTensor) or not isinstance(weight, DeviceTensor):
                raise TypeError("Vulkan RMSNorm requires both inputs to be DeviceTensor or both to be NumPy")
            return self.rms_norm_device(values, weight, eps)
        x = np.ascontiguousarray(values, dtype=np.float32)
        w = np.ascontiguousarray(weight, dtype=np.float32)
        if x.ndim < 1 or w.ndim != 1 or x.shape[-1] != w.shape[0] or eps <= 0:
            raise ValueError("Vulkan RMSNorm dimensions or epsilon are invalid")
        width = int(x.shape[-1])
        rows = int(x.size // width)
        if rows == 0:
            return np.empty_like(x)
        if rows > self._max_workgroups:
            raise VulkanBackendError(
                f"Vulkan RMSNorm requires {rows} workgroups, limit is {self._max_workgroups}"
            )
        params = np.array(
            [width, rows, np.asarray([eps], dtype=np.float32).view(np.uint32)[0], 0],
            dtype=np.uint32,
        )
        return self._dispatch_operator(
            "rms_norm", (x.reshape(rows, width), w), params,
            (x.shape,), rows,
        )[0]

    def silu(self, values: np.ndarray | DeviceTensor) -> np.ndarray | DeviceTensor:
        if isinstance(values, DeviceTensor):
            return self.silu_device(values)
        x = np.ascontiguousarray(values, dtype=np.float32)
        if x.size == 0:
            return x.copy()
        params = np.array([x.size, 0], dtype=np.uint32)
        return self._dispatch_operator(
            "silu", (x.reshape(-1),), params,
            (x.shape,), (x.size + 255) // 256,
        )[0]

    def binary_op(
        self, left: np.ndarray | DeviceTensor, right: np.ndarray | DeviceTensor, *,
        operation: str, broadcast_last_dim: bool = False,
    ) -> np.ndarray | DeviceTensor:
        if isinstance(left, DeviceTensor) or isinstance(right, DeviceTensor):
            if not isinstance(left, DeviceTensor) or not isinstance(right, DeviceTensor):
                raise TypeError("Vulkan binary operation requires both inputs to be DeviceTensor or both to be NumPy")
            return self.binary_op_device(
                left, right, operation=operation,
                broadcast_last_dim=broadcast_last_dim,
            )
        a = np.ascontiguousarray(left, dtype=np.float32)
        b = np.ascontiguousarray(right, dtype=np.float32)
        if operation not in {"add", "multiply"}:
            raise ValueError("Vulkan binary operation must be add or multiply")
        if broadcast_last_dim:
            if b.ndim != 1 or a.ndim < 1 or b.size != a.shape[-1]:
                raise ValueError("Vulkan last-dimension broadcast shapes are invalid")
        elif a.shape != b.shape:
            raise ValueError("Vulkan binary operation requires equal tensor shapes")
        if a.size == 0:
            return np.empty_like(a)
        op_code = 0 if operation == "add" else 1
        params = np.array([
            a.size, int(broadcast_last_dim), int(b.size),
            op_code,
        ], dtype=np.uint32)
        return self._dispatch_operator(
            "binary", (a.reshape(-1), b.reshape(-1)), params,
            (a.shape,), (a.size + 255) // 256,
        )[0]

    def add(self, left: np.ndarray, right: np.ndarray) -> np.ndarray:
        return self.binary_op(left, right, operation="add")

    def add_bias(self, values: np.ndarray, bias: np.ndarray) -> np.ndarray:
        return self.binary_op(
            values, bias, operation="add", broadcast_last_dim=True
        )

    def multiply(self, left: np.ndarray, right: np.ndarray) -> np.ndarray:
        return self.binary_op(left, right, operation="multiply")

    def apply_rope(
        self, query: np.ndarray, key: np.ndarray, inv_freq: np.ndarray,
        *, start_position: int, attention_factor: float = 1.0,
    ) -> tuple[np.ndarray, np.ndarray]:
        q = np.ascontiguousarray(query, dtype=np.float32)
        k = np.ascontiguousarray(key, dtype=np.float32)
        freq = np.ascontiguousarray(inv_freq, dtype=np.float32)
        single_token = q.ndim == 2 and k.ndim == 2
        if single_token:
            q = q[None, ...]
            k = k[None, ...]
        if q.ndim != 3 or k.ndim != 3 or q.shape[0] != k.shape[0] or q.shape[-1] != k.shape[-1]:
            raise ValueError("Vulkan RoPE requires [tokens,heads,dim] query/key tensors")
        dim = int(q.shape[-1])
        if dim % 2 or freq.ndim != 1 or freq.size * 2 != dim or start_position < 0:
            raise ValueError("Vulkan RoPE frequencies, position, or head dimension are invalid")
        q_heads = int(q.shape[1])
        k_heads = int(k.shape[1])
        params = np.array([
            q.size, k.size, q_heads, k_heads, dim, int(start_position),
            np.asarray([attention_factor], dtype=np.float32).view(np.uint32)[0], 0,
        ], dtype=np.uint32)
        groups = (max(q.size, k.size) + 255) // 256
        q_result, k_result = self._dispatch_operator(
            "rope", (q.reshape(-1), k.reshape(-1), freq), params,
            (q.shape, k.shape), groups,
        )
        if single_token:
            return q_result[0], k_result[0]
        return q_result, k_result

    def sample_logits(
        self, logits: np.ndarray, *, temperature: float, top_k: int, top_p: float,
        repeat_token_ids: list[int] | tuple[int, ...] | None,
        repeat_penalty: float, random_value: float,
    ) -> int:
        """Apply repetition penalty, Top-K, Top-P and categorical sampling on Vulkan."""
        values = np.ascontiguousarray(logits, dtype=np.float32).reshape(-1)
        if values.size < 1:
            raise ValueError("Vulkan sampling requires non-empty logits")
        if (
            temperature < 0 or top_k < 0 or not 0 < top_p <= 1
            or repeat_penalty <= 0 or not 0.0 <= random_value < 1.0
        ):
            raise ValueError("Vulkan sampling parameters are invalid")
        selected_repeats = np.asarray(
            sorted({int(token) for token in (repeat_token_ids or ())
                    if 0 <= int(token) < values.size}),
            dtype=np.uint32,
        )
        repeat_count = int(selected_repeats.size)
        if repeat_count == 0:
            selected_repeats = np.zeros(1, dtype=np.uint32)
        # The shader uses a fixed, bounded workgroup candidate array. Refuse an
        # unsupported unbounded Top-K request rather than moving the sampler to CPU.
        effective_k = min(top_k or int(values.size), int(values.size))
        if temperature > 0 and effective_k > 1024:
            raise VulkanBackendError(
                "Vulkan sampler supports Top-K up to 1024 candidates; "
                "set top_k to 1024 or less (CPU sampling is disabled in forced Vulkan mode)"
            )
        params = np.array([
            values.size,
            repeat_count,
            effective_k,
            np.asarray([temperature], dtype=np.float32).view(np.uint32)[0],
            np.asarray([top_p], dtype=np.float32).view(np.uint32)[0],
            np.asarray([repeat_penalty], dtype=np.float32).view(np.uint32)[0],
            np.asarray([random_value], dtype=np.float32).view(np.uint32)[0],
            0,
        ], dtype=np.uint32)
        result = self._dispatch_operator(
            "sample",
            (values, selected_repeats.view(np.float32)),
            params,
            ((1,),),
            1,
        )[0]
        token_id = int(result[0])
        if not 0 <= token_id < values.size:
            raise VulkanBackendError(
                f"Vulkan sampler returned invalid token id {token_id} for vocabulary {values.size}"
            )
        return token_id

    def sample_logits_device(
        self, logits: DeviceTensor, *, temperature: float, top_k: int, top_p: float,
        repeat_token_ids: list[int] | tuple[int, ...] | None,
        repeat_penalty: float, random_value: float,
    ) -> DeviceTensor:
        """Select one token from resident logits; only the result boundary is read back.

        The logits payload is consumed directly from its existing Vulkan buffer.
        Repeated token IDs are small host control metadata and are uploaded as a
        bounded uint32 list. The returned one-element FP32 tensor contains the
        selected token ID, matching the existing sampling shader's output ABI.
        """
        logits.require_device(self.device)
        if logits.dtype != np.dtype(np.float32) or logits.ndim != 1 or logits.shape[0] < 1:
            raise ValueError("resident Vulkan sampling requires non-empty FP32 [vocabulary] logits")
        if logits.nbytes > self.safe_binding_bytes:
            raise VulkanBackendError(
                f"resident Vulkan logits require {logits.nbytes} bytes, "
                f"safe storage-binding budget is {self.safe_binding_bytes}"
            )
        scalar_parameters = np.asarray(
            [temperature, top_p, repeat_penalty, random_value], dtype=np.float64
        )
        # Reject values outside FP32 range before casting. Casting first emits
        # RuntimeWarning for intentionally invalid inputs such as 1e100, which
        # makes strict-warning test runs noisy despite the later validation.
        fp32_limit = np.finfo(np.float32).max
        if (
            not np.isfinite(scalar_parameters).all()
            or np.any(np.abs(scalar_parameters) > fp32_limit)
        ):
            raise ValueError(
                "Vulkan sampling parameters must be finite, FP32-representable, and within their supported ranges"
            )
        encoded_parameters = scalar_parameters.astype(np.float32)
        if (
            not np.isfinite(encoded_parameters).all()
            or (temperature > 0 and encoded_parameters[0] == 0.0)
            or (top_p > 0 and encoded_parameters[1] == 0.0)
            or (repeat_penalty > 0 and encoded_parameters[2] == 0.0)
            or (random_value < 1.0 and encoded_parameters[3] >= 1.0)
            or temperature < 0 or top_k < 0
            or isinstance(top_k, (bool, np.bool_))
            or not isinstance(top_k, (int, np.integer))
            or not 0 < top_p <= 1 or repeat_penalty <= 0
            or not 0.0 <= random_value < 1.0
        ):
            raise ValueError("Vulkan sampling parameters must be finite, FP32-representable, and within their supported ranges")
        effective_k = min(top_k or int(logits.shape[0]), int(logits.shape[0]))
        if temperature > 0 and effective_k > 1024:
            raise VulkanBackendError(
                "Vulkan sampler supports Top-K up to 1024 candidates; "
                "set top_k to 1024 or less"
            )
        selected_repeats = np.asarray(
            sorted({
                int(token) for token in (repeat_token_ids or ())
                if 0 <= int(token) < logits.shape[0]
            }),
            dtype=np.uint32,
        )
        if selected_repeats.size == 0:
            selected_repeats = np.zeros(1, dtype=np.uint32)
            repeat_count = 0
        else:
            repeat_count = int(selected_repeats.size)
        repeat_tensor = self.upload_tensor(
            selected_repeats.view(np.float32),
            label="sifo-sampling-repeat-token-ids",
        )
        params = np.asarray([
            int(logits.shape[0]),
            repeat_count,
            effective_k,
            np.asarray([temperature], dtype=np.float32).view(np.uint32)[0],
            np.asarray([top_p], dtype=np.float32).view(np.uint32)[0],
            np.asarray([repeat_penalty], dtype=np.float32).view(np.uint32)[0],
            np.asarray([random_value], dtype=np.float32).view(np.uint32)[0],
            0,
        ], dtype=np.uint32)
        try:
            return self.dispatch_device_operator(
                "sample", (logits, repeat_tensor), params, ((1,),), 1,
            )[0]
        finally:
            repeat_tensor.close()

    def grouped_attention(
        self, query: np.ndarray, keys: np.ndarray, values: np.ndarray, *,
        num_query_heads: int, query_start_position: int = 0,
        key_start_position: int = 0, sliding_window: int | None = None,
    ) -> np.ndarray:
        """Run GQA over bounded K/V pages and merge their online-softmax states.

        K/V payloads are converted and uploaded one page at a time. Each Vulkan
        dispatch returns only (maximum, exponential sum, weighted value) per
        query/head; those small states are merged with the associative online
        softmax equations, so no full-context K/V binding or score tensor exists.
        """
        q = np.ascontiguousarray(query, dtype=np.float32)
        k = np.asarray(keys)
        v = np.asarray(values)
        if (
            q.ndim != 3 or k.ndim != 3 or v.shape != k.shape
            or k.shape[0] < 1 or k.shape[2] != q.shape[2]
            or q.shape[1] != num_query_heads or num_query_heads % k.shape[0]
        ):
            raise ValueError("Vulkan GQA tensor dimensions or head mapping are invalid")
        if (
            q.shape[0] < 1 or k.shape[1] < 1
            or query_start_position < 0 or key_start_position < 0
        ):
            raise ValueError("Vulkan GQA sequence lengths and positions must be valid")
        if sliding_window is not None and sliding_window < 1:
            raise ValueError("Vulkan GQA sliding window must be positive")

        dim = int(q.shape[-1])
        if dim > 256:
            raise VulkanBackendError(
                f"Vulkan attention head dimension {dim} exceeds the current 256-lane kernel limit"
            )
        kv_heads, key_tokens = int(k.shape[0]), int(k.shape[1])
        if num_query_heads * dim * 4 > self.safe_binding_bytes:
            raise VulkanBackendError(
                "Vulkan attention query row exceeds the safe storage-binding budget"
            )

        # Every binary16 pair is packed into one u32 storage element. Reserve
        # only complete pairs so odd page sizes can be padded without exceeding
        # maxStorageBufferBindingSize.
        half_elements_per_token = kv_heads * dim
        max_packed_half_elements = (self.safe_binding_bytes // 4) * 2
        page_tokens = max_packed_half_elements // half_elements_per_token
        if page_tokens < 1:
            minimum_bytes = ((half_elements_per_token + 1) // 2) * 4
            raise VulkanBackendError(
                "Vulkan attention storage-binding budget cannot hold one K/V token: "
                f"need {minimum_bytes} bytes, limit is {self.safe_binding_bytes}"
            )

        # The partial-state output has two extra FP32 values (max and sum) per
        # query/head. Bound query tiles independently from K/V pages.
        bytes_per_query_token = num_query_heads * (dim + 2) * 4
        query_tile_tokens = min(
            int(q.shape[0]),
            self.safe_binding_bytes // bytes_per_query_token,
            self.safe_binding_bytes // (num_query_heads * dim * 4),
            self._max_workgroups // num_query_heads,
        )
        if query_tile_tokens < 1:
            raise VulkanBackendError(
                "Vulkan attention safe binding/dispatch budget cannot hold one query row"
            )

        output = np.empty(q.shape, dtype=np.float32)
        page_dispatches = 0
        max_page_tokens_used = 0
        for query_start in range(0, int(q.shape[0]), query_tile_tokens):
            query_stop = min(int(q.shape[0]), query_start + query_tile_tokens)
            q_page = np.ascontiguousarray(q[query_start:query_stop])
            query_count = int(q_page.shape[0])
            running_max = np.full(
                (query_count, num_query_heads), -np.inf, dtype=np.float32
            )
            running_sum = np.zeros(
                (query_count, num_query_heads), dtype=np.float32
            )
            running_value = np.zeros(
                (query_count, num_query_heads, dim), dtype=np.float32
            )

            for key_start in range(0, key_tokens, page_tokens):
                key_stop = min(key_tokens, key_start + page_tokens)
                page_count = key_stop - key_start
                # Slice before casting/packing: host staging and each storage
                # binding stay bounded by the same per-page budget.
                k16 = np.ascontiguousarray(
                    k[:, key_start:key_stop, :], dtype=np.float16
                ).reshape(-1).view(np.uint16)
                v16 = np.ascontiguousarray(
                    v[:, key_start:key_stop, :], dtype=np.float16
                ).reshape(-1).view(np.uint16)
                if k16.size % 2:
                    k16 = np.pad(k16, (0, 1))
                    v16 = np.pad(v16, (0, 1))
                k_packed = k16.view(np.uint32)
                v_packed = v16.view(np.uint32)
                if (
                    k_packed.nbytes > self.safe_binding_bytes
                    or v_packed.nbytes > self.safe_binding_bytes
                ):
                    raise VulkanBackendError(
                        "Vulkan attention page packing exceeded the safe storage-binding budget"
                    )

                params = np.asarray([
                    query_count, page_count, num_query_heads, kv_heads, dim,
                    query_start_position + query_start,
                    key_start_position + key_start,
                    0 if sliding_window is None else int(sliding_window),
                    0, 0, page_count, 1,
                ], dtype=np.uint32)
                page_state = self._dispatch_operator(
                    "attention",
                    (
                        q_page.reshape(-1),
                        k_packed.view(np.float32),
                        v_packed.view(np.float32),
                    ),
                    params,
                    ((query_count, num_query_heads, dim + 2),),
                    query_count * num_query_heads,
                )[0]
                page_dispatches += 1
                max_page_tokens_used = max(max_page_tokens_used, page_count)

                page_max = page_state[..., 0]
                page_sum = page_state[..., 1]
                page_value = page_state[..., 2:]
                page_valid = page_sum > 0.0
                previous_valid = running_sum > 0.0
                has_values = page_valid | previous_valid
                merged_max = np.maximum(running_max, page_max)
                safe_max = np.where(has_values, merged_max, 0.0)
                old_scale = np.zeros_like(running_sum)
                page_scale = np.zeros_like(running_sum)
                np.exp(
                    running_max - safe_max,
                    out=old_scale,
                    where=previous_valid,
                )
                np.exp(
                    page_max - safe_max,
                    out=page_scale,
                    where=page_valid,
                )
                running_value = (
                    running_value * old_scale[..., None]
                    + page_value * page_scale[..., None]
                )
                running_sum = (
                    running_sum * old_scale + page_sum * page_scale
                )
                running_max = np.where(has_values, safe_max, running_max)

            output[query_start:query_stop] = (
                running_value
                / np.maximum(running_sum[..., None], np.finfo(np.float32).tiny)
            )

        with self._lock:
            self._stats["attention_kv_page_dispatches"] = (
                self._stats.get("attention_kv_page_dispatches", 0) + page_dispatches
            )
            self._stats["attention_kv_max_page_tokens"] = max(
                self._stats.get("attention_kv_max_page_tokens", 0),
                max_page_tokens_used,
            )
            self._stats["attention_query_tiles"] = (
                self._stats.get("attention_query_tiles", 0)
                + (int(q.shape[0]) + query_tile_tokens - 1) // query_tile_tokens
            )
        return output

    def copy_device_tensor_ranges(
        self,
        copies: Iterable[tuple[DeviceTensor, DeviceTensor, int, int, int]],
    ) -> None:
        """Submit several GPU-to-GPU byte copies in one command buffer.

        Each tuple is (source, destination, source_offset, destination_offset,
        size). All ranges are validated before encoding so a bad later range
        cannot leave a partially submitted batch.
        """
        normalized = tuple(
            (source, destination, int(source_offset), int(destination_offset), int(size))
            for source, destination, source_offset, destination_offset, size in copies
        )
        if not normalized:
            return
        tensors = tuple(
            tensor
            for source, destination, *_ in normalized
            for tensor in (source, destination)
        )
        for source, destination, src_offset, dst_offset, size in normalized:
            source.require_device(self.device)
            destination.require_device(self.device)
            if src_offset < 0 or dst_offset < 0 or size <= 0 or any(
                value % 4 for value in (src_offset, dst_offset, size)
            ):
                raise ValueError("Vulkan device copy ranges must be positive and 4-byte aligned")
            if src_offset + size > source.nbytes or dst_offset + size > destination.nbytes:
                raise ValueError("Vulkan device copy range exceeds a tensor allocation")
        with self._lock, self._hold_device_tensor_lifetimes(tensors):
            if self._closed:
                raise VulkanBackendError("Vulkan backend is closed")
            encoder = self.device.create_command_encoder(label="sifo-kv-cache-gpu-copy-batch")
            total_bytes = 0
            for source, destination, src_offset, dst_offset, size in normalized:
                encoder.copy_buffer_to_buffer(
                    source.buffer, src_offset, destination.buffer, dst_offset, size
                )
                total_bytes += size
            self.queue.submit([encoder.finish()])
            # One queue submission/dispatch now carries multiple copy commands.
            self._stats["dispatches"] += 1
            self._stats["kv_cache_gpu_copy_calls"] = (
                self._stats.get("kv_cache_gpu_copy_calls", 0) + len(normalized)
            )
            self._stats["kv_cache_gpu_copy_submissions"] = (
                self._stats.get("kv_cache_gpu_copy_submissions", 0) + 1
            )
            self._stats["kv_cache_gpu_copy_bytes"] = (
                self._stats.get("kv_cache_gpu_copy_bytes", 0) + total_bytes
            )

    def copy_device_tensor_range(
        self, source: DeviceTensor, destination: DeviceTensor, *,
        source_offset_bytes: int, destination_offset_bytes: int, size_bytes: int,
    ) -> None:
        """Copy one bounded tensor byte range GPU-to-GPU without host staging."""
        self.copy_device_tensor_ranges((
            (source, destination, source_offset_bytes, destination_offset_bytes, size_bytes),
        ))

    def attention_device(
        self, query: DeviceTensor, keys: DeviceTensor, values: DeviceTensor, *,
        num_query_heads: int, key_tokens: int, query_start_position: int,
        key_start_position: int, cache_start_slot: int, cache_capacity: int,
        sliding_window: int | None = None,
    ) -> DeviceTensor:
        """Run GQA against token-major resident FP16 KV ring buffers."""
        for tensor in (query, keys, values):
            tensor.require_device(self.device)
        if query.dtype != np.dtype(np.float32) or keys.dtype != np.dtype(np.float16) or values.dtype != np.dtype(np.float16):
            raise ValueError("resident attention requires FP32 queries and FP16 KV cache")
        if query.ndim != 3 or keys.ndim != 3 or values.shape != keys.shape:
            raise ValueError("resident attention expects Q [T,H,D] and equal K/V [C,KVH,D]")
        capacity, kv_heads, dim = keys.shape
        if (
            keys.shape[0] != cache_capacity or not 1 <= key_tokens <= capacity
            or query.shape[2] != dim or query.shape[1] != num_query_heads
            or num_query_heads % kv_heads or dim % 2 or dim > 256
            or not 0 <= cache_start_slot < capacity
            or query_start_position < 0 or key_start_position < 0
            or (sliding_window is not None and sliding_window < 1)
        ):
            raise ValueError("resident attention dimensions, positions, or ring metadata are invalid")
        if any(t.nbytes > self.safe_binding_bytes for t in (query, keys, values)):
            raise VulkanBackendError("resident attention tensor exceeds safe storage-binding budget")
        workgroups = int(query.shape[0] * num_query_heads)
        params = np.asarray([
            query.shape[0], key_tokens, num_query_heads, kv_heads, dim,
            query_start_position, key_start_position,
            0 if sliding_window is None else int(sliding_window),
            1, cache_start_slot, cache_capacity, 0,
        ], dtype=np.uint32)
        return self.dispatch_device_operator(
            "attention_device", (query, keys, values), params,
            (query.shape,), workgroups,
        )[0]

    def _reserve_device_tensor(self, nbytes: int) -> None:
        """Account caller-owned resident tensors against the same VRAM budget."""
        size = int(nbytes)
        with self._lock:
            if getattr(self, "_closed", False):
                raise VulkanBackendError("Vulkan backend is closed")
            self._make_device_room(size)
            self._resident_tensor_bytes += size
            self._record_device_high_water()

    def _release_device_tensor(self, nbytes: int) -> None:
        size = int(nbytes)
        with self._lock:
            if size <= 0:
                raise VulkanBackendError(
                    f"invalid resident tensor release size: {size} bytes"
                )
            if size > self._resident_tensor_bytes:
                raise VulkanBackendError(
                    "resident tensor accounting underflow: "
                    f"attempted to release {size} bytes with "
                    f"{self._resident_tensor_bytes} bytes reserved"
                )
            self._resident_tensor_bytes -= size

    def _device_buffer_bytes(self) -> int:
        return int(
            self._weight_cache_bytes
            + self._resident_tensor_bytes
            + sum(size for _, size in self._scratch_buffers.values())
        )

    def _record_device_high_water(self) -> None:
        self._stats["peak_device_buffer_bytes"] = max(
            int(self._stats.get("peak_device_buffer_bytes", 0)),
            self._device_buffer_bytes(),
        )

    def _record_host_staging(self, nbytes: int) -> None:
        size = max(0, int(nbytes))
        self._stats["host_staging_samples"] += 1
        self._stats["peak_host_staging_bytes"] = max(
            int(self._stats.get("peak_host_staging_bytes", 0)), size
        )

    def record_host_kv_bytes(self, nbytes: int) -> None:
        """Record current and peak host-resident K/V payload owned by the graph."""
        size = max(0, int(nbytes))
        self._stats["host_kv_bytes"] = size
        self._stats["peak_host_kv_bytes"] = max(
            int(self._stats.get("peak_host_kv_bytes", 0)), size
        )

    def _make_device_room(
        self, required_bytes: int, *, allow_weight_eviction: bool = True
    ) -> None:
        """Evict eligible cached weights; reject allocations beyond the device cap."""
        required = int(required_bytes)
        if required < 0 or required > self.device_allocation_limit_bytes:
            raise VulkanBackendError(
                f"Vulkan allocation of {required} bytes exceeds the safe device budget "
                f"of {self.device_allocation_limit_bytes} bytes"
            )
        needs_eviction = (
            self._device_buffer_bytes() + required > self.device_allocation_limit_bytes
            and allow_weight_eviction
            and bool(self._weight_cache)
        )
        if needs_eviction:
            self._tensor_factory._wait_for_queue()
        while (
            self._device_buffer_bytes() + required > self.device_allocation_limit_bytes
            and allow_weight_eviction
            and self._weight_cache
        ):
            key, (buffer, size) = next(iter(self._weight_cache.items()))
            # Keep the allocation accounted and cached until destruction is
            # confirmed. A failed destroy must never create fictitious VRAM.
            try:
                buffer.destroy()
            except Exception as exc:
                raise VulkanBackendError(
                    f"Vulkan could not destroy cached weight buffer {key!r}; "
                    "keeping its allocation reserved"
                ) from exc
            self._weight_cache.pop(key)
            self._weight_cache_bytes -= int(size)
            self._stats["weight_cache_evictions"] += 1
            self._stats["device_budget_evictions"] += 1
            # Cached bind groups retain references to the evicted buffer.
            self._bind_group_cache.clear()
        if self._device_buffer_bytes() + required > self.device_allocation_limit_bytes:
            raise VulkanBackendError(
                "Vulkan request exceeds the guarded device-buffer budget; "
                "reduce resident weights and use bounded GPU tile streaming"
            )

    def _ensure_scratch(self, name: str, size: int, usage: int):
        required = max(4, (int(size) + 3) & ~3)
        if required > self.safe_binding_bytes:
            raise VulkanBackendError(
                f"Vulkan {name} scratch buffer requires {required} bytes, "
                f"safe storage-binding budget is {self.safe_binding_bytes}"
            )
        capacity = _round_capacity(required)
        # Geometric growth is only an optimization. It must not silently exceed
        # either the hardware buffer limit or the live-VRAM-derived binding cap.
        if capacity > self.safe_binding_bytes and required <= self.safe_binding_bytes:
            capacity = required
        if capacity > self._max_buffer_size or capacity > self.safe_binding_bytes:
            raise VulkanBackendError(
                f"Vulkan {name} scratch buffer requires {capacity} bytes, "
                f"safe binding limit is {self.safe_binding_bytes} bytes "
                f"(hardware max_buffer_size {self._max_buffer_size})"
            )
        current = self._scratch_buffers.get(name)
        if current is not None and current[1] >= capacity:
            return current[0]
        if current is not None:
            # A prior dispatch may still reference this scratch allocation.
            self._tensor_factory._wait_for_queue()
            try:
                current[0].destroy()
            except Exception as exc:
                raise VulkanBackendError(
                    f"Vulkan could not destroy replaced {name} scratch buffer; "
                    "keeping its allocation reserved"
                ) from exc
            self._scratch_buffers.pop(name, None)
            # Cached bind groups retain references to the old scratch buffer.
            self._bind_group_cache.clear()
        full_model_cache_active = any(
            admitted for _, admitted in self._model_cache_policy.values()
        )
        self._make_device_room(
            capacity, allow_weight_eviction=not full_model_cache_active
        )
        try:
            buffer = self.device.create_buffer(
                size=capacity, usage=usage, label=f"sifo-{name}-scratch"
            )
        except Exception as exc:
            raise VulkanBackendError(
                f"Vulkan could not allocate {name} scratch buffer ({capacity} bytes): {exc}"
            ) from exc
        self._scratch_buffers[name] = (buffer, capacity)
        self._stats["scratch_buffer_creations"] += 1
        self._record_device_high_water()
        return buffer

    def _weight_buffer(
        self,
        key: tuple[Any, ...] | None,
        values: np.ndarray,
        *,
        weight_format: str,
    ) -> tuple[Any, np.ndarray | None, int]:
        """Return a packed device buffer, upload data on misses, and byte size."""
        values = np.asarray(values)
        cache_key = None if key is None else (*key, tuple(values.shape), weight_format)
        # Check the resident GPU cache before source conversion/quantization.
        if cache_key is not None:
            cached = self._weight_cache.pop(cache_key, None)
            if cached is not None:
                self._weight_cache[cache_key] = cached
                self._stats["weight_cache_hits"] += 1
                return cached[0], None, int(cached[1])
            self._stats["weight_cache_misses"] += 1

        if weight_format == "float32":
            packed = np.ascontiguousarray(values, dtype=np.float32).view(np.uint32)
        elif weight_format == "bfloat16":
            if values.dtype != np.uint16:
                raise ValueError("BF16 Vulkan weights must be supplied as uint16 words")
            flat = np.ascontiguousarray(values).reshape(-1)
            if flat.size % 2:
                padded = np.zeros(flat.size + 1, dtype=np.uint16)
                padded[:-1] = flat
                flat = padded
            if sys.byteorder == "little":
                packed = flat.view(np.uint32)
            else:
                pairs = flat.reshape(-1, 2)
                packed = np.empty(pairs.shape[0], dtype=np.uint32)
                packed[:] = pairs[:, 0]
                np.bitwise_or(packed, pairs[:, 1].astype(np.uint32) << 16, out=packed)
        elif weight_format == "int8":
            packed = _quantize_bf16_per_output_channel(values)
        else:
            raise ValueError(f"unsupported Vulkan weight format: {weight_format}")

        size = int(packed.nbytes)
        self._stats["weight_uploads"] += 1
        if cache_key is not None and self.weight_cache_limit_bytes > 0 and size <= self.weight_cache_limit_bytes:
            full_model_cache_active = any(
                admitted for _, admitted in self._model_cache_policy.values()
            )
            if (
                full_model_cache_active
                and self._weight_cache_bytes + size > self.weight_cache_limit_bytes
            ):
                raise VulkanBackendError(
                    "actual packed model weights exceed the admitted Vulkan cache budget; "
                    "using CPU avoids repeated weight eviction and upload"
                )
            needs_cache_eviction = (
                not full_model_cache_active
                and bool(self._weight_cache)
                and self._weight_cache_bytes + size > self.weight_cache_limit_bytes
            )
            if needs_cache_eviction:
                self._tensor_factory._wait_for_queue()
            while (
                not full_model_cache_active
                and self._weight_cache
                and self._weight_cache_bytes + size > self.weight_cache_limit_bytes
            ):
                evicted_key, (evicted_buffer, evicted_size) = next(
                    iter(self._weight_cache.items())
                )
                # A cached bind group may still reference this buffer. Invalidate
                # bind groups first, but keep the cache entry and byte accounting
                # until the driver confirms that destruction succeeded.
                self._bind_group_cache.clear()
                try:
                    evicted_buffer.destroy()
                except Exception as exc:
                    raise VulkanBackendError(
                        f"Vulkan could not destroy cached weight buffer {evicted_key!r}; "
                        "keeping its allocation reserved"
                    ) from exc
                self._weight_cache.pop(evicted_key)
                self._weight_cache_bytes -= int(evicted_size)
                self._stats["weight_cache_evictions"] += 1
            self._make_device_room(
                size, allow_weight_eviction=not full_model_cache_active
            )
            try:
                buffer = self.device.create_buffer_with_data(
                    data=packed, usage=self.wgpu.BufferUsage.STORAGE,
                    label=f"sifo-cached-{weight_format}-weight",
                )
            except Exception as exc:
                raise VulkanBackendError(
                    f"Vulkan could not allocate cached {weight_format} weights ({size} bytes): {exc}"
                ) from exc
            self._weight_cache[cache_key] = (buffer, size)
            self._weight_cache_bytes += size
            self._record_device_high_water()
            self._record_host_staging(size)
            self._record_transfer("matmul_weight_cached", "upload", size)
            return buffer, None, size

        buffer = self._ensure_scratch(
            "weight", size,
            self.wgpu.BufferUsage.STORAGE | self.wgpu.BufferUsage.COPY_DST,
        )
        return buffer, packed, size

    def matmul_device(
        self,
        left: DeviceTensor,
        right: DeviceTensor | np.ndarray,
        *,
        weight_format: str = "float32",
        output_features: int | None = None,
        cache_key: tuple[Any, ...] | None = None,
    ) -> DeviceTensor:
        """Multiply resident activations by resident or cacheable SQLite weight tiles.

        Passing a NumPy BF16/FP32 tile uploads it directly into a bounded Vulkan
        buffer. When cache_key is supplied, the existing guarded GPU LRU retains
        that buffer across decode steps. No host activation readback is used.
        """
        right_is_tensor = isinstance(right, DeviceTensor)
        lease = (
            self._hold_device_tensor_lifetimes((left, right))
            if right_is_tensor else self._hold_device_tensor_lifetimes((left,))
        )
        with self._lock, lease:
            if getattr(self, "_closed", False):
                raise VulkanBackendError("Vulkan backend is closed")
            if weight_format not in {"float32", "bfloat16", "int8"}:
                raise ValueError("weight_format must be float32, bfloat16, or int8")
            left.require_device(self.device)
            if left.dtype != np.dtype(np.float32) or left.ndim != 2:
                raise ValueError("Vulkan resident MatMul left input must be FP32 [M,K]")
            m, k = map(int, left.shape)

            packed = None
            if right_is_tensor:
                right.require_device(self.device)
                right_buffer = right.buffer
                right_bytes = int(right.nbytes)
                right_dtype = right.dtype
                right_shape = tuple(int(value) for value in right.shape)
            else:
                source = np.asarray(right)
                if source.ndim != 2:
                    raise ValueError("host weight tiles must be matrices [K,N]")
                if weight_format == "float32" and source.dtype != np.dtype(np.float32):
                    raise ValueError("FP32 weight tiles must use float32")
                if weight_format == "bfloat16" and source.dtype != np.dtype(np.uint16):
                    raise ValueError("BF16 weight tiles must use uint16 words")
                if weight_format == "int8" and source.dtype != np.dtype(np.uint16):
                    raise ValueError("INT8 source weight tiles must use BF16 uint16 words")
                right_shape = tuple(int(value) for value in source.shape)
                right_dtype = source.dtype
                right_buffer, packed, right_bytes = self._weight_buffer(
                    cache_key, source, weight_format=weight_format,
                )
                if packed is not None:
                    self.queue.write_buffer(right_buffer, 0, packed)
                    self._record_transfer("matmul_weight_tile", "upload", int(packed.nbytes))

            if weight_format == "float32":
                if right_dtype != np.dtype(np.float32) or len(right_shape) != 2:
                    raise ValueError("FP32 weights must be FP32 [K,N]")
                n = int(right_shape[1])
                if right_shape[0] != k:
                    raise ValueError("resident MatMul K dimensions do not match")
                format_id = 0
            elif weight_format == "bfloat16":
                if right_dtype != np.dtype(np.uint16) or len(right_shape) != 2:
                    raise ValueError("BF16 weights must be uint16 [K,N]")
                n = int(right_shape[1])
                if right_shape[0] != k or (k * n) % 2:
                    raise ValueError("BF16 weight shape is invalid or not word aligned")
                format_id = 1
            else:
                if right_is_tensor:
                    if right_dtype != np.dtype(np.uint32) or len(right_shape) != 1:
                        raise ValueError("resident INT8 weights must be packed uint32 words")
                    if output_features is None or int(output_features) < 1:
                        raise ValueError("resident INT8 MatMul requires positive output_features")
                    n = int(output_features)
                    expected_words = (k * n + 3) // 4 + n
                    if right_shape[0] != expected_words:
                        raise ValueError(
                            f"packed INT8 weight buffer must contain {expected_words} uint32 words"
                        )
                else:
                    n = int(output_features) if output_features is not None else int(right_shape[1])
                    if right_shape != (k, n):
                        raise ValueError("INT8 source weight shape does not match MatMul dimensions")
                format_id = 2

            if m < 1 or n < 1 or k < 1:
                raise ValueError("resident MatMul dimensions must be positive")
            output_bytes = m * n * 4
            if max(left.nbytes, right_bytes, output_bytes) > self.safe_binding_bytes:
                raise VulkanBackendError(
                    "resident MatMul tensor exceeds the safe storage-binding budget; "
                    "use resident tiled MatMul"
                )
            if ((n + 15) // 16 > self._max_workgroups
                    or (m > 1 and (m + 15) // 16 > self._max_workgroups)):
                raise VulkanBackendError("resident MatMul dispatch exceeds Vulkan workgroup limits")

            output = self._tensor_factory.empty(
                (m, n), np.float32, label="sifo-matmul-device-output"
            )
            try:
                params = np.asarray([m, n, k, format_id], dtype=np.uint32)
                params_buffer = self._ensure_scratch(
                    "matmul-device-params", params.nbytes,
                    self.wgpu.BufferUsage.UNIFORM | self.wgpu.BufferUsage.COPY_DST,
                )
                self.queue.write_buffer(params_buffer, 0, params)
                self._stats["parameter_upload_bytes"] += params.nbytes
                self._record_transfer("matmul_params", "upload", params.nbytes)
                bind_group = self.device.create_bind_group(
                    layout=self._pipeline[0],
                    entries=[
                        {"binding": 0, "resource": {"buffer": left.buffer, "offset": 0, "size": left.nbytes}},
                        {"binding": 1, "resource": {"buffer": right_buffer, "offset": 0, "size": right_bytes}},
                        {"binding": 2, "resource": {"buffer": output.buffer, "offset": 0, "size": output.nbytes}},
                        {"binding": 3, "resource": {"buffer": params_buffer, "offset": 0, "size": 16}},
                    ],
                )
                encoder = self.device.create_command_encoder(label="sifo-matmul-device-resident")
                compute_pass = encoder.begin_compute_pass()
                compute_pass.set_pipeline(self._pipeline[3] if m == 1 else self._pipeline[2])
                compute_pass.set_bind_group(0, bind_group)
                if m == 1:
                    compute_pass.dispatch_workgroups((n + 15) // 16, 1, 1)
                else:
                    compute_pass.dispatch_workgroups((n + 15) // 16, (m + 15) // 16, 1)
                compute_pass.end()
                self.queue.submit([encoder.finish()])
                self._stats["dispatches"] += 1
                self._stats["matmul_device_dispatches"] += 1
                self._stats["device_tensor_dispatches"] += 1
                self._stats["device_tensor_input_bytes"] += left.nbytes + right_bytes
                self._stats["device_tensor_output_bytes"] += output.nbytes
                return output
            except Exception as exc:
                output.close()
                if isinstance(exc, (DeviceTensorError, VulkanBackendError, ValueError, TypeError)):
                    raise
                raise VulkanBackendError(f"resident Vulkan MatMul dispatch failed: {exc}") from exc

    def matmul_device_tiled(
        self,
        left: DeviceTensor,
        weight_tiles: tuple[DeviceTensor, ...] | list[DeviceTensor],
        *,
        weight_format: str = "float32",
        output_features: int | None = None,
    ) -> tuple[DeviceTensor, ...]:
        """Project against ordered resident weight-column tiles.

        Each returned tensor is one contiguous output-column shard. Both the
        activation and every weight tile remain device-resident; this method
        never stages tensor payloads through host memory or reads outputs back.
        The caller owns and must close the returned output tensors.
        """
        left.require_device(self.device)
        if left.dtype != np.dtype(np.float32) or left.ndim != 2:
            raise ValueError("Vulkan tiled MatMul left input must be FP32 [M,K]")
        tiles = tuple(weight_tiles)
        if not tiles:
            raise ValueError("Vulkan tiled MatMul requires at least one weight tile")
        if weight_format not in {"float32", "bfloat16"}:
            raise ValueError("resident tiled MatMul currently supports float32 and bfloat16 weights")
        k = int(left.shape[1])
        total_columns = 0
        for index, tile in enumerate(tiles):
            tile.require_device(self.device)
            expected_dtype = np.dtype(np.float32 if weight_format == "float32" else np.uint16)
            if tile.dtype != expected_dtype or tile.ndim != 2:
                raise ValueError(
                    f"resident weight tile {index} must be {expected_dtype} [K,N]"
                )
            if int(tile.shape[0]) != k or int(tile.shape[1]) < 1:
                raise ValueError(f"resident weight tile {index} has incompatible dimensions")
            if tile.nbytes > self.safe_binding_bytes:
                raise VulkanBackendError(
                    f"resident weight tile {index} exceeds the safe storage-binding budget"
                )
            total_columns += int(tile.shape[1])
        if output_features is not None and total_columns != int(output_features):
            raise ValueError(
                f"resident tiled MatMul covers {total_columns} columns, expected {int(output_features)}"
            )

        outputs: list[DeviceTensor] = []
        try:
            for tile in tiles:
                outputs.append(
                    self.matmul_device(left, tile, weight_format=weight_format)
                )
            self._stats["matmul_tiled_device_dispatches"] = (
                self._stats.get("matmul_tiled_device_dispatches", 0) + len(outputs)
            )
            self._stats["matmul_tiled_device_columns"] = (
                self._stats.get("matmul_tiled_device_columns", 0) + total_columns
            )
            return tuple(outputs)
        except Exception:
            for output in outputs:
                output.close()
            raise

    def matmul(
        self, left: np.ndarray | DeviceTensor, right: np.ndarray | DeviceTensor
    ) -> np.ndarray | DeviceTensor:
        """Compute FP32 A @ B; preserve DeviceTensor inputs and outputs on GPU."""
        if isinstance(left, DeviceTensor) or isinstance(right, DeviceTensor):
            if not isinstance(left, DeviceTensor) or not isinstance(right, DeviceTensor):
                raise TypeError("Vulkan MatMul requires both inputs to be DeviceTensor or both to be NumPy")
            return self.matmul_device(left, right, weight_format="float32")
        return self._matmul(left, right, cache_key=None, weight_format="float32")

    def matmul_weighted(
        self,
        left: np.ndarray,
        right: np.ndarray,
        *,
        cache_key: tuple[Any, ...],
        cache_model_bytes: int | None = None,
    ) -> np.ndarray:
        """Compute FP32 A @ B with whole-model cache admission."""
        return self._matmul_weighted(
            left, right, cache_key=cache_key,
            cache_model_bytes=cache_model_bytes, weight_format="float32",
        )

    def matmul_bf16_weighted(
        self,
        left: np.ndarray,
        right: np.ndarray,
        *,
        cache_key: tuple[Any, ...],
        cache_model_bytes: int | None = None,
    ) -> np.ndarray:
        """Compute FP32 A @ BF16 B, unpacking BF16 on GPU and accumulating FP32."""
        if np.asarray(right).dtype != np.uint16:
            raise ValueError("BF16 weight matrices must be encoded as uint16 words")
        return self._matmul_weighted(
            left, right, cache_key=cache_key,
            cache_model_bytes=cache_model_bytes, weight_format="bfloat16",
        )

    def matmul_int8_weighted(
        self,
        left: np.ndarray,
        right: np.ndarray,
        *,
        cache_key: tuple[Any, ...],
        cache_model_bytes: int | None = None,
    ) -> np.ndarray:
        """Compute FP32 A @ BF16 B using cached per-output-channel INT8 weights."""
        if np.asarray(right).dtype != np.uint16:
            raise ValueError("INT8 Vulkan quantization requires BF16 source words")
        return self._matmul_weighted(
            left, right, cache_key=cache_key,
            cache_model_bytes=cache_model_bytes, weight_format="int8",
        )

    def _int8_cache_tile_keys(
        self,
        cache_key: tuple[Any, ...],
        weight_shape: tuple[int, int],
        *,
        left_rows: int,
    ) -> tuple[tuple[Any, ...], ...]:
        k, n = (int(weight_shape[0]), int(weight_shape[1]))
        if k < 1 or n < 1 or left_rows < 1:
            return ()
        input_row_bytes = k * 4
        minimum_weight_bytes = ((k + 3) // 4) * 4 + 4
        if (
            input_row_bytes > self.safe_binding_bytes
            or minimum_weight_bytes > self.safe_binding_bytes
            or self.safe_binding_bytes < 4
        ):
            return ()
        row_tile = min(
            left_rows, self.safe_binding_bytes // input_row_bytes,
            self.safe_binding_bytes // 4,
            self._max_workgroups * 16, 512,
        )
        if row_tile < 1:
            return ()
        row_count = min(left_rows, row_tile)
        max_by_weight = max(1, (self.safe_binding_bytes - 3) // (k + 4))
        max_by_output = self.safe_binding_bytes // (row_count * 4)
        # Both matvec and matmul dispatch one workgroup per 16 output columns.
        # Bound rows and columns so every dispatched dimension stays within Vulkan limits.
        max_by_dispatch = self._max_workgroups * 16
        max_cols = max(1, min(n, max_by_weight, max_by_output, max_by_dispatch))
        return tuple(
            (
                *cache_key, start, min(n, start + max_cols),
                (k, min(max_cols, n - start)), "int8",
            )
            for start in range(0, n, max_cols)
        )

    def _resident_bf16_tiles(
        self, cache_key: tuple[Any, ...], weight_shape: tuple[int, int]
    ) -> tuple[tuple[int, int, Any, int], ...]:
        """Find contiguous cached BF16 device tiles, independent of batch row count."""
        k, n = map(int, weight_shape)
        if not cache_key or k < 1 or n < 1:
            return ()
        prefix = tuple(cache_key)
        found: list[tuple[int, int, Any, int]] = []
        for stored_key, (buffer, size) in self._weight_cache.items():
            if (
                len(stored_key) != len(prefix) + 4
                or stored_key[:len(prefix)] != prefix
                or stored_key[-1] != "bfloat16"
            ):
                continue
            start, stop = stored_key[len(prefix)], stored_key[len(prefix) + 1]
            shape = stored_key[-2]
            if (
                not isinstance(start, int) or not isinstance(stop, int)
                or not isinstance(shape, tuple) or len(shape) != 2
                or shape[0] != k or shape[1] != stop - start
                or start < 0 or stop <= start or stop > n
            ):
                continue
            found.append((start, stop, buffer, int(size)))
        found.sort(key=lambda item: item[0])
        cursor = 0
        for start, stop, _, _ in found:
            if start != cursor:
                return ()
            cursor = stop
        return tuple(found) if cursor == n else ()

    def has_cached_bf16_weight_tile(
        self,
        cache_key: tuple[Any, ...],
        weight_shape: tuple[int, int],
    ) -> bool:
        """Check one exact BF16 tile without reading or materializing its SQLite source."""
        if not isinstance(cache_key, tuple) or not cache_key:
            return False
        try:
            shape = tuple(int(value) for value in weight_shape)
        except (TypeError, ValueError):
            return False
        if len(shape) != 2 or any(value < 1 for value in shape):
            return False
        stored_key = (*cache_key, shape, "bfloat16")
        with self._lock:
            return stored_key in self._weight_cache

    def has_cached_bf16_weight(
        self,
        cache_key: tuple[Any, ...],
        weight_shape: tuple[int, int],
        *,
        left_rows: int = 1,
    ) -> bool:
        """Check whether all requested BF16 columns are already resident on Vulkan."""
        if not isinstance(cache_key, tuple) or not cache_key:
            return False
        with self._lock:
            policy = self._model_cache_policy.get((cache_key[0], "bfloat16"))
            if policy is None or not policy[1]:
                return False
            return bool(self._resident_bf16_tiles(cache_key, weight_shape))

    def matmul_bf16_cached(
        self,
        left: np.ndarray,
        weight_shape: tuple[int, int],
        *,
        cache_key: tuple[Any, ...],
    ) -> np.ndarray | None:
        """Dispatch using resident BF16 buffers, without reading weights from SQLite."""
        with self._lock:
            tiles = self._resident_bf16_tiles(cache_key, weight_shape)
            if not tiles:
                return None
            a = np.ascontiguousarray(left, dtype=np.float32)
            if a.ndim != 2 or a.shape[1] != int(weight_shape[0]):
                raise ValueError("cached BF16 projection input shape mismatch")
            max_cols = max(stop - start for start, stop, _, _ in tiles)
            row_tile = min(
                a.shape[0],
                self.safe_binding_bytes // max(1, a.shape[1] * 4),
                self.safe_binding_bytes // max(1, max_cols * 4),
                self._max_workgroups * 16,
            )
            if row_tile < 1:
                raise VulkanBackendError("Vulkan cached BF16 output cannot fit one row")
            output = np.empty((a.shape[0], int(weight_shape[1])), dtype=np.float32)
            for row_start in range(0, a.shape[0], row_tile):
                row_end = min(a.shape[0], row_start + row_tile)
                a_tile = np.ascontiguousarray(a[row_start:row_end])
                for col_start, col_end, buffer, size in tiles:
                    result = self._dispatch_tile(
                        a_tile, buffer, col_end - col_start, size,
                        weight_data=None, weight_format="bfloat16",
                    )
                    output[row_start:row_end, col_start:col_end] = result
            self._stats["weight_cache_hits"] += len(tiles)
            return output

    def has_cached_int8_weight(
        self,
        cache_key: tuple[Any, ...],
        weight_shape: tuple[int, int],
        *,
        left_rows: int = 1,
    ) -> bool:
        """Check that every INT8 column tile is resident before skipping host reads."""
        if not isinstance(cache_key, tuple) or not cache_key:
            return False
        with self._lock:
            policy = self._model_cache_policy.get((cache_key[0], "int8"))
            if policy is None or not policy[1]:
                return False
            keys = self._int8_cache_tile_keys(
                cache_key, weight_shape, left_rows=left_rows
            )
            return bool(keys) and all(key in self._weight_cache for key in keys)

    def matmul_int8_cached(
        self,
        left: np.ndarray,
        weight_shape: tuple[int, int],
        *,
        cache_key: tuple[Any, ...],
    ) -> np.ndarray | None:
        """Run resident INT8 tiles atomically; return None if an LRU race evicted one."""
        with self._lock:
            if not self.has_cached_int8_weight(
                cache_key, weight_shape, left_rows=int(np.asarray(left).shape[0])
            ):
                return None
            # Keep the residency check and dispatch under the same re-entrant
            # lock so another request cannot evict a tile before it is bound.
            # This shape-only view is safe only while every cache tile is pinned
            # by the backend lock for the duration of _matmul.
            dummy = np.broadcast_to(np.zeros(1, dtype=np.uint16), weight_shape)
            return self._matmul(
                left, dummy, cache_key=cache_key, weight_format="int8"
            )

    @staticmethod
    def _is_weight_cache_pressure(exc: VulkanBackendError) -> bool:
        message = str(exc).casefold()
        if "exceeds the guarded device-buffer budget" in message:
            return True
        if "actual packed model weights exceed" in message:
            return True
        return "could not allocate " in message and "scratch buffer" in message or (
            "could not allocate cached " in message
        )

    def _demote_resident_model_weights(self, model_key: tuple[Any, ...]) -> None:
        """Release a model's persistent weight cache so the same GPU can stream tiles."""
        model_name = str(model_key[0])
        base_name = model_name[:-6] if model_name.endswith(":vocab") else model_name
        related_names = {base_name, base_name + ":vocab"}
        for policy_key, (size, _) in tuple(self._model_cache_policy.items()):
            if str(policy_key[0]) in related_names:
                # Stop future cache admission even if a driver refuses to
                # destroy one of the existing buffers.
                self._model_cache_policy[policy_key] = (size, False)
        keys_to_demote = [
            cached_key for cached_key in self._weight_cache
            if cached_key and str(cached_key[0]) in related_names
        ]
        if keys_to_demote:
            self._tensor_factory._wait_for_queue()
        # Bind groups hold references to old device buffers. Invalidate them
        # before retirement, but retain each cache entry and its byte
        # reservation until buffer.destroy() has completed successfully.
        self._bind_group_cache.clear()
        for cached_key in keys_to_demote:
            buffer, size = self._weight_cache[cached_key]
            try:
                buffer.destroy()
            except Exception as exc:
                raise VulkanBackendError(
                    f"Vulkan could not destroy cached weight buffer {cached_key!r}; "
                    "keeping its allocation reserved"
                ) from exc
            self._weight_cache.pop(cached_key)
            self._weight_cache_bytes -= int(size)
            self._stats["weight_cache_evictions"] += 1
            self._stats["device_budget_evictions"] += 1

    def _matmul_weighted(
        self,
        left: np.ndarray,
        right: np.ndarray,
        *,
        cache_key: tuple[Any, ...],
        cache_model_bytes: int | None,
        weight_format: str,
    ) -> np.ndarray:
        if not isinstance(cache_key, tuple) or not cache_key:
            raise ValueError("cache_key must be a non-empty tuple")
        if cache_model_bytes is not None and cache_model_bytes < 0:
            raise ValueError("cache_model_bytes cannot be negative")
        # Cache admission is shared by concurrent model requests. Serialize
        # policy creation with cache use so each model/format has one decision.
        with self._lock:
            model_key = (cache_key[0], weight_format)
            policy = self._model_cache_policy.get(model_key)
            if policy is None:
                admitted = (
                    cache_model_bytes is None
                    or (
                        self.weight_cache_limit_bytes > 0
                        and cache_model_bytes <= self.weight_cache_limit_bytes
                    )
                )
                self._model_cache_policy[model_key] = (cache_model_bytes, admitted)
                counter = "model_cache_admissions" if admitted else "model_cache_bypasses"
                self._stats[counter] += 1
            else:
                previous_size, admitted = policy
                if cache_model_bytes is not None and previous_size is not None and cache_model_bytes != previous_size:
                    raise VulkanBackendError(
                        f"projection cache size changed for model {model_key[0]!r}"
                    )
            selected_key = cache_key if admitted else None
            try:
                return self._matmul(
                    left, right, cache_key=selected_key, weight_format=weight_format
                )
            except VulkanBackendError as exc:
                # The free-memory probe is only a startup snapshot. Another
                # process can allocate GPU memory later, or the packed working
                # set can exceed the estimate. If residency caused the failure,
                # demote model weights and retry through the reusable tile path.
                # Compute stays on Vulkan; only persistent weight caching ends.
                if not admitted or not self._is_weight_cache_pressure(exc):
                    raise
                self._demote_resident_model_weights(model_key)
                self._model_cache_policy[model_key] = (cache_model_bytes, False)
                self._stats["model_cache_bypasses"] += 1
                self._stats["model_cache_runtime_fallbacks"] += 1
                return self._matmul(
                    left, right, cache_key=None, weight_format=weight_format
                )

    def _matmul(
        self,
        left: np.ndarray,
        right: np.ndarray,
        *,
        cache_key: tuple[Any, ...] | None,
        weight_format: str,
    ) -> np.ndarray:
        # Shared scratch buffers and the wgpu queue are serialized across requests.
        with self._lock:
            if self._closed:
                raise VulkanBackendError("Vulkan backend is closed")
            a = np.ascontiguousarray(left, dtype=np.float32)
            b = np.asarray(right)
            expected_dtype = np.float32 if weight_format == "float32" else np.uint16
            if b.dtype != expected_dtype:
                raise ValueError(
                    f"{weight_format} Vulkan weights must have dtype {np.dtype(expected_dtype)}"
                )
            if a.ndim != 2 or b.ndim != 2 or a.shape[1] != b.shape[0]:
                raise ValueError(f"matmul shape mismatch: {a.shape} @ {b.shape}")
            m, k = a.shape
            _, n = b.shape
            if not m or not n or not k:
                return np.zeros((m, n), dtype=np.float32)

            input_row_bytes = k * 4
            if input_row_bytes > self.safe_binding_bytes:
                raise VulkanBackendError(
                    f"one FP32 input row requires {input_row_bytes} bytes, "
                    f"binding budget is {self.safe_binding_bytes}"
                )
            row_tile = min(
                m,
                self.safe_binding_bytes // input_row_bytes,
                self.safe_binding_bytes // 4,
                self._max_workgroups * 16,
                512 if weight_format == "int8" else m,
            )
            if row_tile < 1:
                raise VulkanBackendError(
                    "Vulkan output binding limit cannot hold one FP32 output row"
                )
            weight_item_bytes = (
                4 if weight_format == "float32" else 1 if weight_format == "int8" else 2
            )
            minimum_weight_bytes = (
                k * 4 if weight_format == "float32"
                else ((k + 3) // 4) * 4 + 4 if weight_format == "int8"
                else ((k + 1) // 2) * 4
            )
            if minimum_weight_bytes > self.safe_binding_bytes:
                raise VulkanBackendError(
                    "Vulkan storage binding limit cannot hold one output-column weight tile: "
                    f"need {minimum_weight_bytes} bytes, limit is {self.safe_binding_bytes}"
                )
            output = np.empty((m, n), dtype=np.float32)
            for row_start in range(0, m, row_tile):
                row_end = min(m, row_start + row_tile)
                a_tile = np.ascontiguousarray(a[row_start:row_end])
                row_count = row_end - row_start
                if weight_format == "float32":
                    max_by_weight = self.safe_binding_bytes // input_row_bytes
                elif weight_format == "int8":
                    max_by_weight = max(1, (self.safe_binding_bytes - 3) // (k + 4))
                else:
                    max_by_weight = max(1, (self.safe_binding_bytes // 4) * 2 // k)
                max_by_output = self.safe_binding_bytes // (row_count * 4)
                # Both matvec and matmul dispatch one workgroup per 16 output columns.
                # Bound rows and columns so every dispatched dimension stays within Vulkan limits.
                max_by_dispatch = self._max_workgroups * 16
                max_cols = max(1, min(n, max_by_weight, max_by_output, max_by_dispatch))
                for col_start in range(0, n, max_cols):
                    col_end = min(n, col_start + max_cols)
                    weight_view = b[:, col_start:col_end]
                    tile_key = None if cache_key is None else (*cache_key, col_start, col_end)
                    weight_buffer, upload_data, tile_bytes = self._weight_buffer(
                        tile_key, weight_view, weight_format=weight_format,
                    )
                    logical_bytes = k * (col_end - col_start) * weight_item_bytes
                    if weight_format == "float32":
                        expected_bytes = logical_bytes
                    elif weight_format == "int8":
                        expected_bytes = ((logical_bytes + 3) // 4) * 4 + (col_end - col_start) * 4
                    else:
                        expected_bytes = ((logical_bytes + 3) // 4) * 4
                    if tile_bytes != expected_bytes:
                        raise VulkanBackendError("invalid packed weight-buffer size")
                    product = self._dispatch_tile(
                        a_tile, weight_buffer, col_end - col_start, tile_bytes,
                        weight_data=upload_data, weight_format=weight_format,
                    )
                    output[row_start:row_end, col_start:col_end] = product
            return output

    def _get_bind_group(
        self,
        a_buffer: Any,
        b_buffer: Any,
        c_buffer: Any,
        params_buffer: Any,
        *,
        a_bytes: int,
        b_bytes: int,
        c_bytes: int,
    ) -> Any:
        """Reuse bind groups while the underlying GPU buffers and ranges match."""
        key = (
            id(a_buffer), id(b_buffer), id(c_buffer), id(params_buffer),
            int(a_bytes), int(b_bytes), int(c_bytes),
        )
        cached = self._bind_group_cache.pop(key, None)
        if cached is not None:
            self._bind_group_cache[key] = cached
            self._stats["bind_group_hits"] += 1
            return cached

        self._stats["bind_group_misses"] += 1
        bind_group = self.device.create_bind_group(
            layout=self._pipeline[0],
            entries=[
                {"binding": 0, "resource": {"buffer": a_buffer, "offset": 0, "size": a_bytes}},
                {"binding": 1, "resource": {"buffer": b_buffer, "offset": 0, "size": b_bytes}},
                {"binding": 2, "resource": {"buffer": c_buffer, "offset": 0, "size": c_bytes}},
                {"binding": 3, "resource": {"buffer": params_buffer, "offset": 0, "size": 16}},
            ],
        )
        self._bind_group_cache[key] = bind_group
        while len(self._bind_group_cache) > self._bind_group_cache_limit:
            self._bind_group_cache.popitem(last=False)
        return bind_group

    def _dispatch_tile(
        self,
        a: np.ndarray,
        b_buffer: Any,
        n: int,
        b_bytes: int,
        *,
        weight_data: np.ndarray | None = None,
        weight_format: str = "float32",
    ) -> np.ndarray:
        m, k = a.shape
        if weight_format == "float32":
            expected_bytes = k * n * 4
        elif weight_format == "int8":
            expected_bytes = ((k * n + 3) // 4) * 4 + n * 4
        else:
            expected_bytes = ((k * n + 1) // 2) * 4
        if n < 1 or b_bytes != expected_bytes:
            raise VulkanBackendError("invalid Vulkan weight-buffer dimensions")
        output_bytes = m * n * 4
        wgpu = self.wgpu
        try:
            a_buffer = self._ensure_scratch(
                "input", a.nbytes,
                wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_DST,
            )
            c_buffer = self._ensure_scratch(
                "output", output_bytes,
                wgpu.BufferUsage.STORAGE | wgpu.BufferUsage.COPY_SRC,
            )
            params_buffer = self._ensure_scratch(
                "params", 16,
                wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST,
            )
            self.queue.write_buffer(a_buffer, 0, a)
            self._record_transfer("matmul", "upload", a.nbytes)
            if weight_data is None:
                self._record_host_staging(a.nbytes)
            if weight_data is not None:
                self.queue.write_buffer(b_buffer, 0, weight_data)
                self._record_transfer("matmul_weight_tiled", "upload", weight_data.nbytes)
                self._record_host_staging(a.nbytes + weight_data.nbytes)
            format_id = {"float32": 0, "bfloat16": 1, "int8": 2}[weight_format]
            params = np.asarray([m, n, k, format_id], dtype=np.uint32)
            self.queue.write_buffer(params_buffer, 0, params)
            self._stats["parameter_upload_bytes"] += params.nbytes
            self._record_transfer("matmul_params", "upload", params.nbytes)
            bind_group = self._get_bind_group(
                a_buffer, b_buffer, c_buffer, params_buffer,
                a_bytes=a.nbytes, b_bytes=b_bytes, c_bytes=output_bytes,
            )
            encoder = self.device.create_command_encoder(label="sifo-matmul")
            compute_pass = encoder.begin_compute_pass()
            vector_mode = m == 1
            compute_pass.set_pipeline(self._pipeline[3] if vector_mode else self._pipeline[2])
            compute_pass.set_bind_group(0, bind_group)
            if vector_mode:
                compute_pass.dispatch_workgroups((n + 15) // 16, 1, 1)
            else:
                compute_pass.dispatch_workgroups((n + 15) // 16, (m + 15) // 16, 1)
            compute_pass.end()
            self.queue.submit([encoder.finish()])
            wait_started = perf_counter()
            raw = self.queue.read_buffer(c_buffer, 0, output_bytes)
            self._record_queue_wait("matmul", wait_started)
            self._stats["dispatches"] += 1
            self._record_transfer("matmul", "readback", output_bytes)
            return np.frombuffer(raw, dtype=np.float32).reshape(m, n)
        except VulkanBackendError:
            raise
        except Exception as exc:
            raise VulkanBackendError(
                f"Vulkan matmul dispatch failed for {m}x{k} @ {k}x{n}: {exc}"
            ) from exc

    def benchmark_batch_one(
        self,
        *,
        hidden_size: int,
        model_projection_bytes: int,
        repeats: int = 3,
        weight_format: str = "bfloat16",
    ) -> dict[str, float | bool | str]:
        """Compare real batch-1 Vulkan and NumPy matvec costs before auto-selecting.

        The benchmark uses BF16 weights and passes the *complete model*
        projection working-set size to the cache admission policy. Therefore
        it measures repeated weight uploads when the full model cannot fit,
        and a warm cached-weight path only when the configured GPU cache can
        actually admit the model. A numerical check is mandatory before the
        result may be used for backend selection.
        """
        if hidden_size < 1 or model_projection_bytes < 0 or repeats < 1:
            raise ValueError("benchmark dimensions, model bytes and repeats are invalid")
        if weight_format not in {"bfloat16", "int8"}:
            raise ValueError("benchmark weight_format must be bfloat16 or int8")

        output_size = min(8192, max(hidden_size, hidden_size * 4))
        rng = np.random.default_rng(20261228)
        left = rng.standard_normal((1, hidden_size), dtype=np.float32)
        source = rng.standard_normal((hidden_size, output_size), dtype=np.float32)
        source_bits = source.view(np.uint32)
        words = (
            source_bits + np.uint32(0x7FFF) + ((source_bits >> 16) & np.uint32(1))
        ).astype(np.uint32)
        bf16 = (words >> 16).astype(np.uint16)
        reference_weights = (
            bf16.astype(np.uint32) << np.uint32(16)
        ).view(np.float32)
        expected = np.matmul(left, reference_weights)
        cache_key = ("__sifo_startup_benchmark__", hidden_size, output_size)

        def run_gpu():
            method = (
                self.matmul_int8_weighted if weight_format == "int8"
                else self.matmul_bf16_weighted
            )
            return method(
                left, bf16,
                cache_key=cache_key,
                cache_model_bytes=model_projection_bytes,
            )

        # Compile the pipeline, populate a possible persistent weight entry,
        # and reject a broken/incorrect adapter before choosing it.
        warm_output = run_gpu()
        tolerance = (2e-2, 5e-2) if weight_format == "int8" else (5e-3, 5e-3)
        if not np.allclose(warm_output, expected, rtol=tolerance[0], atol=tolerance[1]):
            raise VulkanBackendError(
                f"Vulkan {weight_format} batch-1 benchmark failed numerical comparison with NumPy"
            )

        gpu_samples = []
        for _ in range(repeats):
            started = perf_counter()
            actual = run_gpu()
            gpu_samples.append(perf_counter() - started)
            if not np.allclose(actual, expected, rtol=tolerance[0], atol=tolerance[1]):
                raise VulkanBackendError(
                    f"Vulkan {weight_format} batch-1 benchmark produced inconsistent numerical output"
                )

        # Warm NumPy's BLAS path separately, then compare medians rather than
        # trusting one noisy timing sample.
        np.matmul(left, reference_weights)
        cpu_samples = []
        for _ in range(repeats):
            started = perf_counter()
            np.matmul(left, reference_weights)
            cpu_samples.append(perf_counter() - started)

        gpu_seconds = float(median(gpu_samples))
        cpu_seconds = float(median(cpu_samples))
        selected = gpu_seconds <= cpu_seconds * 1.05

        # The benchmark's matrix is temporary. Do not leave it occupying
        # device memory for the actual model session.
        with self._lock:
            # A narrow storage-binding limit may split this temporary matrix
            # into multiple cached column tiles. Remove every tile and bind
            # group that still references those disposable startup buffers.
            disposable_keys = [
                full_key for full_key in self._weight_cache
                if full_key[:len(cache_key)] == cache_key
            ]
            if disposable_keys:
                self._tensor_factory._wait_for_queue()
            for full_key in disposable_keys:
                cached = self._weight_cache.pop(full_key)
                self._weight_cache_bytes -= int(cached[1])
                try:
                    cached[0].destroy()
                except Exception:
                    pass
            self._bind_group_cache.clear()
            self._model_cache_policy.pop((cache_key[0], weight_format), None)

        return {
            "selected": bool(selected),
            "gpu_seconds": gpu_seconds,
            "cpu_seconds": cpu_seconds,
            "gpu_tokens_per_second_estimate": 1.0 / max(gpu_seconds, 1e-12),
            "cpu_tokens_per_second_estimate": 1.0 / max(cpu_seconds, 1e-12),
            "reason": (
                "Vulkan passed correctness and is within 5% of or faster than NumPy"
                if selected
                else "Vulkan is more than 5% slower than NumPy on this device"
            ),
        }

    def cache_stats(self) -> dict[str, int]:
        with self._lock:
            return {
                **self._stats,
                "weight_cache_bytes": int(self._weight_cache_bytes),
                "weight_cache_limit_bytes": int(self.weight_cache_limit_bytes),
                "scratch_buffer_bytes": int(sum(size for _, size in self._scratch_buffers.values())),
                "device_buffer_bytes": self._device_buffer_bytes(),
                "resident_tensor_bytes": int(self._resident_tensor_bytes),
                "peak_device_buffer_bytes": int(self._stats.get("peak_device_buffer_bytes", 0)),
                "peak_host_staging_bytes": int(self._stats.get("peak_host_staging_bytes", 0)),
                "host_kv_bytes": int(self._stats.get("host_kv_bytes", 0)),
                "peak_host_kv_bytes": int(self._stats.get("peak_host_kv_bytes", 0)),
                "device_memory_budget_bytes": int(self.device_memory_budget_bytes),
                "device_memory_available_bytes_at_start": int(self.device_memory_available_bytes),
                "device_allocation_limit_bytes": int(self.device_allocation_limit_bytes),
                "device_memory_reserve_bytes": int(self.device_memory_reserve_bytes),
            }

    def close(self) -> None:
        """Release GPU resources, preserving failed allocations for a safe retry.

        Shutdown is terminal for dispatch as soon as it starts. A failed buffer
        or device destruction is surfaced to the caller; its allocation remains
        tracked and a later close() retries only the resources not yet retired.
        """
        with self._close_lock:
            with self._lock:
                if self._close_complete:
                    return
                self._closed = True

            # Close the factory submission gate before waiting for queue idle.
            # If this fails, the factory re-opens itself and backend shutdown
            # may be retried without losing its live tensor handles.
            if not self._factory_closed:
                try:
                    self._tensor_factory.close()
                except Exception:
                    # A queue-wait or buffer-retirement failure re-opens the
                    # factory and permits a retry. An accounting callback
                    # failure can occur after every tensor buffer was retired;
                    # in that case the factory stays closed and backend
                    # dispatch must stay closed too.
                    if not getattr(self._tensor_factory, "_closed", False):
                        with self._lock:
                            self._closed = False
                    else:
                        self._factory_closed = True
                    raise
                self._factory_closed = True

            with self._lock:
                resident_bytes = int(self._resident_tensor_bytes)
            if resident_bytes:
                raise VulkanBackendError(
                    "Vulkan backend shutdown has unreleased DeviceTensor "
                    f"accounting ({resident_bytes} bytes); refusing to destroy "
                    "the device while resident allocations remain tracked"
                )

            failures = []
            retired_any = False
            with self._lock:
                weight_items = tuple(self._weight_cache.items())
                scratch_items = tuple(self._scratch_buffers.items())

            for key, (buffer, size) in weight_items:
                try:
                    buffer.destroy()
                except Exception as exc:
                    failures.append(f"cached weight {key!r}: {exc}")
                    continue
                with self._lock:
                    current = self._weight_cache.get(key)
                    if current is not None and current[0] is buffer:
                        self._weight_cache.pop(key)
                        self._weight_cache_bytes -= int(size)
                        retired_any = True

            for name, (buffer, size) in scratch_items:
                try:
                    buffer.destroy()
                except Exception as exc:
                    failures.append(f"scratch buffer {name!r}: {exc}")
                    continue
                with self._lock:
                    current = self._scratch_buffers.get(name)
                    if current is not None and current[0] is buffer:
                        self._scratch_buffers.pop(name)
                        retired_any = True

            if retired_any:
                with self._lock:
                    # Bind groups can retain references to any retired buffer.
                    self._bind_group_cache.clear()

            if failures:
                raise VulkanBackendError(
                    "Vulkan backend shutdown could not retire all GPU buffers; "
                    "failed allocations remain accounted and close() may be retried: "
                    + "; ".join(failures)
                )

            with self._lock:
                remaining = (
                    self._weight_cache_bytes
                    + sum(size for _, size in self._scratch_buffers.values())
                )
            if remaining:
                raise VulkanBackendError(
                    "Vulkan backend shutdown left tracked GPU allocations: "
                    f"{remaining} bytes"
                )

            try:
                self.device.destroy()
            except Exception as exc:
                raise VulkanBackendError(
                    f"Vulkan device destruction failed; close() may be retried: {exc}"
                ) from exc

            with self._lock:
                self._bind_group_cache.clear()
                self._close_complete = True



_RMS_NORM_WGSL = r"""
struct Params { width: u32, rows: u32, eps_bits: u32, pad: u32 };
@group(0) @binding(0) var<storage, read> x: array<f32>;
@group(0) @binding(1) var<storage, read> w: array<f32>;
@group(0) @binding(2) var<storage, read_write> y: array<f32>;
@group(0) @binding(3) var<uniform> p: Params;
var<workgroup> partial: array<f32, 256>;
@compute @workgroup_size(256)
fn main(
    @builtin(workgroup_id) group: vec3<u32>,
    @builtin(local_invocation_id) local: vec3<u32>
) {
    let row = group.x;
    let lane = local.x;
    if (row >= p.rows) { return; }
    let base = row * p.width;
    var sum = 0.0;
    for (var i = lane; i < p.width; i = i + 256u) {
        let v = x[base + i];
        sum = sum + v * v;
    }
    partial[lane] = sum;
    workgroupBarrier();
    var stride = 128u;
    loop {
        if (stride == 0u) { break; }
        if (lane < stride) {
            partial[lane] = partial[lane] + partial[lane + stride];
        }
        workgroupBarrier();
        stride = stride >> 1u;
    }
    let eps = bitcast<f32>(p.eps_bits);
    let inv = inverseSqrt(partial[0] / f32(p.width) + eps);
    for (var i = lane; i < p.width; i = i + 256u) {
        y[base + i] = x[base + i] * inv * w[i];
    }
}
"""

_SILU_WGSL = r"""
struct Params { count: u32, pad: u32 };
@group(0) @binding(0) var<storage, read> x: array<f32>;
@group(0) @binding(1) var<storage, read_write> y: array<f32>;
@group(0) @binding(2) var<uniform> p: Params;
@compute @workgroup_size(256)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = gid.x;
    if (i >= p.count) { return; }
    let v = clamp(x[i], -80.0, 80.0);
    y[i] = x[i] / (1.0 + exp(-v));
}
"""

_BINARY_WGSL = r"""
struct Params { count: u32, broadcast: u32, right_count: u32, operation: u32 };
@group(0) @binding(0) var<storage, read> a: array<f32>;
@group(0) @binding(1) var<storage, read> b: array<f32>;
@group(0) @binding(2) var<storage, read_write> y: array<f32>;
@group(0) @binding(3) var<uniform> p: Params;
@compute @workgroup_size(256)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = gid.x;
    if (i >= p.count) { return; }
    let j = select(i, i % p.right_count, p.broadcast != 0u);
    if (p.operation == 0u) {
        y[i] = a[i] + b[j];
    } else {
        y[i] = a[i] * b[j];
    }
}
"""

_ROPE_WGSL = r"""
struct Params {
    q_count: u32, k_count: u32, q_heads: u32, k_heads: u32,
    dim: u32, start_position: u32, factor_bits: u32, pad: u32
};
@group(0) @binding(0) var<storage, read> q: array<f32>;
@group(0) @binding(1) var<storage, read> k: array<f32>;
@group(0) @binding(2) var<storage, read> freq: array<f32>;
@group(0) @binding(3) var<storage, read_write> q_out: array<f32>;
@group(0) @binding(4) var<storage, read_write> k_out: array<f32>;
@group(0) @binding(5) var<uniform> p: Params;

fn rope_value(index: u32, heads: u32, is_query: bool) -> f32 {
    let dim_index = index % p.dim;
    let half = p.dim / 2u;
    let token = index / (heads * p.dim);
    let paired = select(dim_index - half, dim_index + half, dim_index < half);
    let pair_index = index - dim_index + paired;
    var original = 0.0;
    var paired_value = 0.0;
    if (is_query) {
        original = q[index];
        paired_value = q[pair_index];
    } else {
        original = k[index];
        paired_value = k[pair_index];
    }
    let rotated = select(paired_value, -paired_value, dim_index < half);
    let angle = freq[dim_index % half] * f32(p.start_position + token);
    let factor = bitcast<f32>(p.factor_bits);
    return original * cos(angle) * factor + rotated * sin(angle) * factor;
}

@compute @workgroup_size(256)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    let i = gid.x;
    if (i < p.q_count) { q_out[i] = rope_value(i, p.q_heads, true); }
    if (i < p.k_count) { k_out[i] = rope_value(i, p.k_heads, false); }
}
"""

_ATTENTION_WGSL = r"""
struct Params {
    q_tokens: u32, k_tokens: u32, q_heads: u32, kv_heads: u32,
    dim: u32, query_start: u32, key_start: u32, window: u32,
    cache_mode: u32, cache_start_slot: u32, capacity: u32, pad: u32
};
@group(0) @binding(0) var<storage, read> q: array<f32>;
@group(0) @binding(1) var<storage, read> k: array<u32>;
@group(0) @binding(2) var<storage, read> v: array<u32>;
@group(0) @binding(3) var<storage, read_write> out: array<f32>;
@group(0) @binding(4) var<uniform> p: Params;

var<workgroup> score_values: array<f32, 256>;
var<workgroup> reduce_values: array<f32, 256>;
var<workgroup> probabilities: array<f32, 256>;
var<workgroup> output_accumulator: array<f32, 256>;
var<workgroup> state: array<f32, 5>;

fn cache_base(kv_head: u32, key_index: u32) -> u32 {
    if (p.cache_mode == 1u) {
        let slot = (p.cache_start_slot + key_index) % p.capacity;
        return (slot * p.kv_heads + kv_head) * p.dim;
    }
    return (kv_head * p.k_tokens + key_index) * p.dim;
}

fn load_half(index: u32, is_value: bool) -> f32 {
    var packed = 0u;
    if (is_value) {
        packed = v[index >> 1u];
    } else {
        packed = k[index >> 1u];
    }
    let pair = unpack2x16float(packed);
    return select(pair.x, pair.y, (index & 1u) != 0u);
}

@compute @workgroup_size(256)
fn main(
    @builtin(workgroup_id) group: vec3<u32>,
    @builtin(local_invocation_id) local: vec3<u32>
) {
    let row = group.x;
    let lane = local.x;
    let total_rows = p.q_tokens * p.q_heads;
    if (row >= total_rows) { return; }

    let query_token = row / p.q_heads;
    let query_head = row % p.q_heads;
    let kv_head = query_head / (p.q_heads / p.kv_heads);
    let query_position = p.query_start + query_token;
    let query_base = row * p.dim;
    let scale = inverseSqrt(f32(p.dim));

    if (lane == 0u) {
        state[0] = -3.402823e+38;
        state[1] = 0.0;
    }
    output_accumulator[lane] = 0.0;
    workgroupBarrier();

    for (var tile_start = 0u; tile_start < p.k_tokens; tile_start = tile_start + 256u) {
        let key_index = tile_start + lane;
        let tile_count = min(256u, p.k_tokens - tile_start);
        var allowed = false;
        var score = -3.402823e+38;
        if (key_index < p.k_tokens) {
            let key_position = p.key_start + key_index;
            allowed = key_position <= query_position
                && (p.window == 0u || key_position + p.window > query_position);
            if (allowed) {
                let key_base = cache_base(kv_head, key_index);
                var dot = 0.0;
                for (var d = 0u; d < p.dim; d = d + 1u) {
                    dot = dot + q[query_base + d] * load_half(key_base + d, false);
                }
                score = dot * scale;
            }
        }
        score_values[lane] = score;
        reduce_values[lane] = score;
        workgroupBarrier();

        var stride = 128u;
        loop {
            if (stride == 0u) { break; }
            if (lane < stride) {
                reduce_values[lane] = max(
                    reduce_values[lane], reduce_values[lane + stride]
                );
            }
            workgroupBarrier();
            stride = stride >> 1u;
        }

        if (lane == 0u) {
            let current_max = state[0];
            let next_max = max(current_max, reduce_values[0]);
            let old_scale = select(
                0.0, exp(current_max - next_max), state[1] > 0.0
            );
            state[2] = next_max;
            state[3] = old_scale;
        }
        workgroupBarrier();

        let next_max = state[2];
        let old_scale = state[3];
        let tile_weight = select(0.0, exp(score_values[lane] - next_max), allowed);
        probabilities[lane] = tile_weight;
        reduce_values[lane] = tile_weight;
        workgroupBarrier();

        stride = 128u;
        loop {
            if (stride == 0u) { break; }
            if (lane < stride) {
                reduce_values[lane] = reduce_values[lane] + reduce_values[lane + stride];
            }
            workgroupBarrier();
            stride = stride >> 1u;
        }

        if (lane == 0u) {
            state[1] = state[1] * old_scale + reduce_values[0];
            state[0] = next_max;
        }
        workgroupBarrier();

        if (lane < p.dim) {
            var tile_value = 0.0;
            for (var token = 0u; token < tile_count; token = token + 1u) {
                let key_base = cache_base(kv_head, tile_start + token);
                tile_value = tile_value
                    + probabilities[token] * load_half(key_base + lane, true);
            }
            output_accumulator[lane] =
                output_accumulator[lane] * old_scale + tile_value;
        }
        workgroupBarrier();
    }

    if (p.pad == 1u) {
        let out_base = row * (p.dim + 2u);
        if (lane == 0u) {
            out[out_base] = state[0];
            out[out_base + 1u] = state[1];
        }
        if (lane < p.dim) {
            out[out_base + 2u + lane] = output_accumulator[lane];
        }
    } else if (lane < p.dim) {
        out[query_base + lane] =
            output_accumulator[lane] / max(state[1], 1.0e-30);
    }
}
"""

_SAMPLE_WGSL = r"""
struct Params {
    count: u32, repeat_count: u32, top_k: u32, temperature_bits: u32,
    top_p_bits: u32, penalty_bits: u32, random_bits: u32, pad: u32
};
@group(0) @binding(0) var<storage, read> logits: array<f32>;
@group(0) @binding(1) var<storage, read> repeated_ids: array<u32>;
@group(0) @binding(2) var<storage, read_write> out: array<f32>;
@group(0) @binding(3) var<uniform> p: Params;
var<workgroup> top_values: array<f32, 1024>;
var<workgroup> top_ids: array<u32, 1024>;

@compute @workgroup_size(1)
fn main() {
    let temperature = bitcast<f32>(p.temperature_bits);
    let top_p = bitcast<f32>(p.top_p_bits);
    let penalty = bitcast<f32>(p.penalty_bits);
    let random_value = bitcast<f32>(p.random_bits);
    var best_value = -3.402823e+38;
    var best_id = 0u;
    if (temperature == 0.0) {
        for (var i = 0u; i < p.count; i = i + 1u) {
            var value = logits[i];
            if (p.repeat_count > 0u && penalty != 1.0) {
                for (var r = 0u; r < p.repeat_count; r = r + 1u) {
                    if (repeated_ids[r] == i) {
                        value = select(value / penalty, value * penalty, value < 0.0);
                        break;
                    }
                }
            }
            if (value > best_value) {
                best_value = value;
                best_id = i;
            }
        }
        out[0] = f32(best_id);
        return;
    }
    let k = min(p.top_k, p.count);
    var top_count = 0u;
    for (var i = 0u; i < p.count; i = i + 1u) {
        var value = logits[i];
        if (p.repeat_count > 0u && penalty != 1.0) {
            for (var r = 0u; r < p.repeat_count; r = r + 1u) {
                if (repeated_ids[r] == i) {
                    value = select(value / penalty, value * penalty, value < 0.0);
                    break;
                }
            }
        }
        value = value / temperature;
        var insert_pos = top_count;
        for (var j = 0u; j < top_count; j = j + 1u) {
            if (value > top_values[j]) {
                insert_pos = j;
                break;
            }
        }
        if (top_count == k && insert_pos >= k) {
            continue;
        }
        if (top_count < k) {
            top_count = top_count + 1u;
        }
        var shift = top_count - 1u;
        loop {
            if (shift <= insert_pos) { break; }
            top_values[shift] = top_values[shift - 1u];
            top_ids[shift] = top_ids[shift - 1u];
            shift = shift - 1u;
        }
        top_values[insert_pos] = value;
        top_ids[insert_pos] = i;
    }
    let maximum = top_values[0];
    var exp_total = 0.0;
    for (var j = 0u; j < top_count; j = j + 1u) {
        exp_total = exp_total + exp(top_values[j] - maximum);
    }
    var keep_count = top_count;
    if (top_p < 1.0) {
        var cumulative = 0.0;
        for (var j = 0u; j < top_count; j = j + 1u) {
            let probability = exp(top_values[j] - maximum) / exp_total;
            if (cumulative >= top_p) {
                keep_count = max(1u, j);
                break;
            }
            cumulative = cumulative + probability;
        }
    }
    var kept_total = 0.0;
    for (var j = 0u; j < keep_count; j = j + 1u) {
        kept_total = kept_total + exp(top_values[j] - maximum);
    }
    let threshold = random_value * kept_total;
    var accumulated = 0.0;
    var selected = top_count - 1u;
    for (var j = 0u; j < keep_count; j = j + 1u) {
        accumulated = accumulated + exp(top_values[j] - maximum);
        if (threshold < accumulated) {
            selected = j;
            break;
        }
    }
    out[0] = f32(top_ids[selected]);
}
"""

_MATMUL_WGSL = r"""
struct Params { m: u32, n: u32, k: u32, weight_format: u32 };
@group(0) @binding(0) var<storage, read> a: array<f32>;
// FP32 weights are raw u32 bit patterns. BF16 weights are packed two per u32.
@group(0) @binding(1) var<storage, read> b: array<u32>;
@group(0) @binding(2) var<storage, read_write> c: array<f32>;
@group(0) @binding(3) var<uniform> p: Params;

var<workgroup> tile_a: array<f32, 256>;
var<workgroup> tile_b: array<f32, 256>;

fn weight_value(index: u32) -> f32 {
    if (p.weight_format == 1u) {
        let packed = b[index >> 1u];
        let bits = select(packed & 0xffffu, packed >> 16u, (index & 1u) == 1u);
        return bitcast<f32>(bits << 16u);
    }
    if (p.weight_format == 2u) {
        let packed = b[index >> 2u];
        let shift = (index & 3u) * 8u;
        let byte_value = (packed >> shift) & 0xffu;
        let signed_value = bitcast<i32>(byte_value << 24u) >> 24;
        let scale_offset = (p.k * p.n + 3u) >> 2u;
        let scale = bitcast<f32>(b[scale_offset + (index % p.n)]);
        return f32(signed_value) * scale;
    }
    return bitcast<f32>(b[index]);
}

// Batch-1 decode: one 16x16 workgroup computes 16 output columns.
// The 16 lanes in local.y split the K dimension and reduce partial sums.
// Adjacent local.x lanes access adjacent output columns, keeping weight reads
// coalesced for the row-major [K, N] projection layout.
var<workgroup> vector_partial: array<f32, 256>;
@compute @workgroup_size(16, 16, 1)
fn matvec(
    @builtin(workgroup_id) group: vec3<u32>,
    @builtin(local_invocation_id) local: vec3<u32>
) {
    let col = group.x * 16u + local.x;
    let k_lane = local.y;
    var sum = 0.0;
    for (var index = k_lane; index < p.k; index = index + 16u) {
        if (col < p.n) {
            sum = sum + a[index] * weight_value(index * p.n + col);
        }
    }
    vector_partial[local.y * 16u + local.x] = sum;
    workgroupBarrier();

    for (var stride = 8u; stride > 0u; stride = stride >> 1u) {
        if (local.y < stride) {
            let own = local.y * 16u + local.x;
            let other = (local.y + stride) * 16u + local.x;
            vector_partial[own] = vector_partial[own] + vector_partial[other];
        }
        workgroupBarrier();
    }
    if (local.y == 0u && col < p.n) {
        c[col] = vector_partial[local.x];
    }
}

// Batched matrix path with 16x16 shared-memory tiles.
@compute @workgroup_size(16, 16, 1)
fn main(
    @builtin(workgroup_id) group: vec3<u32>,
    @builtin(local_invocation_id) local: vec3<u32>
) {
    let row = group.y * 16u + local.y;
    let col = group.x * 16u + local.x;
    var sum = 0.0;
    let tiles = (p.k + 15u) / 16u;
    for (var t = 0u; t < tiles; t = t + 1u) {
        let ak = t * 16u + local.x;
        let bk = t * 16u + local.y;
        if (row < p.m && ak < p.k) { tile_a[local.y * 16u + local.x] = a[row * p.k + ak]; }
        else { tile_a[local.y * 16u + local.x] = 0.0; }
        if (bk < p.k && col < p.n) { tile_b[local.y * 16u + local.x] = weight_value(bk * p.n + col); }
        else { tile_b[local.y * 16u + local.x] = 0.0; }
        workgroupBarrier();
        for (var j = 0u; j < 16u; j = j + 1u) {
            sum = sum + tile_a[local.y * 16u + j] * tile_b[j * 16u + local.x];
        }
        workgroupBarrier();
    }
    if (row < p.m && col < p.n) {
        c[row * p.n + col] = sum;
    }
}
"""
