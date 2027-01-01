#!/usr/bin/env python3
"""Qualify full SQLite-backed OLMo 3 inference on Mesa software Vulkan.

This is the full-checkpoint P6 software-driver acceptance entry point. It exercises
the actual resident DeviceTensor graph, compares hidden states/logits with the
independent SIFO CPU reference, and compares deterministic generated token IDs.
It is not physical GPU qualification and must never be reported as hardware acceleration.
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from pathlib import Path
from threading import Event
from typing import Any, Callable

import numpy as np


def _metrics(actual: np.ndarray, expected: np.ndarray) -> dict[str, float]:
    actual = np.asarray(actual, dtype=np.float32)
    expected = np.asarray(expected, dtype=np.float32)
    difference = actual - expected
    left = actual.reshape(-1)
    right = expected.reshape(-1)
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    cosine = float(np.dot(left, right) / denominator) if denominator else 1.0
    return {
        "max_absolute_error": float(np.max(np.abs(difference))),
        "mean_absolute_error": float(np.mean(np.abs(difference))),
        "rms_error": float(np.sqrt(np.mean(np.square(difference)))),
        "cosine_similarity": cosine,
    }


def _validate_software_adapter(adapter_info: dict[str, Any]) -> None:
    """Require Mesa's CPU Vulkan driver, never a generic CPU/non-Vulkan adapter."""
    adapter_type = str(adapter_info.get("adapter_type", "unknown")).strip().lower()
    backend_type = str(adapter_info.get("backend_type", "")).strip().lower()
    adapter_identity = " ".join(
        str(adapter_info.get(field, ""))
        for field in ("description", "device", "vendor")
    ).casefold()
    if backend_type != "vulkan":
        raise RuntimeError(
            "P6-SOFTWARE requires the Vulkan backend; "
            f"selected backend_type={backend_type!r}"
        )
    if adapter_type not in {"cpu", "software"}:
        raise RuntimeError(
            "P6-SOFTWARE requires a software Vulkan adapter; "
            f"selected adapter_type={adapter_type!r}"
        )
    if "mesa" not in adapter_identity or not any(
        driver in adapter_identity for driver in ("lavapipe", "llvmpipe")
    ):
        raise RuntimeError(
            "P6-SOFTWARE requires Mesa Lavapipe/llvmpipe; "
            f"selected adapter identity={adapter_identity!r}"
        )


def _peak_rss_bytes() -> int:
    value = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return value if sys.platform == "darwin" else value * 1024


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path, help="verified SQLite checkpoint store")
    parser.add_argument("--model-id", default="olmo3-1b-stage4-instruct")
    parser.add_argument("--prompt", default="Hello. Briefly explain what SQLite is.")
    parser.add_argument("--max-prompt-tokens", type=int, default=4)
    parser.add_argument("--decode-tokens", type=int, default=2)
    parser.add_argument("--tensor-cache-mib", type=int, default=48)
    parser.add_argument("--rtol", type=float, default=1e-2)
    parser.add_argument("--atol", type=float, default=1e-2)
    parser.add_argument("--seed", type=int, default=20261230)
    parser.add_argument("--output", type=Path, required=True)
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
    backend = None
    model = None
    report: dict[str, Any] = {
        "qualification_scope": "P6-SOFTWARE",
        "physical_gpu_qualification": "NOT_RUN",
        "ok": False,
        "model_id": args.model_id,
        "prompt": args.prompt,
        "command": " ".join(sys.argv),
    }
    try:
        backend = VulkanComputeBackend(
            force_fallback_adapter=True,
            allow_software_adapter=True,
        )
        adapter = dict(backend.adapter_info)
        _validate_software_adapter(adapter)

        checkpoint = SQLiteOLMo3Checkpoint(SQLiteModelStore(args.db), args.model_id)
        prompt_ids = checkpoint.encode(args.prompt)[: args.max_prompt_tokens]
        if not prompt_ids:
            raise RuntimeError("checkpoint tokenizer returned an empty prompt")
        selected_context = len(prompt_ids) + args.decode_tokens
        if selected_context > checkpoint.max_context:
            raise RuntimeError("prompt plus decode length exceeds checkpoint context")

        model = SQLiteNativeOLMo3Model(
            checkpoint,
            tensor_cache_bytes=args.tensor_cache_mib * 1024 * 1024,
        )
        cpu_graph = OLMo3CPUReferenceGraph(
            model, context_tokens=selected_context, kv_dtype=np.float16,
        )
        cpu_layer_outputs: list[np.ndarray] = []
        cpu_hidden = cpu_graph.prefill_tokens(
            prompt_ids,
            layer_callback=lambda _index, value: cpu_layer_outputs.append(
                np.asarray(value, dtype=np.float32).copy()
            ),
        )
        cpu_logits = cpu_graph.logits(cpu_hidden[-1:])

        device_graph = model.create_device_graph(
            backend, context_tokens=selected_context,
        )
        prompt_tensor = hidden_tensor = logits_tensor = None
        device_layer_outputs: list[np.ndarray] = []
        try:
            embeddings = np.asarray(model.embedding_rows(prompt_ids), dtype=np.float32)
            prompt_tensor = backend.upload_tensor(
                embeddings, label="p6-software-full-checkpoint-prompt",
            )
            cold_prefill_started = time.perf_counter()
            hidden_tensor = device_graph.forward(
                prompt_tensor,
                layer_callback=lambda _index, value: device_layer_outputs.append(
                    backend.readback_tensor(value)
                ),
            )
            cold_prefill_seconds = time.perf_counter() - cold_prefill_started
            device_hidden = backend.readback_tensor(hidden_tensor)
            logits_tensor = device_graph.project_logits(
                hidden_tensor, output_head_name=model.output_vocab_tensor_name,
            )
            device_logits = backend.readback_tensor(logits_tensor)
        finally:
            if logits_tensor is not None and not logits_tensor.closed:
                logits_tensor.close()
            if hidden_tensor is not None and not hidden_tensor.closed:
                hidden_tensor.close()
            if prompt_tensor is not None and not prompt_tensor.closed:
                prompt_tensor.close()
            device_graph.close()

        if device_hidden.shape != cpu_hidden.shape:
            raise RuntimeError(
                f"hidden-state shape mismatch: Vulkan {device_hidden.shape}, CPU {cpu_hidden.shape}"
            )
        if device_logits.shape != cpu_logits.shape:
            raise RuntimeError(
                f"logits shape mismatch: Vulkan {device_logits.shape}, CPU {cpu_logits.shape}"
            )
        hidden_metrics = _metrics(device_hidden, cpu_hidden)
        logits_metrics = _metrics(device_logits, cpu_logits)
        hidden_match = bool(np.allclose(
            device_hidden, cpu_hidden, rtol=args.rtol, atol=args.atol,
        ))
        logits_match = bool(np.allclose(
            device_logits, cpu_logits, rtol=args.rtol, atol=args.atol,
        ))
        expected_layers = int(model.profile.layers)
        if len(cpu_layer_outputs) != expected_layers or len(device_layer_outputs) != expected_layers:
            raise RuntimeError(
                "per-layer parity instrumentation count mismatch: "
                f"expected {expected_layers}, CPU={len(cpu_layer_outputs)}, "
                f"Vulkan={len(device_layer_outputs)}"
            )
        layer_parity = []
        for layer_index, (cpu_layer, device_layer) in enumerate(
            zip(cpu_layer_outputs, device_layer_outputs)
        ):
            if cpu_layer.shape != device_layer.shape:
                raise RuntimeError(
                    f"layer {layer_index} shape mismatch: CPU {cpu_layer.shape}, "
                    f"Vulkan {device_layer.shape}"
                )
            metrics = _metrics(device_layer, cpu_layer)
            matched = bool(np.allclose(
                device_layer, cpu_layer, rtol=args.rtol, atol=args.atol,
            ))
            layer_parity.append({
                "layer_index": layer_index,
                "shape": list(device_layer.shape),
                **metrics,
                "match": matched,
            })
        all_layers_match = all(item["match"] for item in layer_parity)

        cpu_generation = OLMo3CPUReferenceGraph(
            model, context_tokens=selected_context, kv_dtype=np.float16,
        )
        cpu_text = cpu_generation.generate(
            args.prompt,
            prompt_token_ids=prompt_ids,
            max_new_tokens=args.decode_tokens,
            temperature=0.0,
            top_k=1,
            top_p=1.0,
            repeat_penalty=1.0,
            seed=args.seed,
        )
        cpu_token_ids = [int(token) for token in cpu_generation.last_generated_token_ids]

        eos_token_id = checkpoint.config.get("eos_token_id")
        generation_timings: list[dict[str, Any]] = []
        stats_before_generation = backend.cache_stats()
        generation_started = time.perf_counter()
        device_token_ids = model.generate_device(
            prompt_ids,
            backend=backend,
            max_new_tokens=args.decode_tokens,
            context_tokens=selected_context,
            temperature=0.0,
            top_k=1,
            top_p=1.0,
            repeat_penalty=1.0,
            eos_token_id=eos_token_id,
            rng=np.random.default_rng(args.seed),
            telemetry_callback=generation_timings.append,
        )
        generation_wall_seconds = time.perf_counter() - generation_started
        generation_stats = backend.cache_stats()
        device_token_ids = [int(token) for token in device_token_ids]
        cpu_text_from_ids = checkpoint.decode(cpu_token_ids)
        device_text = checkpoint.decode(device_token_ids)
        token_match = cpu_token_ids == device_token_ids

        # Prove the same backend supports repeated successful sessions and
        # exception/cancellation cleanup without leaking resident DeviceTensors.
        resident_bytes_after_generation = int(
            backend.cache_stats().get("resident_tensor_bytes", 0)
        )
        repeated_session_ids = model.generate_device(
            prompt_ids,
            backend=backend,
            max_new_tokens=1,
            context_tokens=len(prompt_ids) + 1,
            temperature=0.0,
            top_k=1,
            top_p=1.0,
            repeat_penalty=1.0,
            eos_token_id=eos_token_id,
            rng=np.random.default_rng(args.seed),
        )
        resident_bytes_after_repeat = int(
            backend.cache_stats().get("resident_tensor_bytes", 0)
        )
        if not repeated_session_ids or repeated_session_ids[0] != device_token_ids[0]:
            raise RuntimeError("repeated Vulkan session did not reproduce the first token")
        if resident_bytes_after_repeat != resident_bytes_after_generation:
            raise RuntimeError(
                "repeated Vulkan session leaked resident tensors: "
                f"before={resident_bytes_after_generation}, after={resident_bytes_after_repeat}"
            )

        def fail_after_prefill(event):
            if event["operation"] == "prefill":
                raise RuntimeError("injected telemetry callback exception")

        try:
            model.generate_device(
                prompt_ids,
                backend=backend,
                max_new_tokens=1,
                context_tokens=len(prompt_ids) + 1,
                temperature=0.0,
                top_k=1,
                top_p=1.0,
                repeat_penalty=1.0,
                eos_token_id=eos_token_id,
                rng=np.random.default_rng(args.seed),
                telemetry_callback=fail_after_prefill,
            )
        except RuntimeError as exc:
            if "injected telemetry callback exception" not in str(exc):
                raise
        else:
            raise RuntimeError("exception-path cleanup injection did not raise")
        resident_bytes_after_exception = int(
            backend.cache_stats().get("resident_tensor_bytes", 0)
        )
        if resident_bytes_after_exception != resident_bytes_after_generation:
            raise RuntimeError(
                "exception path leaked resident tensors: "
                f"before={resident_bytes_after_generation}, after={resident_bytes_after_exception}"
            )

        cancelled = Event()
        cancelled.set()
        from sifo.runtime.olmo3_graph import GenerationCancelledError
        try:
            model.generate_device(
                prompt_ids,
                backend=backend,
                max_new_tokens=1,
                context_tokens=len(prompt_ids) + 1,
                cancel_event=cancelled,
                rng=np.random.default_rng(args.seed),
            )
        except GenerationCancelledError:
            pass
        else:
            raise RuntimeError("pre-cancelled full-checkpoint session was not cancelled")
        resident_bytes_after_cancel = int(
            backend.cache_stats().get("resident_tensor_bytes", 0)
        )
        if resident_bytes_after_cancel != resident_bytes_after_generation:
            raise RuntimeError("pre-cancelled session changed resident tensor accounting")

        # Exercise real full-checkpoint graph construction/execution under injected
        # Vulkan failures. Guard the CPU projection entry points so any attempted
        # model-arithmetic fallback fails the acceptance run immediately.
        cpu_arithmetic_fallback_calls: list[str] = []

        def deny_cpu_projection(*_args, **_kwargs):
            cpu_arithmetic_fallback_calls.append("linear")
            raise AssertionError("CPU model arithmetic fallback invoked")

        original_linear = model.linear
        original_linear_many = getattr(model, "linear_many", None)
        model.linear = deny_cpu_projection
        if callable(original_linear_many):
            model.linear_many = deny_cpu_projection

        def inject_and_expect_failure(
            name: str, target: Any, attribute: str,
            injected: Callable[..., Any], expected_text: str,
        ) -> dict[str, Any]:
            original = getattr(target, attribute)
            before_resident_bytes = int(
                backend.cache_stats().get("resident_tensor_bytes", 0)
            )
            setattr(target, attribute, injected)
            try:
                try:
                    model.generate_device(
                        prompt_ids,
                        backend=backend,
                        max_new_tokens=1,
                        context_tokens=len(prompt_ids) + 1,
                        temperature=0.0,
                        top_k=1,
                        top_p=1.0,
                        repeat_penalty=1.0,
                        eos_token_id=eos_token_id,
                        rng=np.random.default_rng(args.seed),
                    )
                except Exception as exc:
                    if expected_text not in str(exc).lower():
                        raise RuntimeError(
                            f"{name} injection produced an unexpected error: "
                            f"{type(exc).__name__}: {exc}"
                        ) from exc
                    after_resident_bytes = int(
                        backend.cache_stats().get("resident_tensor_bytes", 0)
                    )
                    if after_resident_bytes != before_resident_bytes:
                        raise RuntimeError(
                            f"{name} injection leaked resident tensors: "
                            f"before={before_resident_bytes}, after={after_resident_bytes}"
                        ) from exc
                    return {
                        "fault": name,
                        "passed": True,
                        "observed_error_type": type(exc).__name__,
                        "observed_error": str(exc),
                        "resident_tensor_bytes_before": before_resident_bytes,
                        "resident_tensor_bytes_after": after_resident_bytes,
                    }
                raise RuntimeError(f"{name} injection did not fail closed")
            finally:
                setattr(target, attribute, original)

        try:
            original_pipelines = backend._operator_pipelines
            backend._operator_pipelines = None
            fault_results = []
            try:
                fault_results.append(inject_and_expect_failure(
                    "missing_kernel", backend, "_ensure_operator_pipelines",
                    lambda: (_ for _ in ()).throw(
                        RuntimeError("injected missing kernel")
                    ),
                    "missing kernel",
                ))
            finally:
                backend._operator_pipelines = original_pipelines

            factory = backend._tensor_factory
            fault_results.append(inject_and_expect_failure(
                "allocation_failure", factory, "empty",
                lambda *_args, **_kwargs: (_ for _ in ()).throw(
                    MemoryError("injected allocation failure")
                ),
                "allocation failure",
            ))
            fault_results.append(inject_and_expect_failure(
                "dispatch_failure", backend, "matmul_device",
                lambda *_args, **_kwargs: (_ for _ in ()).throw(
                    RuntimeError("injected dispatch failure")
                ),
                "dispatch failure",
            ))
            fault_results.append(inject_and_expect_failure(
                "device_loss", backend, "rms_norm_device",
                lambda *_args, **_kwargs: (_ for _ in ()).throw(
                    RuntimeError("injected device loss")
                ),
                "device loss",
            ))
        finally:
            model.linear = original_linear
            if callable(original_linear_many):
                model.linear_many = original_linear_many

        if cpu_arithmetic_fallback_calls:
            raise RuntimeError(
                "CPU model arithmetic fallback was invoked during Vulkan fault injection"
            )

        stats = backend.cache_stats()

        def latency_summary(operation: str) -> dict[str, float | int]:
            samples = [
                float(item["elapsed_seconds"])
                for item in generation_timings if item["operation"] == operation
            ]
            if not samples:
                return {"samples": 0, "p50_seconds": 0.0, "p95_seconds": 0.0}
            return {
                "samples": len(samples),
                "p50_seconds": float(np.percentile(samples, 50)),
                "p95_seconds": float(np.percentile(samples, 95)),
            }

        timed_seconds = sum(
            float(item["elapsed_seconds"]) for item in generation_timings
        )
        per_token_attribution = [
            {
                key: item[key]
                for key in (
                    "operation", "token_index", "dispatches_delta",
                    "upload_bytes_delta", "readback_bytes_delta",
                    "queue_wait_calls_delta", "queue_wait_microseconds_delta",
                    "resident_tensor_bytes_after", "device_buffer_bytes_after",
                )
                if key in item
            }
            for item in generation_timings
            if item.get("operation") in {
                "sampling", "decode_embedding_upload", "decode_forward"
            }
        ]
        expected_token_events = len(device_token_ids) + 2 * max(
            0, len(device_token_ids) - 1
        )
        attribution_match = (
            len(per_token_attribution) == expected_token_events
            and all(
                all(key in item for key in (
                    "dispatches_delta", "upload_bytes_delta", "readback_bytes_delta",
                    "queue_wait_calls_delta", "queue_wait_microseconds_delta",
                ))
                for item in per_token_attribution
            )
        )
        report["software_driver_benchmark"] = {
            "classification": "Mesa software Vulkan; not physical GPU performance",
            "cold_prefill_seconds": float(cold_prefill_seconds),
            "warm_prefill_seconds": next(
                (
                    float(item["elapsed_seconds"]) for item in generation_timings
                    if item["operation"] == "prefill"
                ),
                None,
            ),
            "decode_forward_latency": latency_summary("decode_forward"),
            "sampling_latency": latency_summary("sampling"),
            "generation_wall_seconds": float(generation_wall_seconds),
            "measured_generation_tokens": len(device_token_ids),
            "generation_tokens_per_second": (
                float(len(device_token_ids) / generation_wall_seconds)
                if generation_wall_seconds > 0 else 0.0
            ),
            "measured_operation_tokens_per_second": (
                float(len(device_token_ids) / timed_seconds) if timed_seconds > 0 else 0.0
            ),
            "dispatches": int(
                generation_stats.get("dispatches", 0)
                - stats_before_generation.get("dispatches", 0)
            ),
            "queue_wait_calls": int(sum(
                value - stats_before_generation.get(key, 0)
                for key, value in generation_stats.items()
                if key.startswith("queue_wait_") and key.endswith("_calls")
            )),
            "queue_wait_microseconds": int(sum(
                value - stats_before_generation.get(key, 0)
                for key, value in generation_stats.items()
                if key.startswith("queue_wait_") and key.endswith("_us")
            )),
            "upload_bytes": int(
                generation_stats.get("upload_bytes", 0)
                - stats_before_generation.get("upload_bytes", 0)
            ),
            "readback_bytes": int(
                generation_stats.get("readback_bytes", 0)
                - stats_before_generation.get("readback_bytes", 0)
            ),
            "per_layer_parity_readback_bytes": int(sum(
                value.nbytes for value in device_layer_outputs
            )),
            "peak_host_rss_bytes": _peak_rss_bytes(),
            "peak_host_staging_bytes": int(stats.get("peak_host_staging_bytes", 0)),
            "peak_device_buffer_bytes": int(stats.get("peak_device_buffer_bytes", 0)),
            "raw_generation_timing_samples": generation_timings,
            "per_token_attribution": per_token_attribution,
            "per_token_attribution_match": attribution_match,
            "session_setup_attribution": next(
                (
                    item for item in generation_timings
                    if item["operation"] == "session_setup"
                ),
                None,
            ),
            "prefill_embedding_upload_attribution": next(
                (
                    item for item in generation_timings
                    if item["operation"] == "prefill_embedding_upload"
                ),
                None,
            ),
        }
        report["backend_stats"] = stats
        expected_sampling_readback_bytes = (
            len(device_token_ids) * np.dtype(np.uint32).itemsize
        )
        actual_sampling_readback_bytes = int(
            generation_stats.get("transfer_sampling_device_tensor_readback_bytes", 0)
            - stats_before_generation.get("transfer_sampling_device_tensor_readback_bytes", 0)
        )
        if actual_sampling_readback_bytes != expected_sampling_readback_bytes:
            raise RuntimeError(
                "resident sampler readback contract failed: expected "
                f"{expected_sampling_readback_bytes} scalar-token bytes, observed "
                f"{actual_sampling_readback_bytes}"
            )
        if int(stats.get("model_cache_runtime_fallbacks", 0)) != 0:
            raise RuntimeError("Vulkan model-cache runtime fallback was observed")
        if int(stats.get("host_kv_bytes", 0)) != 0:
            raise RuntimeError("host-resident KV state was observed on the device path")

        report.update({
            "ok": bool(
                hidden_match and logits_match and all_layers_match and token_match
                and len(fault_results) == 4
                and all(item["passed"] for item in fault_results)
                and not cpu_arithmetic_fallback_calls
                and bool(repeated_session_ids)
                and repeated_session_ids[0] == device_token_ids[0]
                and resident_bytes_after_repeat == resident_bytes_after_generation
                and resident_bytes_after_exception == resident_bytes_after_generation
                and resident_bytes_after_cancel == resident_bytes_after_generation
                and attribution_match
            ),
            "upstream_revision": checkpoint.provenance.get("upstream_revision"),
            "checkpoint_identity": checkpoint.provenance,
            "prompt_token_ids": [int(token) for token in prompt_ids],
            "prompt_token_count": len(prompt_ids),
            "decode_tokens_requested": args.decode_tokens,
            "cpu_generated_token_ids": cpu_token_ids,
            "software_vulkan_generated_token_ids": device_token_ids,
            "generated_token_ids_match": token_match,
            "cpu_generated_text": cpu_text,
            "cpu_text_decoded_from_token_ids": cpu_text_from_ids,
            "software_vulkan_generated_text": device_text,
            "hidden_state_shape": list(device_hidden.shape),
            "logits_shape": list(device_logits.shape),
            "tolerance": {"rtol": args.rtol, "atol": args.atol},
            "hidden_states": hidden_metrics,
            "logits": logits_metrics,
            "hidden_states_match": hidden_match,
            "logits_match": logits_match,
            "layer_parity": layer_parity,
            "layer_parity_match": all_layers_match,
            "fault_injection": fault_results,
            "fault_injection_match": (
                len(fault_results) == 4 and all(item["passed"] for item in fault_results)
            ),
            "per_token_attribution_match": attribution_match,
            "session_lifecycle": {
                "repeated_session_token_ids": repeated_session_ids,
                "repeated_session_match": bool(
                    repeated_session_ids and repeated_session_ids[0] == device_token_ids[0]
                ),
                "exception_cleanup_resident_bytes_before": resident_bytes_after_generation,
                "exception_cleanup_resident_bytes_after": resident_bytes_after_exception,
                "cancellation_resident_bytes_after": resident_bytes_after_cancel,
                "resident_tensor_accounting_stable": (
                    resident_bytes_after_repeat == resident_bytes_after_generation
                    and resident_bytes_after_exception == resident_bytes_after_generation
                    and resident_bytes_after_cancel == resident_bytes_after_generation
                ),
            },
            "cpu_arithmetic_fallback_calls": cpu_arithmetic_fallback_calls,
            "adapter": adapter,
            "device_limits": dict(backend.device_limits),
            "memory_budget_source": backend.memory_budget_source,
            "device_memory_total_bytes": backend.device_memory_total_bytes,
            "device_memory_available_bytes_at_start": backend.device_memory_available_bytes,
            "device_memory_budget_bytes": backend.device_memory_budget_bytes,
            "device_allocation_limit_bytes": backend.device_allocation_limit_bytes,
            "weight_cache_limit_bytes": backend.weight_cache_limit_bytes,
            "backend_stats": stats,
            "peak_process_rss_bytes": _peak_rss_bytes(),
            "elapsed_seconds": time.perf_counter() - started,
            "note": (
                "Mesa software Vulkan correctness coverage only; this report does not "
                "qualify physical GPU execution, hardware performance, or acceleration."
            ),
        })
        exit_code = 0 if report["ok"] else 1
    except Exception as exc:
        report.update({
            "error_type": type(exc).__name__,
            "error": str(exc),
            "elapsed_seconds": time.perf_counter() - started,
        })
        exit_code = 1
    finally:
        cleanup_errors = []
        if model is not None:
            try:
                model.close()
            except Exception as exc:
                cleanup_errors.append(f"model cleanup: {type(exc).__name__}: {exc}")
        if backend is not None:
            try:
                report.setdefault("backend_stats", backend.cache_stats())
                report.setdefault("adapter", dict(backend.adapter_info))
            except Exception as exc:
                cleanup_errors.append(f"telemetry capture: {type(exc).__name__}: {exc}")
            try:
                backend.close()
            except Exception as exc:
                cleanup_errors.append(f"backend cleanup: {type(exc).__name__}: {exc}")
        if cleanup_errors:
            report["cleanup_errors"] = cleanup_errors
            report["ok"] = False
            exit_code = 1
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
