"""P8 deterministic hierarchical-memory admission planning.

This module plans bounded host, Vulkan-device, and rebuildable disk-cache
allocations from a fresh hardware snapshot. It does not allocate resources or
select a compute backend; Vulkan adapters must supply measured budgets.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class MemoryTier(str, Enum):
    HOST = "host"
    DEVICE = "device"
    DISK = "disk"


class MemoryAdmissionError(RuntimeError):
    """Mandatory inference working set cannot fit safely in available memory."""


@dataclass(frozen=True)
class MemorySnapshot:
    host_available_bytes: int
    device_budget_bytes: int = 0
    device_usage_bytes: int = 0
    disk_free_bytes: int = 0
    is_uma: bool = False
    device_name: str = "unknown"

    def __post_init__(self) -> None:
        values = (
            self.host_available_bytes,
            self.device_budget_bytes,
            self.device_usage_bytes,
            self.disk_free_bytes,
        )
        if any(value < 0 for value in values):
            raise ValueError("memory snapshot values cannot be negative")
        if self.device_usage_bytes > self.device_budget_bytes:
            raise ValueError("device usage cannot exceed the reported device budget")

    @property
    def device_available_bytes(self) -> int:
        return self.device_budget_bytes - self.device_usage_bytes


@dataclass(frozen=True)
class MemoryDemand:
    """Mandatory working set plus optional cache candidates.

    Mandatory bytes are reserved before any optional cache is admitted.
    Disk cache is disposable and never counted as model-authoritative storage.
    """

    host_staging_bytes: int = 0
    host_decompression_bytes: int = 0
    host_runtime_bytes: int = 0
    device_kv_bytes: int = 0
    device_activation_bytes: int = 0
    device_workspace_bytes: int = 0
    device_runtime_bytes: int = 0
    optional_caches: tuple["CacheCandidate", ...] = ()
    disk_cache_bytes: int = 0

    def __post_init__(self) -> None:
        mandatory = (
            self.host_staging_bytes,
            self.host_decompression_bytes,
            self.host_runtime_bytes,
            self.device_kv_bytes,
            self.device_activation_bytes,
            self.device_workspace_bytes,
            self.device_runtime_bytes,
            self.disk_cache_bytes,
        )
        if any(value < 0 for value in mandatory):
            raise ValueError("memory demand values cannot be negative")
        names = [candidate.name for candidate in self.optional_caches]
        if len(names) != len(set(names)):
            raise ValueError("optional cache names must be unique")


@dataclass(frozen=True)
class CacheCandidate:
    name: str
    tier: MemoryTier
    size_bytes: int
    priority: int
    purpose: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("cache candidate name cannot be empty")
        if self.size_bytes < 0:
            raise ValueError("cache candidate size cannot be negative")


@dataclass(frozen=True)
class MemoryPlan:
    host_budget_bytes: int
    device_budget_bytes: int
    disk_budget_bytes: int
    host_mandatory_bytes: int
    device_mandatory_bytes: int
    disk_mandatory_bytes: int
    admitted_caches: tuple[str, ...]
    rejected_caches: tuple[tuple[str, str], ...]
    remaining_host_bytes: int
    remaining_device_bytes: int
    remaining_disk_bytes: int
    is_uma: bool
    device_name: str


class HierarchicalMemoryManager:
    """Deterministic, fail-closed admission for host/device/disk memory tiers."""

    def __init__(
        self,
        snapshot: MemorySnapshot,
        *,
        host_safety_fraction: float = 0.20,
        device_safety_fraction: float = 0.15,
        disk_reserve_bytes: int = 512 * 1024**2,
    ) -> None:
        if not 0 <= host_safety_fraction < 1:
            raise ValueError("host_safety_fraction must be in [0, 1)")
        if not 0 <= device_safety_fraction < 1:
            raise ValueError("device_safety_fraction must be in [0, 1)")
        if disk_reserve_bytes < 0:
            raise ValueError("disk_reserve_bytes cannot be negative")
        self.snapshot = snapshot
        self.host_safety_fraction = host_safety_fraction
        self.device_safety_fraction = device_safety_fraction
        self.disk_reserve_bytes = disk_reserve_bytes

    def plan(self, demand: MemoryDemand) -> MemoryPlan:
        snap = self.snapshot
        host_budget = int(snap.host_available_bytes * (1 - self.host_safety_fraction))
        device_available = snap.device_available_bytes
        if snap.is_uma and snap.device_budget_bytes == 0:
            # Some Vulkan implementations do not expose a separate heap budget
            # for shared memory. In that case use host availability once.
            device_available = snap.host_available_bytes
        device_budget = int(device_available * (1 - self.device_safety_fraction))
        disk_budget = max(0, snap.disk_free_bytes - self.disk_reserve_bytes)

        host_need = (
            demand.host_staging_bytes
            + demand.host_decompression_bytes
            + demand.host_runtime_bytes
        )
        device_need = (
            demand.device_kv_bytes
            + demand.device_activation_bytes
            + demand.device_workspace_bytes
            + demand.device_runtime_bytes
        )
        disk_need = demand.disk_cache_bytes

        if demand.disk_cache_bytes > disk_budget:
            raise MemoryAdmissionError(
                f"mandatory disk cache needs {disk_need} bytes; safe disk budget is {disk_budget}"
            )

        if snap.is_uma:
            # UMA is one physical pool. Device and host figures describe overlapping
            # views of that pool and must never be summed as independent capacities.
            shared_budget = min(
                host_budget,
                device_budget if snap.device_budget_bytes else host_budget,
            )
            shared_need = host_need + device_need
            if shared_need > shared_budget:
                raise MemoryAdmissionError(
                    f"UMA mandatory working set needs {shared_need} bytes; "
                    f"shared safe budget is {shared_budget}; Vulkan inference fails closed"
                )
            shared_remaining = shared_budget - shared_need
            host_remaining = shared_remaining
            device_remaining = shared_remaining
        else:
            if host_need > host_budget:
                raise MemoryAdmissionError(
                    f"host mandatory working set needs {host_need} bytes; safe budget is {host_budget}"
                )
            if device_need > device_budget:
                raise MemoryAdmissionError(
                    f"Vulkan mandatory working set needs {device_need} bytes; "
                    f"safe device budget is {device_budget}; CPU arithmetic fallback is forbidden"
                )
            host_remaining = host_budget - host_need
            device_remaining = device_budget - device_need

        disk_remaining = disk_budget - disk_need
        admitted: list[str] = []
        rejected: list[tuple[str, str]] = []

        # Stable tie-breaking makes plans reproducible across runs.
        candidates = sorted(
            demand.optional_caches,
            key=lambda item: (-item.priority, item.name),
        )
        for candidate in candidates:
            if candidate.tier is MemoryTier.HOST:
                available = host_remaining
            elif candidate.tier is MemoryTier.DEVICE:
                available = device_remaining
            elif candidate.tier is MemoryTier.DISK:
                available = disk_remaining
            else:  # pragma: no cover - Enum prevents normal callers reaching this.
                rejected.append((candidate.name, "unsupported memory tier"))
                continue

            if candidate.size_bytes <= available:
                admitted.append(candidate.name)
                if candidate.tier is MemoryTier.HOST:
                    host_remaining -= candidate.size_bytes
                    if snap.is_uma:
                        device_remaining = min(device_remaining, host_remaining)
                elif candidate.tier is MemoryTier.DEVICE:
                    device_remaining -= candidate.size_bytes
                    if snap.is_uma:
                        host_remaining = min(host_remaining, device_remaining)
                else:
                    disk_remaining -= candidate.size_bytes
            else:
                rejected.append((
                    candidate.name,
                    f"needs {candidate.size_bytes} bytes; {available} bytes remain in {candidate.tier.value}",
                ))

        return MemoryPlan(
            host_budget_bytes=host_budget,
            device_budget_bytes=device_budget,
            disk_budget_bytes=disk_budget,
            host_mandatory_bytes=host_need,
            device_mandatory_bytes=device_need,
            disk_mandatory_bytes=disk_need,
            admitted_caches=tuple(admitted),
            rejected_caches=tuple(rejected),
            remaining_host_bytes=host_remaining,
            remaining_device_bytes=device_remaining,
            remaining_disk_bytes=disk_remaining,
            is_uma=snap.is_uma,
            device_name=snap.device_name,
        )
