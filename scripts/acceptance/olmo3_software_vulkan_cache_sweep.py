#!/usr/bin/env python3
"""Run isolated full-checkpoint cache-budget comparisons on Mesa software Vulkan.

Each budget is tested in a fresh process using the same SQLite checkpoint,
prompt, seed, tensor cache, and generation length. Every run must pass the
existing P6 parity/lifecycle/fail-closed gates before it is included.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


RUNNER = Path(__file__).with_name("olmo3_full_checkpoint_software_vulkan.py")


def _parse_budgets(value: str) -> list[int]:
    try:
        budgets = [int(part.strip()) for part in value.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("budgets must be comma-separated MiB integers") from exc
    if not budgets or any(item < 64 for item in budgets):
        raise argparse.ArgumentTypeError("each software Vulkan budget must be at least 64 MiB")
    if len(set(budgets)) != len(budgets):
        raise argparse.ArgumentTypeError("budgets must not contain duplicates")
    return budgets


def _read_report(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"missing or invalid acceptance report {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"acceptance report is not a JSON object: {path}")
    return value


def _validate_report(report: dict[str, Any], budget_mib: int) -> None:
    required_true = (
        "ok",
        "hidden_states_match",
        "logits_match",
        "layer_parity_match",
        "generated_token_ids_match",
        "fault_injection_match",
        "per_token_attribution_match",
    )
    failed = [key for key in required_true if report.get(key) is not True]
    if failed:
        raise RuntimeError(f"{budget_mib} MiB acceptance failed gates: {', '.join(failed)}")
    if report.get("qualification_scope") != "P6-SOFTWARE":
        raise RuntimeError(f"{budget_mib} MiB report has an unexpected qualification scope")
    effective_budget = int(report.get("device_memory_budget_bytes", 0))
    requested_budget = budget_mib * 1024 * 1024
    if effective_budget <= 0 or effective_budget > requested_budget:
        raise RuntimeError(
            f"{budget_mib} MiB report has an invalid effective RAM budget: "
            f"{effective_budget} bytes"
        )
    if report.get("memory_budget_source") != "linux-host-ram-software-cache-budget":
        raise RuntimeError(f"{budget_mib} MiB run did not use the opt-in software RAM budget")
    adapter = report.get("adapter") or {}
    identity = " ".join(str(adapter.get(key, "")) for key in ("description", "device", "vendor")).casefold()
    if "mesa" not in identity or not any(driver in identity for driver in ("llvmpipe", "lavapipe")):
        raise RuntimeError(f"{budget_mib} MiB report did not identify Mesa llvmpipe/Lavapipe")
    stats = report.get("backend_stats") or {}
    if int(stats.get("model_cache_runtime_fallbacks", 0)) != 0:
        raise RuntimeError(f"{budget_mib} MiB run demoted its resident model cache")
    if int(stats.get("host_kv_bytes", 0)) != 0:
        raise RuntimeError(f"{budget_mib} MiB run reported host-resident KV state")


def _compact_result(budget_mib: int, report: dict[str, Any], wall_seconds: float) -> dict[str, Any]:
    stats = report.get("backend_stats") or {}
    benchmark = report.get("software_driver_benchmark") or {}
    hits = int(stats.get("weight_cache_hits", 0))
    misses = int(stats.get("weight_cache_misses", 0))
    total = hits + misses
    return {
        "budget_mib_requested": budget_mib,
        "budget_bytes_effective": int(report.get("device_memory_budget_bytes", 0)),
        "device_allocation_limit_bytes": int(report.get("device_allocation_limit_bytes", 0)),
        "cache_limit_bytes": int(stats.get("weight_cache_limit_bytes", 0)),
        "cache_resident_bytes": int(stats.get("weight_cache_bytes", 0)),
        "cache_hits": hits,
        "cache_misses": misses,
        "cache_hit_rate": hits / total if total else 0.0,
        "cache_evictions": int(stats.get("weight_cache_evictions", 0)),
        "cache_runtime_fallbacks": int(stats.get("model_cache_runtime_fallbacks", 0)),
        "upload_bytes": int(benchmark.get("upload_bytes", 0)),
        "readback_bytes": int(benchmark.get("readback_bytes", 0)),
        "dispatches": int(benchmark.get("dispatches", 0)),
        "peak_process_rss_bytes": int(report.get("peak_process_rss_bytes", 0)),
        "peak_host_staging_bytes": int(benchmark.get("peak_host_staging_bytes", 0)),
        "peak_device_buffer_bytes": int(benchmark.get("peak_device_buffer_bytes", 0)),
        "generation_wall_seconds": float(benchmark.get("generation_wall_seconds", 0.0)),
        "generation_tokens_per_second": float(benchmark.get("generation_tokens_per_second", 0.0)),
        "generated_token_ids": report.get("software_vulkan_generated_token_ids", []),
        "generated_text": report.get("software_vulkan_generated_text", ""),
        "process_wall_seconds": wall_seconds,
    }



def _validate_comparison(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Require measured benefit from at least one larger budget vs. 512 MiB."""
    passing = [item for item in results if item.get("ok") is True and isinstance(item.get("metrics"), dict)]
    baseline_items = [item for item in passing if int(item.get("budget_mib", 0)) == 512]
    if len(baseline_items) != 1:
        raise RuntimeError("cache comparison requires exactly one passing 512 MiB baseline")
    larger = [item for item in passing if int(item.get("budget_mib", 0)) > 512]
    if not larger:
        raise RuntimeError("cache comparison requires at least one passing budget above 512 MiB")

    baseline = baseline_items[0]["metrics"]
    required_metrics = ("upload_bytes", "cache_resident_bytes", "cache_hit_rate", "cache_evictions")
    missing = [key for key in required_metrics if key not in baseline]
    if missing:
        raise RuntimeError(f"512 MiB baseline is missing comparison metrics: {', '.join(missing)}")

    improvements: list[dict[str, Any]] = []
    for item in larger:
        metrics = item["metrics"]
        missing = [key for key in required_metrics if key not in metrics]
        if missing:
            raise RuntimeError(
                f"{item['budget_mib']} MiB result is missing comparison metrics: {', '.join(missing)}"
            )
        evidence = []
        if int(metrics["upload_bytes"]) < int(baseline["upload_bytes"]):
            evidence.append("reduced_upload_bytes")
        if int(metrics["cache_resident_bytes"]) > int(baseline["cache_resident_bytes"]):
            evidence.append("increased_cache_residency")
        if float(metrics["cache_hit_rate"]) > float(baseline["cache_hit_rate"]):
            evidence.append("improved_cache_hit_rate")
        if int(metrics["cache_evictions"]) < int(baseline["cache_evictions"]):
            evidence.append("reduced_cache_evictions")
        if evidence:
            improvements.append({
                "budget_mib": int(item["budget_mib"]),
                "evidence": evidence,
            })

    if not improvements:
        raise RuntimeError(
            "larger cache budgets showed no measured benefit over 512 MiB "
            "(upload bytes, resident bytes, hit rate, or eviction count)"
        )
    return {
        "baseline_budget_mib": 512,
        "baseline_metrics": {key: baseline[key] for key in required_metrics},
        "improved_budgets": improvements,
        "gate": "passed",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path, help="verified SQLite OLMo 3 checkpoint")
    parser.add_argument("--output-dir", required=True, type=Path, help="directory for raw reports and logs")
    parser.add_argument("--budgets-mib", type=_parse_budgets, default=_parse_budgets("512,2048,4096"))
    parser.add_argument("--model-id", default="olmo3-1b-stage4-instruct")
    parser.add_argument("--prompt", default="Hello. Briefly explain what SQLite is.")
    parser.add_argument("--max-prompt-tokens", type=int, default=4)
    parser.add_argument("--decode-tokens", type=int, default=5)
    parser.add_argument("--tensor-cache-mib", type=int, default=48)
    parser.add_argument("--seed", type=int, default=20261230)
    args = parser.parse_args()

    if not args.db.is_file():
        parser.error(f"SQLite model store does not exist: {args.db}")
    if min(args.max_prompt_tokens, args.decode_tokens, args.tensor_cache_mib) < 1:
        parser.error("prompt, decode and tensor cache limits must be positive")
    if not RUNNER.is_file():
        parser.error(f"full-checkpoint acceptance runner is missing: {RUNNER}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    common_tokens: list[int] | None = None
    failed = False
    started = time.perf_counter()

    for budget_mib in args.budgets_mib:
        report_path = args.output_dir / f"p6-cache-{budget_mib}mib.json"
        log_path = args.output_dir / f"p6-cache-{budget_mib}mib.log"
        env = os.environ.copy()
        env.update({
            "WGPU_BACKEND_TYPE": "Vulkan",
            "SIFO_VULKAN_ALLOW_SOFTWARE": "1",
            "SIFO_VULKAN_SOFTWARE_RAM_BUDGET_MIB": str(budget_mib),
        })
        command = [
            sys.executable, str(RUNNER),
            "--db", str(args.db),
            "--model-id", args.model_id,
            "--prompt", args.prompt,
            "--max-prompt-tokens", str(args.max_prompt_tokens),
            "--decode-tokens", str(args.decode_tokens),
            "--tensor-cache-mib", str(args.tensor_cache_mib),
            "--seed", str(args.seed),
            "--output", str(report_path),
        ]
        run_started = time.perf_counter()
        with log_path.open("w", encoding="utf-8") as log:
            completed = subprocess.run(
                command, env=env, stdout=log, stderr=subprocess.STDOUT, check=False,
            )
        wall_seconds = time.perf_counter() - run_started
        item: dict[str, Any] = {
            "budget_mib": budget_mib,
            "returncode": completed.returncode,
            "report_path": str(report_path),
            "log_path": str(log_path),
            "process_wall_seconds": wall_seconds,
        }
        try:
            report = _read_report(report_path)
            _validate_report(report, budget_mib)
            compact = _compact_result(budget_mib, report, wall_seconds)
            tokens = [int(token) for token in compact["generated_token_ids"]]
            if common_tokens is None:
                common_tokens = tokens
            elif tokens != common_tokens:
                raise RuntimeError(
                    f"{budget_mib} MiB token IDs differ from the first passing budget"
                )
            item.update({"ok": completed.returncode == 0, "metrics": compact})
            if completed.returncode != 0:
                item["error"] = f"acceptance runner exited with status {completed.returncode}"
        except Exception as exc:
            item.update({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        results.append(item)
        if not item["ok"]:
            failed = True
            break

    comparison: dict[str, Any] | None = None
    if not failed and len(results) == len(args.budgets_mib):
        try:
            comparison = _validate_comparison(results)
        except Exception as exc:
            failed = True
            comparison = {"gate": "failed", "error": f"{type(exc).__name__}: {exc}"}

    summary = {
        "profile": "olmo3_mesa_software_vulkan_cache_budget_sweep",
        "classification": "Mesa llvmpipe/Lavapipe software Vulkan; not physical GPU performance",
        "ok": not failed and len(results) == len(args.budgets_mib),
        "comparison": comparison,
        "model_id": args.model_id,
        "checkpoint_db": str(args.db.resolve()),
        "prompt": args.prompt,
        "max_prompt_tokens": args.max_prompt_tokens,
        "decode_tokens": args.decode_tokens,
        "tensor_cache_mib": args.tensor_cache_mib,
        "seed": args.seed,
        "budgets_mib": args.budgets_mib,
        "results": results,
        "elapsed_seconds": time.perf_counter() - started,
        "note": "Each budget ran in a fresh process; all included runs passed full P6 parity, token, lifecycle, and fail-closed gates.",
    }
    rendered = json.dumps(summary, indent=2, sort_keys=True)
    summary_path = args.output_dir / "cache-budget-sweep.json"
    summary_path.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
