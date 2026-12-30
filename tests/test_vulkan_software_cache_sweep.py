"""Tests for the isolated Mesa software-Vulkan cache sweep harness."""
from __future__ import annotations

import argparse
import runpy
from pathlib import Path

import pytest


_MODULE = runpy.run_path(
    str(Path(__file__).resolve().parents[1]
        / "scripts" / "acceptance" / "olmo3_software_vulkan_cache_sweep.py")
)
_parse_budgets = _MODULE["_parse_budgets"]
_validate_report = _MODULE["_validate_report"]
_compact_result = _MODULE["_compact_result"]
_validate_comparison = _MODULE["_validate_comparison"]


def _passing_report():
    return {
        "ok": True,
        "qualification_scope": "P6-SOFTWARE",
        "memory_budget_source": "linux-host-ram-software-cache-budget",
        "device_memory_budget_bytes": 2048 * 1024**2,
        "device_allocation_limit_bytes": 1920 * 1024**2,
        "hidden_states_match": True,
        "logits_match": True,
        "layer_parity_match": True,
        "generated_token_ids_match": True,
        "fault_injection_match": True,
        "per_token_attribution_match": True,
        "adapter": {
            "description": "Mesa llvmpipe",
            "device": "llvmpipe (LLVM)",
            "vendor": "Mesa",
        },
        "backend_stats": {
            "weight_cache_hits": 10,
            "weight_cache_misses": 2,
            "weight_cache_evictions": 0,
            "weight_cache_bytes": 1024,
            "weight_cache_limit_bytes": 2048,
            "model_cache_runtime_fallbacks": 0,
            "host_kv_bytes": 0,
        },
        "software_driver_benchmark": {
            "upload_bytes": 4096,
            "readback_bytes": 128,
            "dispatches": 100,
            "peak_host_staging_bytes": 512,
            "peak_device_buffer_bytes": 2048,
            "generation_wall_seconds": 5.0,
            "generation_tokens_per_second": 1.0,
        },
        "peak_process_rss_bytes": 8192,
        "software_vulkan_generated_token_ids": [11, 22, 33, 44, 55],
        "software_vulkan_generated_text": "SQLite is a database.",
    }


def test_cache_sweep_parses_distinct_positive_budgets():
    assert _parse_budgets("512, 2048,4096") == [512, 2048, 4096]


@pytest.mark.parametrize("value", ["", "512,512", "0,512", "32", "abc", "512,,2048"])
def test_cache_sweep_rejects_invalid_budgets(value):
    with pytest.raises(argparse.ArgumentTypeError):
        _parse_budgets(value)


def test_cache_sweep_accepts_full_p6_mesa_report():
    _validate_report(_passing_report(), 2048)


def test_cache_sweep_rejects_failed_parity_gate():
    report = _passing_report()
    report["logits_match"] = False
    with pytest.raises(RuntimeError, match="logits_match"):
        _validate_report(report, 2048)


def test_cache_sweep_rejects_cache_demotion():
    report = _passing_report()
    report["backend_stats"]["model_cache_runtime_fallbacks"] = 1
    with pytest.raises(RuntimeError, match="demoted"):
        _validate_report(report, 4096)


def test_cache_sweep_rejects_missing_effective_ram_budget():
    report = _passing_report()
    report["device_memory_budget_bytes"] = 0
    with pytest.raises(RuntimeError, match="invalid effective RAM budget"):
        _validate_report(report, 2048)


def test_cache_sweep_rejects_budget_source_mismatch():
    report = _passing_report()
    report["memory_budget_source"] = "linux-host-ram-staging-budget"
    with pytest.raises(RuntimeError, match="opt-in software RAM budget"):
        _validate_report(report, 2048)


def test_cache_sweep_compacts_cache_and_transfer_metrics():
    result = _compact_result(2048, _passing_report(), 7.5)
    assert result["cache_hit_rate"] == pytest.approx(10 / 12)
    assert result["cache_resident_bytes"] == 1024
    assert result["budget_bytes_effective"] == 2048 * 1024**2
    assert result["device_allocation_limit_bytes"] == 1920 * 1024**2
    assert result["upload_bytes"] == 4096
    assert result["generation_tokens_per_second"] == 1.0
    assert result["generated_token_ids"] == [11, 22, 33, 44, 55]



def _comparison_result(budget, *, uploads, resident, hit_rate, evictions):
    return {
        "budget_mib": budget,
        "ok": True,
        "metrics": {
            "upload_bytes": uploads,
            "cache_resident_bytes": resident,
            "cache_hit_rate": hit_rate,
            "cache_evictions": evictions,
        },
    }


def test_cache_sweep_requires_measured_benefit_from_larger_budget():
    results = [
        _comparison_result(512, uploads=1000, resident=100, hit_rate=0.50, evictions=8),
        _comparison_result(2048, uploads=800, resident=100, hit_rate=0.50, evictions=8),
        _comparison_result(4096, uploads=1000, resident=150, hit_rate=0.60, evictions=4),
    ]
    comparison = _validate_comparison(results)
    assert comparison["gate"] == "passed"
    assert comparison["baseline_budget_mib"] == 512
    assert comparison["improved_budgets"] == [
        {"budget_mib": 2048, "evidence": ["reduced_upload_bytes"]},
        {
            "budget_mib": 4096,
            "evidence": [
                "increased_cache_residency",
                "improved_cache_hit_rate",
                "reduced_cache_evictions",
            ],
        },
    ]


def test_cache_sweep_rejects_larger_budgets_without_measured_benefit():
    results = [
        _comparison_result(512, uploads=1000, resident=100, hit_rate=0.50, evictions=8),
        _comparison_result(2048, uploads=1000, resident=100, hit_rate=0.50, evictions=8),
        _comparison_result(4096, uploads=1100, resident=90, hit_rate=0.40, evictions=10),
    ]
    with pytest.raises(RuntimeError, match="no measured benefit"):
        _validate_comparison(results)


@pytest.mark.parametrize(
    "results, message",
    [
        ([_comparison_result(2048, uploads=800, resident=120, hit_rate=0.6, evictions=2)],
         "exactly one passing 512 MiB baseline"),
        ([_comparison_result(512, uploads=1000, resident=100, hit_rate=0.5, evictions=8)],
         "at least one passing budget above 512 MiB"),
    ],
)
def test_cache_sweep_requires_comparable_baseline_and_larger_budget(results, message):
    with pytest.raises(RuntimeError, match=message):
        _validate_comparison(results)
