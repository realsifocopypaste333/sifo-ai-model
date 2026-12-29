#!/usr/bin/env python3
"""Reproducible microbenchmark for SIFO routing, SQLite memory search, and planning.

The benchmark excludes model generation and external network calls. Its results
describe the current Python/SQLite host; they are not model-inference timings.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import statistics
import tempfile
import time
from pathlib import Path
from typing import Callable

from sifo.orchestration.answering import AnswerOrchestrator
from sifo.orchestration.coordinator import SIFOCoordinator
from sifo.storage.knowledge_memory import SQLiteKnowledgeMemory


_QUERY = "Explain Linux kernel architecture, scheduler, and memory management."
_TARGET_CONTENT = (
    "Linux kernel architecture includes process scheduling, virtual memory, "
    "system calls, device drivers, filesystems, and inter-process communication. "
    "The scheduler selects runnable tasks and memory management maps virtual "
    "addresses to physical pages."
)


def _percentile(samples: list[float], fraction: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    index = max(0, min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1))
    return ordered[index]


def _summary(samples: list[float]) -> dict[str, float]:
    return {
        "min_ms": round(min(samples), 3),
        "mean_ms": round(statistics.fmean(samples), 3),
        "p50_ms": round(_percentile(samples, 0.50), 3),
        "p95_ms": round(_percentile(samples, 0.95), 3),
        "p99_ms": round(_percentile(samples, 0.99), 3),
        "max_ms": round(max(samples), 3),
    }


def _measure(iterations: int, operation: Callable[[], object]) -> list[float]:
    values: list[float] = []
    for _ in range(iterations):
        started = time.perf_counter_ns()
        operation()
        values.append((time.perf_counter_ns() - started) / 1_000_000)
    return values


def _populate_memory(memory: SQLiteKnowledgeMemory, records: int) -> None:
    items = [{
        "content": (
            f"Synthetic benchmark reference {index}. "
            "This entry covers distributed systems, storage, compilers, and testing. "
            f"Unique record identifier {index}."
        ),
        "source_type": "benchmark_fixture",
        "source_id": f"benchmark://reference/{index}",
        "title": f"Synthetic engineering reference {index}",
        "metadata": {"domain": "benchmark.local", "evidence_level": "fixture"},
    } for index in range(records - 1)]
    items.append({
        "content": _TARGET_CONTENT,
        "source_type": "benchmark_fixture",
        "source_id": "benchmark://linux-kernel",
        "title": "Linux kernel architecture and memory management",
        "metadata": {"domain": "benchmark.local", "evidence_level": "fixture"},
    })
    memory.remember_many(items, approved=True, actor="benchmark")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark SIFO route, local SQLite retrieval, and coordinator planning."
    )
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--records", type=int, default=200)
    args = parser.parse_args()

    if not 1 <= args.iterations <= 10_000:
        parser.error("--iterations must be between 1 and 10000")
    if not 0 <= args.warmup <= 1_000:
        parser.error("--warmup must be between 0 and 1000")
    if not 1 <= args.records <= 500:
        parser.error("--records must be between 1 and 500")

    with tempfile.TemporaryDirectory(prefix="sifo-answer-bench-") as temporary:
        root = Path(temporary)
        database = root / "orchestration.sqlite3"
        router = AnswerOrchestrator(database)
        coordinator = SIFOCoordinator(database, router)
        memory = SQLiteKnowledgeMemory(root / "knowledge.sqlite3")
        _populate_memory(memory, args.records)

        def search() -> object:
            return memory.search(_QUERY, limit=5, include_unverified=True)

        def route() -> object:
            return router.route(_QUERY)

        def coordinate() -> object:
            return coordinator.coordinate(
                _QUERY,
                memory_enabled=True,
                memory_reviewed_only=False,
                allow_web_search=False,
                memory_search=memory.search,
                web_search=None,
                page_fetch=None,
            )

        for _ in range(args.warmup):
            route()
            search()
            coordinate()

        result = {
            "benchmark": "sifo-answer-orchestration-v1",
            "python": platform.python_version(),
            "platform": platform.platform(),
            "iterations": args.iterations,
            "warmup": args.warmup,
            "knowledge_records": args.records,
            "fts5_available": memory.fts5_available,
            "web_search_enabled": False,
            "model_inference_included": False,
            "metrics": {
                "route": _summary(_measure(args.iterations, route)),
                "local_sqlite_memory_search": _summary(_measure(args.iterations, search)),
                "coordinator_end_to_end_before_inference": _summary(
                    _measure(args.iterations, coordinate)
                ),
            },
            "note": (
                "Synthetic local data; excludes model prefill/decode, external network latency, "
                "production disk contention, and hardware-normalised comparisons."
            ),
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
