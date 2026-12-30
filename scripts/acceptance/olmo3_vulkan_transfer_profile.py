#!/usr/bin/env python3
"""Capture a reproducible Vulkan transfer profile for checkpoint-backed OLMo 3 generation.

Run this on the target Vulkan machine with the already-imported SQLite checkpoint.
The script exercises the native DeviceTensor graph, performs a real prompt
prefill and greedy multi-token decode, and emits backend plus per-operation
telemetry as machine-readable JSON.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path, help="SQLite model store")
    parser.add_argument("--model-id", default="olmo3-1b-stage4-instruct")
    parser.add_argument("--prompt", default="Explain how Vulkan compute dispatch works.")
    parser.add_argument("--max-prompt-tokens", type=int, default=8)
    parser.add_argument(
        "--decode-tokens", type=int, default=4,
        help="number of generated tokens after device prefill",
    )
    parser.add_argument("--tensor-cache-mib", type=int, default=48)
    parser.add_argument(
        "--kv-dtype", choices=("float16",), default="float16",
        help="device-resident OLMo 3 KV cache currently uses FP16",
    )
    parser.add_argument("--output", type=Path, help="optional JSON report path")
    args = parser.parse_args()

    if min(args.max_prompt_tokens, args.decode_tokens, args.tensor_cache_mib) < 1:
        parser.error("prompt, decode and cache limits must be positive")
    if not args.db.is_file():
        parser.error(f"SQLite model store does not exist: {args.db}")

    from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model
    from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
    from sifo.runtime.vulkan_backend import VulkanComputeBackend
    from sifo.storage.model_store import SQLiteModelStore

    started = time.perf_counter()
    backend = VulkanComputeBackend()
    model = None
    try:
        checkpoint = SQLiteOLMo3Checkpoint(SQLiteModelStore(args.db), args.model_id)
        prompt_ids = checkpoint.encode(args.prompt)[: args.max_prompt_tokens]
        if not prompt_ids:
            raise SystemExit("checkpoint tokenizer returned an empty prompt")
        if len(prompt_ids) + args.decode_tokens > checkpoint.max_context:
            raise SystemExit("prompt plus decode tokens exceed checkpoint context")

        model = SQLiteNativeOLMo3Model(
            checkpoint,
            tensor_cache_bytes=args.tensor_cache_mib * 1024 * 1024,
        )
        events: list[dict[str, object]] = []
        generation_started = time.perf_counter()
        generated_ids = model.generate_device(
            prompt_ids,
            backend=backend,
            max_new_tokens=args.decode_tokens,
            context_tokens=len(prompt_ids) + args.decode_tokens,
            temperature=0.0,
            top_k=1,
            top_p=1.0,
            repeat_penalty=1.0,
            eos_token_id=None,
            rng=np.random.default_rng(20261230),
            telemetry_callback=events.append,
        )
        generation_seconds = time.perf_counter() - generation_started
        stats = backend.cache_stats()
        adapter = dict(backend.adapter_info)
        adapter_type = str(adapter.get("adapter_type", "unknown")).lower()
        report = {
            "ok": True,
            "profile": "olmo3_checkpoint_vulkan_transfer",
            "execution_class": (
                "software_vulkan" if "cpu" in adapter_type or "software" in adapter_type
                else "vulkan_adapter_unclassified"
            ),
            "model_id": args.model_id,
            "upstream_revision": checkpoint.provenance.get("upstream_revision"),
            "checkpoint_db": str(args.db.resolve()),
            "prompt": args.prompt,
            "prompt_token_ids": [int(token) for token in prompt_ids],
            "prompt_token_count": len(prompt_ids),
            "requested_decode_tokens": args.decode_tokens,
            "generated_token_ids": [int(token) for token in generated_ids],
            "generated_token_count": len(generated_ids),
            "generated_text": checkpoint.decode(
                generated_ids, skip_special_tokens=True
            ),
            "kv_dtype": args.kv_dtype,
            "precision": getattr(model, "projection_weight_format", "checkpoint-default"),
            "adapter": adapter,
            "device_limits": dict(backend.device_limits),
            "memory_budget_source": backend.memory_budget_source,
            "device_memory_total_bytes": backend.device_memory_total_bytes,
            "device_memory_available_bytes_at_start": backend.device_memory_available_bytes,
            "generation_seconds": generation_seconds,
            "generation_tokens_per_second": (
                len(generated_ids) / generation_seconds if generation_seconds > 0 else 0.0
            ),
            "elapsed_seconds": time.perf_counter() - started,
            "operation_events": events,
            "backend_stats": stats,
            "command": " ".join(sys.argv),
            "note": (
                "This report measures the native DeviceTensor generation path. "
                "Software Vulkan results are not physical-GPU performance claims."
            ),
        }
        rendered = json.dumps(report, indent=2, sort_keys=True)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
        return 0
    finally:
        if model is not None:
            model.close()
        backend.close()


if __name__ == "__main__":
    sys.exit(main())
