"""Conservative hardware-informed admission planning for constrained inference.

The planner does not probe or configure Vulkan itself. A Vulkan adapter must
provide a fresh HardwareSnapshot from actual device queries.
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class MemoryAdmissionError(RuntimeError):
    """Request cannot fit the configured host/device budgets."""


class ExecutionMode(str, Enum):
    VULKAN = "vulkan"
    CPU = "cpu"


@dataclass(frozen=True)
class ModelMemoryConfig:
    num_layers: int
    num_kv_heads: int
    head_dim: int
    bytes_per_kv_element: int = 2
    bytes_per_weight_layer: int = 0
    bytes_per_cpu_layer: int = 0
    max_context: int = 2048

    def __post_init__(self):
        for name in ("num_layers", "num_kv_heads", "head_dim", "bytes_per_kv_element", "max_context"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.bytes_per_weight_layer < 0 or self.bytes_per_cpu_layer < 0:
            raise ValueError("layer byte sizes cannot be negative")


@dataclass(frozen=True)
class HardwareSnapshot:
    ram_total_bytes: int
    ram_available_bytes: int
    device_local_budget_bytes: int = 0
    device_local_usage_bytes: int = 0
    host_visible_budget_bytes: int = 0
    is_uma: bool = False
    device_name: str = "unknown"

    def __post_init__(self):
        values = (self.ram_total_bytes, self.ram_available_bytes, self.device_local_budget_bytes,
                  self.device_local_usage_bytes, self.host_visible_budget_bytes)
        if any(value < 0 for value in values):
            raise ValueError("hardware memory values cannot be negative")
        if self.ram_total_bytes and self.ram_available_bytes > self.ram_total_bytes:
            raise ValueError("available RAM cannot exceed total RAM")

    @property
    def device_available_bytes(self):
        return max(0, self.device_local_budget_bytes - self.device_local_usage_bytes)


@dataclass(frozen=True)
class ExecutionStrategy:
    mode: ExecutionMode
    context_tokens: int
    kv_cache_bytes: int
    weight_working_set_bytes: int
    activation_workspace_bytes: int
    host_budget_bytes: int
    device_budget_bytes: int
    reason: str


def read_linux_ram():
    """Return total and available RAM from Linux /proc/meminfo."""
    values = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, raw = line.split(":", 1)
            if key in {"MemTotal", "MemAvailable"}:
                values[key] = int(raw.strip().split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        return 0, 0
    return values.get("MemTotal", 0), values.get("MemAvailable", 0)


class AdaptiveRuntimeController:
    """Plans a single request using explicit, conservative memory reservations."""

    def __init__(self, hardware, *, host_safety_fraction=0.20, device_safety_fraction=0.15,
                 runtime_host_bytes=256 * 1024**2, runtime_device_bytes=128 * 1024**2):
        if not 0 < host_safety_fraction < 1 or not 0 < device_safety_fraction < 1:
            raise ValueError("safety fractions must be between zero and one")
        if min(runtime_host_bytes, runtime_device_bytes) < 0:
            raise ValueError("runtime reserves cannot be negative")
        self.hardware = hardware
        self.host_safety_fraction = host_safety_fraction
        self.device_safety_fraction = device_safety_fraction
        self.runtime_host_bytes = runtime_host_bytes
        self.runtime_device_bytes = runtime_device_bytes

    @staticmethod
    def estimate_kv_cache(config, context_tokens, batch_size=1):
        if context_tokens < 1 or batch_size < 1:
            raise ValueError("context_tokens and batch_size must be positive")
        return (2 * config.num_layers * context_tokens * batch_size * config.num_kv_heads
                * config.head_dim * config.bytes_per_kv_element)

    def plan_execution(self, config, *, prompt_tokens, max_new_tokens, activation_bytes,
                       batch_size=1, allow_cpu=True):
        if prompt_tokens < 1 or max_new_tokens < 1 or activation_bytes < 0:
            raise ValueError("prompt/max tokens must be positive and activation bytes nonnegative")
        context = prompt_tokens + max_new_tokens
        if context > config.max_context:
            raise MemoryAdmissionError(
                f"requested context {context} exceeds model limit {config.max_context}")
        kv = self.estimate_kv_cache(config, context, batch_size)
        hw = self.hardware
        host_budget = int(hw.ram_available_bytes * (1 - self.host_safety_fraction))
        device_budget = int(hw.device_available_bytes * (1 - self.device_safety_fraction))
        host_need = self.runtime_host_bytes + config.bytes_per_cpu_layer + activation_bytes + kv
        device_need = self.runtime_device_bytes + config.bytes_per_weight_layer + activation_bytes + kv

        # UMA is one physical pool; never add advertised RAM and VRAM capacities.
        if hw.is_uma:
            shared_budget = min(host_budget, device_budget) if hw.device_local_budget_bytes else host_budget
            shared_need = (self.runtime_host_bytes + self.runtime_device_bytes
                           + config.bytes_per_weight_layer + activation_bytes + kv)
            if shared_need <= shared_budget:
                return ExecutionStrategy(ExecutionMode.VULKAN, context, kv,
                    config.bytes_per_weight_layer, activation_bytes, host_budget, device_budget,
                    "UMA shared-memory admission passed")
            if allow_cpu and host_need <= host_budget:
                return ExecutionStrategy(ExecutionMode.CPU, context, kv,
                    config.bytes_per_cpu_layer, activation_bytes, host_budget, 0,
                    "UMA device budget insufficient; CPU path fits host budget")
            raise MemoryAdmissionError("request exceeds shared UMA/host memory budget")

        if hw.device_available_bytes > 0 and device_need <= device_budget:
            return ExecutionStrategy(ExecutionMode.VULKAN, context, kv,
                config.bytes_per_weight_layer, activation_bytes, host_budget, device_budget,
                "Vulkan working set and KV cache fit queried device budget")
        if allow_cpu and host_need <= host_budget:
            return ExecutionStrategy(ExecutionMode.CPU, context, kv,
                config.bytes_per_cpu_layer, activation_bytes, host_budget, 0,
                "Vulkan budget insufficient or unavailable; CPU path fits host budget")
        raise MemoryAdmissionError(
            f"request rejected: host need {host_need} / budget {host_budget}; "
            f"device need {device_need} / budget {device_budget}")


def linux_hardware_snapshot(*, device_local_budget_bytes=0, device_local_usage_bytes=0,
                             host_visible_budget_bytes=0, is_uma=False, device_name="unknown"):
    """Build a snapshot; Vulkan values must come from actual Vulkan queries."""
    total, available = read_linux_ram()
    return HardwareSnapshot(total, available, device_local_budget_bytes,
        device_local_usage_bytes, host_visible_budget_bytes, is_uma, device_name)
