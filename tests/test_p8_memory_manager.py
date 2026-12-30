from __future__ import annotations

import pytest

from sifo.runtime.memory_manager import (
    CacheCandidate,
    HierarchicalMemoryManager,
    MemoryAdmissionError,
    MemoryDemand,
    MemorySnapshot,
    MemoryTier,
)

MiB = 1024 * 1024


def test_mandatory_working_set_is_reserved_before_optional_caches():
    manager = HierarchicalMemoryManager(
        MemorySnapshot(host_available_bytes=1024 * MiB,
                       device_budget_bytes=1024 * MiB),
        host_safety_fraction=0,
        device_safety_fraction=0,
        disk_reserve_bytes=0,
    )
    plan = manager.plan(MemoryDemand(
        host_staging_bytes=100 * MiB,
        device_kv_bytes=200 * MiB,
        device_activation_bytes=100 * MiB,
        optional_caches=(
            CacheCandidate("projection", MemoryTier.DEVICE, 500 * MiB, priority=20),
            CacheCandidate("small-vectors", MemoryTier.HOST, 300 * MiB, priority=10),
        ),
    ))
    assert plan.device_mandatory_bytes == 300 * MiB
    assert plan.admitted_caches == ("projection", "small-vectors")
    assert plan.remaining_device_bytes == 224 * MiB
    assert plan.remaining_host_bytes == 624 * MiB


def test_cache_candidates_are_admitted_by_priority_with_stable_ties():
    manager = HierarchicalMemoryManager(
        MemorySnapshot(host_available_bytes=100, device_budget_bytes=100),
        host_safety_fraction=0,
        device_safety_fraction=0,
        disk_reserve_bytes=0,
    )
    plan = manager.plan(MemoryDemand(optional_caches=(
        CacheCandidate("z-cache", MemoryTier.DEVICE, 60, priority=5),
        CacheCandidate("b-cache", MemoryTier.DEVICE, 40, priority=10),
        CacheCandidate("a-cache", MemoryTier.DEVICE, 40, priority=10),
    )))
    assert plan.admitted_caches == ("a-cache", "b-cache")
    assert plan.rejected_caches[0][0] == "z-cache"


def test_mandatory_device_memory_failure_is_fail_closed():
    manager = HierarchicalMemoryManager(
        MemorySnapshot(host_available_bytes=2048, device_budget_bytes=100,
                       device_usage_bytes=20),
        host_safety_fraction=0,
        device_safety_fraction=0,
        disk_reserve_bytes=0,
    )
    with pytest.raises(MemoryAdmissionError, match="CPU arithmetic fallback is forbidden"):
        manager.plan(MemoryDemand(device_kv_bytes=81))


def test_host_staging_is_bounded_and_rejected_when_over_budget():
    manager = HierarchicalMemoryManager(
        MemorySnapshot(host_available_bytes=1000),
        host_safety_fraction=0.2,
        disk_reserve_bytes=0,
    )
    with pytest.raises(MemoryAdmissionError, match="host mandatory working set"):
        manager.plan(MemoryDemand(host_staging_bytes=801))


def test_uma_uses_one_shared_budget_not_sum_of_ram_and_vram():
    manager = HierarchicalMemoryManager(
        MemorySnapshot(host_available_bytes=1024, device_budget_bytes=1024,
                       is_uma=True),
        host_safety_fraction=0,
        device_safety_fraction=0,
        disk_reserve_bytes=0,
    )
    with pytest.raises(MemoryAdmissionError, match="UMA mandatory working set"):
        manager.plan(MemoryDemand(host_staging_bytes=600, device_kv_bytes=500))


def test_uma_optional_caches_share_remaining_physical_capacity():
    manager = HierarchicalMemoryManager(
        MemorySnapshot(host_available_bytes=1024, device_budget_bytes=1024,
                       is_uma=True),
        host_safety_fraction=0,
        device_safety_fraction=0,
        disk_reserve_bytes=0,
    )
    plan = manager.plan(MemoryDemand(
        host_staging_bytes=200,
        device_kv_bytes=200,
        optional_caches=(
            CacheCandidate("host-index", MemoryTier.HOST, 300, priority=20),
            CacheCandidate("gpu-projection", MemoryTier.DEVICE, 300, priority=10),
        ),
    ))
    assert plan.admitted_caches == ("host-index", "gpu-projection")
    assert plan.remaining_host_bytes == 24
    assert plan.remaining_device_bytes == 24


def test_disk_cache_is_disposable_but_respects_free_space_reserve():
    manager = HierarchicalMemoryManager(
        MemorySnapshot(host_available_bytes=1000, disk_free_bytes=1000),
        host_safety_fraction=0,
        device_safety_fraction=0,
        disk_reserve_bytes=200,
    )
    plan = manager.plan(MemoryDemand(
        disk_cache_bytes=300,
        optional_caches=(
            CacheCandidate("projection-sidecar", MemoryTier.DISK, 400, priority=1),
        ),
    ))
    assert plan.disk_mandatory_bytes == 300
    assert plan.admitted_caches == ()
    assert plan.rejected_caches[0][0] == "projection-sidecar"


def test_invalid_snapshots_and_demands_are_rejected():
    with pytest.raises(ValueError, match="cannot be negative"):
        MemorySnapshot(host_available_bytes=-1)
    with pytest.raises(ValueError, match="unique"):
        MemoryDemand(optional_caches=(
            CacheCandidate("same", MemoryTier.HOST, 1, 1),
            CacheCandidate("same", MemoryTier.DEVICE, 1, 2),
        ))
    with pytest.raises(ValueError, match="cannot be negative"):
        CacheCandidate("bad", MemoryTier.HOST, -1, 1)


def test_uma_without_separate_vulkan_heap_uses_host_budget_once():
    manager = HierarchicalMemoryManager(
        MemorySnapshot(host_available_bytes=1000, device_budget_bytes=0,
                       is_uma=True),
        host_safety_fraction=0,
        device_safety_fraction=0,
        disk_reserve_bytes=0,
    )
    plan = manager.plan(MemoryDemand(
        host_staging_bytes=100,
        device_kv_bytes=200,
        optional_caches=(
            CacheCandidate("device-cache", MemoryTier.DEVICE, 300, priority=1),
        ),
    ))
    assert plan.device_budget_bytes == 1000
    assert plan.admitted_caches == ("device-cache",)
    assert plan.remaining_host_bytes == 400
    assert plan.remaining_device_bytes == 400
