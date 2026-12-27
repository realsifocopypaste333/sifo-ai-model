#!/usr/bin/env python3
"""Compare the full SQLite-native OLMo 3 forward graph with official Transformers.

This is an opt-in acceptance script: it loads the pinned local Hugging Face
snapshot as a CPU reference, reads the matching model from SQLite through SIFO,
and compares the last hidden state at every prompt position plus the final
vocabulary logits. It does not contact Ollama or any external inference server.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np


def _metrics(actual: np.ndarray, expected: np.ndarray) -> dict[str, float]:
    actual = np.asarray(actual, dtype=np.float32)
    expected = np.asarray(expected, dtype=np.float32)
    difference = actual - expected
    actual_flat = actual.reshape(-1)
    expected_flat = expected.reshape(-1)
    denominator = float(np.linalg.norm(actual_flat) * np.linalg.norm(expected_flat))
    cosine = (
        float(np.dot(actual_flat, expected_flat) / denominator)
        if denominator > 0
        else 1.0
    )
    return {
        "max_absolute_error": float(np.max(np.abs(difference))),
        "mean_absolute_error": float(np.mean(np.abs(difference))),
        "rms_error": float(np.sqrt(np.mean(np.square(difference)))),
        "cosine_similarity": cosine,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path, help="SIFO SQLite model store")
    parser.add_argument("--snapshot-dir", required=True, type=Path, help="local pinned HF snapshot")
    parser.add_argument("--model-id", default="olmo3-1b-stage4-instruct")
    parser.add_argument("--prompt", default="Hello.")
    parser.add_argument("--max-prompt-tokens", type=int, default=4)
    parser.add_argument("--tensor-cache-mib", type=int, default=48)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--rtol", type=float, default=5e-4)
    parser.add_argument("--atol", type=float, default=5e-5)
    args = parser.parse_args()

    if args.max_prompt_tokens < 1 or args.tensor_cache_mib < 1 or args.threads < 1:
        parser.error("token, cache and thread limits must be positive")
    snapshot_dir = args.snapshot_dir.expanduser().resolve()
    if not snapshot_dir.is_dir():
        parser.error(f"snapshot directory does not exist: {snapshot_dir}")
    for required in ("config.json", "model.safetensors", "tokenizer.json"):
        if not (snapshot_dir / required).is_file():
            parser.error(f"pinned snapshot is missing {required}: {snapshot_dir}")

    try:
        import torch
        from transformers.models.olmo3.modeling_olmo3 import Olmo3ForCausalLM
    except ImportError as exc:
        raise SystemExit(
            "Full-checkpoint reference parity requires the optional 'reference' dependencies"
        ) from exc

    torch.set_num_threads(args.threads)
    torch.manual_seed(20261212)
    started = time.perf_counter()

    from sifo.runtime.olmo3_graph import OLMo3CPUReferenceGraph
    from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model
    from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
    from sifo.storage.model_store import SQLiteModelStore

    checkpoint = SQLiteOLMo3Checkpoint(SQLiteModelStore(args.db), args.model_id)
    prompt_ids = checkpoint.encode(args.prompt)
    if not prompt_ids:
        raise SystemExit("SIFO tokenizer returned an empty prompt")
    prompt_ids = prompt_ids[: args.max_prompt_tokens]
    if len(prompt_ids) > checkpoint.max_context:
        raise SystemExit("prompt exceeds the checkpoint context window")

    # The source weights are BF16, but converting them to FP32 in the reference
    # keeps operator arithmetic comparable to SIFO's FP32 CPU graph.
    reference = Olmo3ForCausalLM.from_pretrained(
        str(snapshot_dir),
        torch_dtype=torch.float32,
        local_files_only=True,
        low_cpu_mem_usage=True,
        attn_implementation="eager",
    ).cpu().eval()
    reference.config.use_cache = False
    model = SQLiteNativeOLMo3Model(
        checkpoint,
        tensor_cache_bytes=args.tensor_cache_mib * 1024 * 1024,
    )
    graph = OLMo3CPUReferenceGraph(
        model,
        context_tokens=max(len(prompt_ids) + 1, 8),
        kv_dtype=np.float32,
    )
    try:
        sifo_hidden = np.concatenate(
            [
                graph.forward_token(int(token_id), position)
                for position, token_id in enumerate(prompt_ids)
            ],
            axis=0,
        )
        sifo_logits = graph.logits(sifo_hidden[-1:])

        input_ids = torch.tensor([prompt_ids], dtype=torch.long, device="cpu")
        with torch.inference_mode():
            output = reference.model(
                input_ids=input_ids,
                use_cache=False,
                return_dict=True,
            )
            reference_hidden = output.last_hidden_state[0].cpu().numpy()
            reference_logits = (
                reference.lm_head(output.last_hidden_state[:, -1:, :])
                .squeeze(0)
                .squeeze(0)
                .cpu()
                .numpy()
            )

        hidden_metrics = _metrics(sifo_hidden, reference_hidden)
        logits_metrics = _metrics(sifo_logits, reference_logits)
        hidden_ok = np.allclose(
            sifo_hidden, reference_hidden, rtol=args.rtol, atol=args.atol
        )
        logits_ok = np.allclose(
            sifo_logits, reference_logits, rtol=args.rtol, atol=args.atol
        )
        report = {
            "ok": bool(hidden_ok and logits_ok),
            "model_id": args.model_id,
            "upstream_revision": checkpoint.provenance["upstream_revision"],
            "prompt": args.prompt,
            "prompt_token_ids": prompt_ids,
            "prompt_token_count": len(prompt_ids),
            "hidden_state_shape": list(sifo_hidden.shape),
            "logits_shape": list(sifo_logits.shape),
            "tolerance": {"rtol": args.rtol, "atol": args.atol},
            "hidden_states": hidden_metrics,
            "logits": logits_metrics,
            "hidden_states_match": bool(hidden_ok),
            "logits_match": bool(logits_ok),
            "torch_version": torch.__version__,
            "transformers_version": __import__("transformers").__version__,
            "elapsed_seconds": time.perf_counter() - started,
        }
        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1
    finally:
        model.close()
        del reference


if __name__ == "__main__":
    sys.exit(main())
