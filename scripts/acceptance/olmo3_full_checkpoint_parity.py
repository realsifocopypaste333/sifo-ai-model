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
    parser.add_argument(
        "--generation-prompt",
        default="Briefly explain what SQLite is and give one practical use.",
    )
    parser.add_argument("--generation-max-new-tokens", type=int, default=8)
    parser.add_argument("--tensor-cache-mib", type=int, default=48)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--rtol", type=float, default=5e-4)
    parser.add_argument("--atol", type=float, default=5e-5)
    args = parser.parse_args()

    if (
        args.max_prompt_tokens < 1
        or args.generation_max_new_tokens < 1
        or args.tensor_cache_mib < 1
        or args.threads < 1
    ):
        parser.error("prompt/generation token, cache and thread limits must be positive")
    snapshot_dir = args.snapshot_dir.expanduser().resolve()
    if not snapshot_dir.is_dir():
        parser.error(f"snapshot directory does not exist: {snapshot_dir}")
    for required in ("config.json", "model.safetensors", "tokenizer.json"):
        if not (snapshot_dir / required).is_file():
            parser.error(f"pinned snapshot is missing {required}: {snapshot_dir}")

    try:
        import torch
        from transformers import AutoTokenizer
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

    from sifo.runtime.chat_template import render_model_chat_template

    generation_messages = [{
        "role": "user",
        "content": args.generation_prompt,
    }]
    rendered_prompt = render_model_chat_template(
        checkpoint.store, args.model_id, generation_messages
    )
    sifo_prompt_ids = checkpoint.encode(rendered_prompt)
    if not sifo_prompt_ids:
        raise SystemExit("SIFO chat template produced an empty generation prompt")
    if len(sifo_prompt_ids) + args.generation_max_new_tokens > checkpoint.max_context:
        raise SystemExit("chat prompt plus generation exceeds the checkpoint context window")

    # The source weights are BF16, but converting them to FP32 in the reference
    # keeps operator arithmetic comparable to SIFO's FP32 CPU graph.
    reference_tokenizer = AutoTokenizer.from_pretrained(
        str(snapshot_dir),
        local_files_only=True,
        use_fast=True,
        fix_mistral_regex=True,
    )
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
        context_tokens=max(
            len(prompt_ids) + 1,
            len(sifo_prompt_ids) + args.generation_max_new_tokens,
        ),
        kv_dtype=np.float32,
    )
    try:
        stage_count = graph.profile.layers + 2  # embedding + every block + final norm
        sifo_stage_positions: list[list[np.ndarray]] = [
            [] for _ in range(stage_count)
        ]
        for position, token_id in enumerate(prompt_ids):
            _, stages = graph.forward_token_with_intermediates(
                int(token_id), position
            )
            if len(stages) != stage_count:
                raise RuntimeError(
                    f"SIFO returned {len(stages)} activation stages; expected {stage_count}"
                )
            for stage_index, activation in enumerate(stages):
                sifo_stage_positions[stage_index].append(activation[0].copy())
        sifo_stages = [
            np.stack(position_values, axis=0)
            for position_values in sifo_stage_positions
        ]
        sifo_hidden = sifo_stages[-1]
        sifo_logits = graph.logits(sifo_hidden[-1:])

        # Capture the official Transformers module boundaries directly. This
        # avoids relying on output_hidden_states semantics that can omit the
        # final decoder block's pre-norm output.
        reference_stages: dict[str, np.ndarray] = {}
        hook_handles = []

        def capture_hook(name: str):
            def _capture(_module, _inputs, output):
                tensor = output[0] if isinstance(output, tuple) else output
                reference_stages[name] = (
                    tensor.detach().to(dtype=torch.float32, device="cpu")
                    .numpy()[0].copy()
                )
            return _capture

        hook_handles.append(
            reference.model.embed_tokens.register_forward_hook(
                capture_hook("embedding")
            )
        )
        for layer_index, layer in enumerate(reference.model.layers):
            hook_handles.append(
                layer.register_forward_hook(capture_hook(f"layer_{layer_index}"))
            )
        hook_handles.append(
            reference.model.norm.register_forward_hook(capture_hook("final_norm"))
        )

        input_ids = torch.tensor([prompt_ids], dtype=torch.long, device="cpu")
        try:
            with torch.inference_mode():
                output = reference.model(
                    input_ids=input_ids,
                    use_cache=False,
                    return_dict=True,
                )
                reference_logits = (
                    reference.lm_head(output.last_hidden_state[:, -1:, :])
                    .squeeze(0)
                    .squeeze(0)
                    .cpu()
                    .numpy()
                )
        finally:
            for handle in hook_handles:
                handle.remove()

        stage_names = ["embedding"] + [
            f"layer_{index}" for index in range(graph.profile.layers)
        ] + ["final_norm"]
        stage_reports = []
        all_stages_match = True
        for stage_index, stage_name in enumerate(stage_names):
            if stage_name not in reference_stages:
                raise RuntimeError(
                    f"Transformers did not expose expected activation stage {stage_name}"
                )
            actual = sifo_stages[stage_index]
            expected = reference_stages[stage_name]
            if actual.shape != expected.shape:
                raise RuntimeError(
                    f"activation shape mismatch at {stage_name}: "
                    f"SIFO {actual.shape}, Transformers {expected.shape}"
                )
            metrics = _metrics(actual, expected)
            matches = bool(np.allclose(
                actual, expected, rtol=args.rtol, atol=args.atol
            ))
            all_stages_match = all_stages_match and matches
            stage_reports.append({
                "name": stage_name,
                "shape": list(actual.shape),
                **metrics,
                "matches": matches,
            })

        logits_metrics = _metrics(sifo_logits, reference_logits)
        logits_ok = bool(np.allclose(
            sifo_logits, reference_logits, rtol=args.rtol, atol=args.atol
        ))

        # Exercise the actual instruct path, not a raw text continuation. Render
        # the model-owned template through SIFO, then independently ask the
        # official tokenizer to render the same messages. Token IDs must agree
        # before either runtime is allowed to generate.
        official_prompt_ids = reference_tokenizer.apply_chat_template(
            generation_messages,
            tokenize=True,
            add_generation_prompt=True,
        )
        if hasattr(official_prompt_ids, "tolist"):
            official_prompt_ids = official_prompt_ids.tolist()
        official_prompt_ids = [int(token_id) for token_id in official_prompt_ids]
        if sifo_prompt_ids != official_prompt_ids:
            raise RuntimeError(
                "SIFO and official tokenizer produced different chat-template input IDs: "
                f"SIFO={sifo_prompt_ids}, Transformers={official_prompt_ids}"
            )

        sifo_generated_ids = graph.generate_token_ids(
            rendered_prompt,
            max_new_tokens=args.generation_max_new_tokens,
            temperature=0.0,
            top_k=1,
            top_p=1.0,
            seed=20261212,
        )
        reference_input_ids = torch.tensor(
            [official_prompt_ids], dtype=torch.long, device="cpu"
        )
        with torch.inference_mode():
            reference_sequences = reference.generate(
                input_ids=reference_input_ids,
                max_new_tokens=args.generation_max_new_tokens,
                do_sample=False,
                num_beams=1,
                use_cache=False,
                eos_token_id=checkpoint.config.get("eos_token_id"),
                pad_token_id=reference_tokenizer.pad_token_id,
            )
        reference_generated_ids = (
            reference_sequences[0, len(official_prompt_ids):].cpu().tolist()
        )
        sifo_text = checkpoint.decode(sifo_generated_ids, skip_special_tokens=True)
        transformers_text = reference_tokenizer.decode(
            reference_generated_ids, skip_special_tokens=True
        )
        token_ids_match = sifo_generated_ids == reference_generated_ids
        visible_text_nonempty = bool(sifo_text.strip() and transformers_text.strip())
        generation_ok = token_ids_match and visible_text_nonempty
        generation_report = {
            "prompt": args.generation_prompt,
            "prompt_token_count": len(official_prompt_ids),
            "max_new_tokens": args.generation_max_new_tokens,
            "sifo_token_ids": sifo_generated_ids,
            "transformers_token_ids": reference_generated_ids,
            "sifo_text": sifo_text,
            "transformers_text": transformers_text,
            "token_ids_match": token_ids_match,
            "visible_text_nonempty": visible_text_nonempty,
        }
        report = {
            "ok": bool(all_stages_match and logits_ok and generation_ok),
            "model_id": args.model_id,
            "upstream_revision": checkpoint.provenance["upstream_revision"],
            "prompt": args.prompt,
            "prompt_token_ids": prompt_ids,
            "prompt_token_count": len(prompt_ids),
            "activation_stage_count": len(stage_reports),
            "activation_stages": stage_reports,
            "logits_shape": list(sifo_logits.shape),
            "tolerance": {"rtol": args.rtol, "atol": args.atol},
            "logits": logits_metrics,
            "all_activation_stages_match": all_stages_match,
            "logits_match": logits_ok,
            "generation": generation_report,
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
