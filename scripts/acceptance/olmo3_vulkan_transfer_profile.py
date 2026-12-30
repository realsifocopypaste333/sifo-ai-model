#!/usr/bin/env python3
"""Capture a reproducible Vulkan transfer profile for checkpoint-backed OLMo 3 generation.

Run this on the target Vulkan machine with the already-imported SQLite checkpoint.
The script performs a real prompt prefill and greedy multi-token decode, then
prints the complete backend telemetry as machine-readable JSON.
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
        help="number of generated-token forward passes after prefill",
    )
    parser.add_argument("--tensor-cache-mib", type=int, default=48)
    parser.add_argument("--kv-dtype", choices=("float16", "float32"), default="float16")
    parser.add_argument("--output", type=Path, help="optional JSON report path")
    args = parser.parse_args()

    if min(args.max_prompt_tokens, args.decode_tokens, args.tensor_cache_mib) < 1:
        parser.error("prompt, decode and cache limits must be positive")
    if not args.db.is_file():
        parser.error(f"SQLite model store does not exist: {args.db}")

    from sifo.runtime.olmo3_graph import OLMo3CPUReferenceGraph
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
        if len(prompt_ids) + args.decode_tokens + 1 > checkpoint.max_context:
            raise SystemExit("prompt plus decode tokens exceed checkpoint context")

        model = SQLiteNativeOLMo3Model(
            checkpoint,
            tensor_cache_bytes=args.tensor_cache_mib * 1024 * 1024,
        )
        graph = OLMo3CPUReferenceGraph(
            model,
            context_tokens=len(prompt_ids) + args.decode_tokens + 1,
            backend=backend,
            kv_dtype=np.dtype(args.kv_dtype),
        )
        # Disable EOS stopping only in this in-memory profile run so the
        # requested number of decode forward passes is always measured.
        original_eos = checkpoint.config.get("eos_token_id")
        checkpoint.config["eos_token_id"] = -1
        try:
            generated_text = graph.generate(
                args.prompt,
                prompt_token_ids=prompt_ids,
                max_new_tokens=args.decode_tokens + 1,
                temperature=0.0,
                top_k=1,
                top_p=1.0,
                seed=20261230,
            )
        finally:
            checkpoint.config["eos_token_id"] = original_eos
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
            "requested_decode_forward_passes": args.decode_tokens,
            "eos_stopping_disabled_for_fixed_profile_length": True,
            "generated_token_ids": [
                int(token) for token in graph.last_generated_token_ids
            ],
            "generated_token_count": len(graph.last_generated_token_ids),
            "kv_dtype": args.kv_dtype,
            "precision": getattr(model, "projection_weight_format", "checkpoint-default"),
            "adapter": adapter,
            "device_limits": dict(backend.device_limits),
            "memory_budget_source": backend.memory_budget_source,
            "device_memory_total_bytes": backend.device_memory_total_bytes,
            "device_memory_available_bytes_at_start": backend.device_memory_available_bytes,
            "elapsed_seconds": time.perf_counter() - started,
            "backend_stats": stats,
            "generated_text": generated_text,
            "command": " ".join(sys.argv),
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
