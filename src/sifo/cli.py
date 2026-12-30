"""Small, read-only-first command-line interface."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_HOME = Path(os.environ.get("SIFO_HOME", Path.home() / ".local" / "share" / "sifo"))
OLMO3_MODEL_ID = "olmo3-1b-stage4-instruct"
# Stage 4 was trained at 32K; the checkpoint's YaRN-scaled architecture supports up to 64K.
OLMO3_DEFAULT_CONTEXT_TOKENS = 32768
OLMO3_MAX_CONTEXT_TOKENS = 65536
OLMO3_NATIVE_DB = DEFAULT_HOME / "models" / "olmo3-native.sqlite3"
OLMO3_DEFAULT_REVISION = "927c7e727f830e647007195de7c3cdb6508b5d87"


def _parse_native_context_tokens(value: str) -> int:
    try:
        tokens = int(value)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("context tokens must be an integer") from exc
    if not 1 <= tokens <= OLMO3_MAX_CONTEXT_TOKENS:
        raise argparse.ArgumentTypeError(
            f"context tokens must be between 1 and {OLMO3_MAX_CONTEXT_TOKENS}"
        )
    return tokens


RETIRED_LEGACY_COMMANDS = {
    "model-import-gguf",
    "model-verify-gguf",
    "model-build-virtual-gguf",
    "model-mount-gguf",
    "model-serve-gguf",
    "model-export-ollama-olmo3",
    "model-setup-ollama-olmo3",
    "model-setup-virtual-gguf",
}


def ollama_status(url: str) -> dict[str, object]:
    if "://" not in url:
        url = "http://" + url
    endpoint = url.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(endpoint, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return {"available": True, "url": url, "models": [m.get("name") for m in payload.get("models", [])]}
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        return {"available": False, "url": url, "reason": str(exc)}


def initialize(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    db = home / "state.sqlite3"
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, workflow TEXT NOT NULL, state TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, metadata_json TEXT NOT NULL DEFAULT '{}'
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, event_type TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(run_id) REFERENCES runs(id)
        )""")
        conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (1)")
    print(f"Initialized SIFO state database: {db}")


def _select_olmo3_backend(model, mode: str, *, log=print):
    """Prefer physical Vulkan, then Mesa software Vulkan, then the NumPy CPU graph.

    CPU is selected only when VulkanComputeBackend cannot initialize an adapter.
    Once a Vulkan adapter has initialized, later shader/dispatch failures remain
    fatal and are never hidden by restarting inference on the CPU.
    """
    if mode not in {"auto", "cpu", "vulkan"}:
        raise ValueError("backend mode must be auto, cpu, or vulkan")
    require_vulkan = os.environ.get("SIFO_REQUIRE_VULKAN", "0").strip().lower() in {
        "1", "true", "yes"
    }
    if mode == "cpu" and require_vulkan:
        raise RuntimeError("SIFO_REQUIRE_VULKAN=1 conflicts with --backend cpu")

    try:
        from sifo.runtime.vulkan_backend import VulkanComputeBackend
        backend = VulkanComputeBackend()
    except Exception as exc:
        if mode == "vulkan" or require_vulkan:
            raise RuntimeError(
                "Vulkan was explicitly required but no usable Vulkan adapter could "
                f"be initialized: {exc}"
            ) from exc
        log(
            "No usable Vulkan adapter (physical GPU or Mesa Lavapipe/llvmpipe); "
            f"selecting the NumPy CPU inference graph as the final fallback. Cause: {exc}"
        )
        return None, {
            "selected": True,
            "reason": "cpu_fallback_no_usable_vulkan_adapter",
            "weight_mode": "SQLite-streamed CPU",
            "requested_mode": mode,
            "fallback_cause": str(exc),
        }

    if mode == "cpu":
        try:
            backend.close()
        finally:
            raise RuntimeError(
                "--backend cpu is only permitted when neither physical nor Mesa "
                "software Vulkan can initialize; a Vulkan adapter is available."
            )

    try:
        log(f"Vulkan adapter: {backend.adapter_info}")
        log(f"Vulkan capabilities: {backend.capability_info}")
        if model.projection_weight_format == "int8":
            working_set_bytes = int(model.device_projection_cache_bytes_int8)
        else:
            working_set_bytes = int(
                model.device_projection_bytes_bf16
                + model.output_vocab_projection_bytes_bf16
            )

        cache_limit = getattr(backend, "weight_cache_limit_bytes", None)
        full_resident = (
            cache_limit is None or working_set_bytes <= int(cache_limit)
        )
        required_mib = (working_set_bytes + 1024 * 1024 - 1) // (1024 * 1024)
        available_mib = int(cache_limit or 0) // (1024 * 1024)
        reason = (
            f"Complete Vulkan model-weight residency needs {required_mib} MiB, "
            f"but the VRAM weight cache allows {available_mib} MiB."
        )
        if full_resident:
            log(
                "Vulkan selected; the complete projection + vocabulary weight set "
                f"fits the resident VRAM cache ({working_set_bytes / (1024 * 1024):.1f} MiB)."
            )
            weight_mode = "resident"
        else:
            log(
                reason
                + " SIFO will stream bounded weight tiles through Vulkan buffers; "
                "model arithmetic remains on the GPU."
            )
            weight_mode = "streamed"

        selection_prefix = "vulkan_forced" if mode == "vulkan" or require_vulkan else "vulkan_auto"
        return backend, {
            "selected": True,
            "reason": (
                f"{selection_prefix}_{'full_resident' if full_resident else 'streaming'}_weights"
            ),
            "weight_mode": weight_mode,
            "requested_mode": mode,
            "required_weight_cache_bytes": working_set_bytes,
            "configured_weight_cache_bytes": int(cache_limit or 0),
        }
    except Exception:
        try:
            backend.close()
        except Exception:
            pass
        raise

def main() -> None:
    parser = argparse.ArgumentParser(prog="sifo", description="Local-first deterministic orchestration")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="show runtime and resource information")
    sub.add_parser("init", help="initialize local SQLite state")
    sub.add_parser("db-check", help="check SQLite integrity")
    ollama = sub.add_parser("ollama", help="inspect existing Ollama without changing it")
    ollama.add_argument("action", choices=["status"])
    ollama.add_argument("--url", default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))

    model_inspect = sub.add_parser(
        "model-inspect-config",
        help="inspect a local model config and explain native adapter compatibility (metadata only)",
    )
    model_inspect.add_argument("--config", required=True, help="path to a local config.json")
    model_inspect.add_argument("--model-id", required=True, help="display/model identifier")
    model_inspect.add_argument("--source-format", default="unknown")
    model_inspect.add_argument("--revision", help="immutable upstream 40-character commit SHA")
    model_inspect.add_argument("--license", dest="license_id")
    model_inspect.add_argument("--task")
    model_inspect.add_argument("--architecture")
    model_inspect.add_argument("--family")
    model_inspect.add_argument("--modality", action="append", default=[])
    model_inspect.add_argument("--tensor-dtype", action="append", default=[])
    model_inspect.add_argument("--tensor-name", action="append", default=[])
    model_inspect.add_argument("--processor-file", action="append", default=[])
    model_inspect.add_argument("--operator", action="append", default=[])
    model_inspect.add_argument("--quantization", default="none")
    model_inspect.add_argument("--working-set-bytes", type=int, default=0)
    model_inspect.add_argument("--streaming-weights", action="store_true")

    generate = sub.add_parser("generate", help="generate using the legacy OLMo-1 checkpoint runtime")
    generate.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo-1b.sqlite3"))
    generate.add_argument("--model-id", default="olmo-1b")
    generate.add_argument("--prompt", required=True)
    generate.add_argument("--max-tokens", type=int, default=128)
    generate.add_argument("--temperature", type=float, default=0.7)
    generate.add_argument("--top-k", type=int, default=50)
    generate.add_argument("--top-p", type=float, default=0.95)
    generate.add_argument("--seed", type=int)
    generate.add_argument("--backend", choices=["auto", "vulkan"], default="vulkan", help="Vulkan compute only: prefer physical GPU, then Mesa Lavapipe/llvmpipe")

    model_info = sub.add_parser("model-info", help="inspect a legacy imported OLMo checkpoint")
    model_info.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo-1b.sqlite3"))
    model_info.add_argument("--model-id", default="olmo-1b")

    model_import = sub.add_parser(
        "model-import-olmo1b", help="legacy: import an original hf_olmo OLMo 1B snapshot"
    )
    model_import.add_argument("--source-dir", required=True)
    model_import.add_argument("--revision", required=True, help="immutable 40-character HF commit SHA")
    model_import.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo-1b.sqlite3"))
    model_import.add_argument("--model-id", default="olmo-1b")
    model_import.add_argument("--chunk-bytes", type=int, default=4 * 1024 * 1024)
    model_import.add_argument("--read-bytes", type=int, default=4 * 1024 * 1024)

    model_import_olmo3 = sub.add_parser(
        "model-import-olmo3",
        help="import OLMo 3 1B Stage 4 Instruct SFT Safetensors into SQLite",
    )
    model_import_olmo3.add_argument("--source-dir", required=True)
    model_import_olmo3.add_argument("--revision", required=True, help="immutable 40-character HF commit SHA")
    model_import_olmo3.add_argument("--db", default=str(OLMO3_NATIVE_DB))
    model_import_olmo3.add_argument("--model-id", default=OLMO3_MODEL_ID)
    model_import_olmo3.add_argument("--chunk-bytes", type=int, default=4 * 1024 * 1024)
    model_import_olmo3.add_argument("--read-bytes", type=int, default=4 * 1024 * 1024)
    model_import_olmo3.add_argument(
        "--replace", action="store_true",
        help="explicitly replace an existing canonical SQLite model after full staging verification",
    )

    native_setup_olmo3 = sub.add_parser(
        "model-setup-native-olmo3",
        help="download a pinned OLMo 3 snapshot and import it directly into SIFO-native SQLite",
    )
    native_setup_olmo3.add_argument("--db", default=str(OLMO3_NATIVE_DB))
    native_setup_olmo3.add_argument("--model-id", default=OLMO3_MODEL_ID)
    native_setup_olmo3.add_argument(
        "--revision", default=OLMO3_DEFAULT_REVISION,
        help="immutable 40-character Hugging Face commit SHA (defaults to the verified model pin)",
    )
    native_setup_olmo3.add_argument(
        "--download-cache", default=str(DEFAULT_HOME / "downloads" / "huggingface")
    )
    native_setup_olmo3.add_argument("--chunk-bytes", type=int, default=4 * 1024 * 1024)
    native_setup_olmo3.add_argument("--read-bytes", type=int, default=4 * 1024 * 1024)

    model_info_olmo3 = sub.add_parser(
        "model-info-olmo3", help="inspect an imported OLMo 3 checkpoint without running inference"
    )
    model_info_olmo3.add_argument("--db", default=str(OLMO3_NATIVE_DB))
    model_info_olmo3.add_argument("--model-id", default=OLMO3_MODEL_ID)

    model_verify_olmo3 = sub.add_parser(
        "model-verify-olmo3",
        help="stream-verify all OLMo 3 SQLite tensors, assets, layers and tokenizer",
    )
    model_verify_olmo3.add_argument("--db", default=str(OLMO3_NATIVE_DB))
    model_verify_olmo3.add_argument("--model-id", default=OLMO3_MODEL_ID)

    model_import_gguf = sub.add_parser(
        "model-import-gguf", help="RETIRED and disabled: legacy GGUF import"
    )
    model_import_gguf.add_argument("--source", required=True)
    model_import_gguf.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo3-1b-stage4-instruct.sqlite3"))
    model_import_gguf.add_argument("--model-id", default=OLMO3_MODEL_ID)
    model_import_gguf.add_argument("--chunk-bytes", type=int, default=4 * 1024 * 1024)
    model_import_gguf.add_argument("--read-bytes", type=int, default=4 * 1024 * 1024)

    model_verify_gguf = sub.add_parser(
        "model-verify-gguf", help="RETIRED and disabled: virtual GGUF verification"
    )
    model_verify_gguf.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo3-1b-stage4-instruct.sqlite3"))
    model_verify_gguf.add_argument("--model-id", default=OLMO3_MODEL_ID)

    model_build_virtual_gguf = sub.add_parser(
        "model-build-virtual-gguf",
        help="RETIRED and disabled: legacy GGUF conversion",
    )
    model_build_virtual_gguf.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo3-1b-stage4-instruct.sqlite3"))
    model_build_virtual_gguf.add_argument("--model-id", default=OLMO3_MODEL_ID)
    model_build_virtual_gguf.add_argument("--llama-cpp-dir", required=True)
    model_build_virtual_gguf.add_argument("--quantize", choices=["q4_K_M", "q8_0"], default="q4_K_M")
    model_build_virtual_gguf.add_argument("--read-bytes", type=int, default=4 * 1024 * 1024)

    model_mount_gguf = sub.add_parser(
        "model-mount-gguf", help="RETIRED and disabled: legacy FUSE mount"
    )
    model_mount_gguf.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo3-1b-stage4-instruct.sqlite3"))
    model_mount_gguf.add_argument("--model-id", default=OLMO3_MODEL_ID)
    model_mount_gguf.add_argument("--mountpoint", required=True)
    model_mount_gguf.add_argument("--max-read-bytes", type=int, default=4 * 1024 * 1024)

    model_serve_gguf = sub.add_parser(
        "model-serve-gguf",
        help="RETIRED and disabled: legacy llama-server",
    )
    model_serve_gguf.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo3-1b-stage4-instruct.sqlite3"))
    model_serve_gguf.add_argument("--model-id", default=OLMO3_MODEL_ID)
    model_serve_gguf.add_argument("--llama-server", required=True)
    model_serve_gguf.add_argument("--mountpoint", default=str(DEFAULT_HOME / "mnt" / "olmo3"))
    model_serve_gguf.add_argument("--host", default="127.0.0.1")
    model_serve_gguf.add_argument("--port", type=int, default=11435)
    model_serve_gguf.add_argument("--ctx-size", type=int, default=2048)
    model_serve_gguf.add_argument("--gpu-layers", default="auto")
    model_serve_gguf.add_argument("--threads", type=int, default=2)
    model_serve_gguf.add_argument("--batch-size", type=int, default=128)
    model_serve_gguf.add_argument("--ubatch-size", type=int, default=32)
    model_serve_gguf.add_argument("--cache-type", choices=["f16", "q8_0", "q4_0", "q5_0", "q4_1", "iq4_nl"], default="q8_0")
    model_serve_gguf.add_argument("--ollama-compat", action="store_true", help="serve an Ollama public-API-compatible endpoint on the requested port")
    model_serve_gguf.add_argument("--model-name", default="sifo-olmo3")

    model_export_olmo3 = sub.add_parser(
        "model-export-ollama-olmo3",
        help="RETIRED and disabled: legacy GGUF/Ollama export",
    )
    model_export_olmo3.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo3-1b-stage4-instruct.sqlite3"))
    model_export_olmo3.add_argument("--model-id", default=OLMO3_MODEL_ID)
    model_export_olmo3.add_argument("--output-dir", default=str(DEFAULT_HOME / "exports" / "olmo3-1b-stage4-instruct"))
    model_export_olmo3.add_argument("--chunk-bytes", type=int, default=4 * 1024 * 1024)
    model_export_olmo3.add_argument("--overwrite", action="store_true")
    model_export_olmo3.add_argument("--create", action="store_true", help="convert via llama.cpp and create an Ollama GGUF model")
    model_export_olmo3.add_argument("--llama-cpp-dir", default=os.environ.get("LLAMA_CPP_DIR"))
    model_export_olmo3.add_argument("--name", default="sifo-sqlite-git-orchestrator")
    model_export_olmo3.add_argument("--quantize", choices=["q4_K_M", "q8_0"], default="q4_K_M")
    model_export_olmo3.add_argument("--allow-cpu-smoke-test", action="store_true", help="CI only: allow model prompt test without GPU offload")

    model_setup_olmo3 = sub.add_parser(
        "model-setup-ollama-olmo3",
        help="RETIRED and disabled: legacy llama.cpp/Ollama setup",
    )
    model_setup_olmo3.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo3-1b-stage4-instruct.sqlite3"))
    model_setup_olmo3.add_argument("--model-id", default=OLMO3_MODEL_ID)
    model_setup_olmo3.add_argument(
        "--revision", default=os.environ.get("SIFO_MODEL_REVISION"),
        help="optional immutable 40-character HF commit SHA; skips Hub metadata lookup",
    )
    model_setup_olmo3.add_argument("--download-dir", default=str(DEFAULT_HOME / "downloads" / "OLMo3-1B-stage4-Instruct"))
    model_setup_olmo3.add_argument("--output-dir", default=str(DEFAULT_HOME / "exports" / "olmo3-1b-stage4-instruct"))
    model_setup_olmo3.add_argument("--name", default="sifo-sqlite-git-orchestrator")
    model_setup_olmo3.add_argument("--quantize", choices=["q4_K_M", "q8_0"], default="q4_K_M")
    model_setup_olmo3.add_argument("--llama-cpp-dir", required=True, help="existing llama.cpp checkout containing convert_hf_to_gguf.py and llama-quantize")
    model_setup_olmo3.add_argument("--overwrite", action="store_true")
    model_setup_olmo3.add_argument("--chunk-bytes", type=int, default=4 * 1024 * 1024)
    model_setup_olmo3.add_argument("--allow-cpu-smoke-test", action="store_true", help="CI only: allow model prompt test without GPU offload")

    model_setup_virtual_gguf = sub.add_parser(
        "model-setup-virtual-gguf",
        help="RETIRED and disabled: legacy virtual-GGUF setup",
    )
    model_setup_virtual_gguf.add_argument("--db", default=str(DEFAULT_HOME / "models" / "olmo3-1b-stage4-instruct.sqlite3"))
    model_setup_virtual_gguf.add_argument("--model-id", default=OLMO3_MODEL_ID)
    model_setup_virtual_gguf.add_argument("--revision", default=os.environ.get("SIFO_MODEL_REVISION"))
    model_setup_virtual_gguf.add_argument("--download-dir", default=str(DEFAULT_HOME / "downloads" / "OLMo3-1B-stage4-Instruct"))
    model_setup_virtual_gguf.add_argument("--llama-cpp-dir", required=True)
    model_setup_virtual_gguf.add_argument("--quantize", choices=["q4_K_M", "q8_0"], default="q4_K_M")
    model_setup_virtual_gguf.add_argument("--chunk-bytes", type=int, default=4 * 1024 * 1024)
    model_setup_virtual_gguf.add_argument("--read-bytes", type=int, default=4 * 1024 * 1024)
    generate_olmo3 = sub.add_parser(
        "model-generate-olmo3",
        help="native SQLite OLMo 3 generation; physical Vulkan, Mesa software Vulkan, then CPU fallback (no Ollama)",
    )
    generate_olmo3.add_argument("--db", default=str(OLMO3_NATIVE_DB))
    generate_olmo3.add_argument("--model-id", default=OLMO3_MODEL_ID)
    generate_olmo3.add_argument("--prompt", required=True)
    generate_olmo3.add_argument(
        "--backend", choices=("auto", "cpu", "vulkan"),
        default=os.environ.get("SIFO_BACKEND", "auto"),
        help="auto: physical Vulkan, then Mesa software Vulkan, then CPU only if Vulkan cannot initialize",
    )
    generate_olmo3.add_argument("--max-tokens", type=int, default=128)
    generate_olmo3.add_argument("--temperature", type=float, default=0.7)
    generate_olmo3.add_argument("--top-k", type=int, default=50)
    generate_olmo3.add_argument("--top-p", type=float, default=0.95)
    generate_olmo3.add_argument("--seed", type=int)
    generate_olmo3.add_argument(
        "--context-tokens", type=_parse_native_context_tokens,
        default=os.environ.get("SIFO_CONTEXT_TOKENS", str(OLMO3_DEFAULT_CONTEXT_TOKENS)),
        help=f"native context capacity (default 32768; checkpoint maximum {OLMO3_MAX_CONTEXT_TOKENS})",
    )
    generate_olmo3.add_argument("--tensor-cache-mib", type=int, default=32)
    generate_olmo3.add_argument(
        "--profile-json",
        help="write a reproducible runtime profile JSON (prompt is represented by SHA-256 only)",
    )

    ollama_native_serve = sub.add_parser(
        "ollama-native-serve",
        help="serve SIFO-native OLMo 3 through an Ollama-compatible API; does not start or modify Ollama",
    )
    ollama_native_serve.add_argument("--db", default=str(OLMO3_NATIVE_DB))
    ollama_native_serve.add_argument("--model-id", default=OLMO3_MODEL_ID)
    ollama_native_serve.add_argument("--name", default="sifo/olmo3:stage4")
    ollama_native_serve.add_argument("--host", default="127.0.0.1")
    ollama_native_serve.add_argument("--port", type=int, default=11435)
    ollama_native_serve.add_argument(
        "--context-tokens", type=_parse_native_context_tokens,
        default=os.environ.get("SIFO_CONTEXT_TOKENS", str(OLMO3_DEFAULT_CONTEXT_TOKENS)),
        help=f"native server context capacity (default 32768; checkpoint maximum {OLMO3_MAX_CONTEXT_TOKENS})",
    )
    ollama_native_serve.add_argument("--tensor-cache-mib", type=int, default=32)
    ollama_native_serve.add_argument(
        "--backend", choices=("auto", "cpu", "vulkan"),
        default=os.environ.get("SIFO_BACKEND", "auto"),
        help="auto: physical Vulkan, then Mesa software Vulkan, then CPU only if Vulkan cannot initialize",
    )

    package_export = sub.add_parser(
        "model-export-sifo", help="export a registered SQLite model as a portable .sifomodel package"
    )
    package_export.add_argument("--db", required=True)
    package_export.add_argument("--model-id", required=True)
    package_export.add_argument("--output", required=True)
    package_export.add_argument("--overwrite", action="store_true")

    package_import = sub.add_parser(
        "model-import-sifo", help="verify and import a .sifomodel package into SQLite"
    )
    package_import.add_argument("--db", required=True)
    package_import.add_argument("--package", required=True)
    package_import.add_argument("--model-id")
    package_import.add_argument("--replace", action="store_true")

    orch = sub.add_parser("orch", help="SQLite-backed, approval-gated Git orchestration")
    orch.add_argument("--db", default=str(DEFAULT_HOME / "orchestration.sqlite3"))
    orch_sub = orch.add_subparsers(dest="orch_command", required=True)
    repo_cmd = orch_sub.add_parser("repo", help="register or inspect a Git repository")
    repo_sub = repo_cmd.add_subparsers(dest="repo_action", required=True)
    repo_add = repo_sub.add_parser("add")
    repo_add.add_argument("path")
    repo_inspect = repo_sub.add_parser("inspect")
    repo_inspect.add_argument("path")
    orch_plan = orch_sub.add_parser("plan", help="create a persisted plan; does not execute it")
    orch_plan.add_argument("--repo", required=True)
    orch_plan.add_argument("--request", required=True)
    orch_plan.add_argument("--model", help="installed local Ollama model used only for planning")
    orch_plan.add_argument("--ollama-url", default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))
    run_cmd = orch_sub.add_parser("run", help="inspect or explicitly approve a persisted plan")
    run_sub = run_cmd.add_subparsers(dest="run_action", required=True)
    run_show = run_sub.add_parser("show")
    run_show.add_argument("run_id")
    run_approve = run_sub.add_parser("approve")
    run_approve.add_argument("run_id")

    args = parser.parse_args()

    if args.command == "model-inspect-config":
        from dataclasses import asdict
        from sifo.model_factory import UniversalModelFactory

        config_path = Path(args.config).expanduser()
        try:
            with config_path.open("r", encoding="utf-8") as handle:
                config = json.load(handle)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SystemExit(f"Could not read model config {config_path}: {exc}") from exc
        if not isinstance(config, dict):
            raise SystemExit("Model config must contain a JSON object at the top level.")
        try:
            factory = UniversalModelFactory()
            inspection = factory.inspect(
                args.model_id,
                config,
                source_format=args.source_format,
                source_revision=args.revision,
                license_id=args.license_id,
                requested_task=args.task,
                requested_architecture=args.architecture,
                requested_family=args.family,
                requested_modalities=args.modality or None,
                tensor_dtypes=args.tensor_dtype,
                tensor_names=args.tensor_name,
                processor_files=args.processor_file or None,
                quantization=args.quantization,
                required_operators=args.operator,
                estimated_working_set_bytes=args.working_set_bytes,
                requires_streaming_weights=args.streaming_weights,
            )
        except ValueError as exc:
            raise SystemExit(f"Model inspection rejected the supplied metadata: {exc}") from exc
        report = factory.explain(inspection)
        print(json.dumps({
            "inspection": asdict(inspection.detection),
            "descriptor": {
                "model_id": inspection.descriptor.model_id,
                "architecture": inspection.descriptor.architecture,
                "model_type": inspection.descriptor.model_type,
                "family": inspection.descriptor.family,
                "task": inspection.descriptor.task,
                "modalities": list(inspection.descriptor.modalities),
                "source_format": inspection.descriptor.source_format,
                "source_revision": inspection.descriptor.source_revision,
                "license_id": inspection.descriptor.license_id,
                "tensor_dtypes": list(inspection.descriptor.tensor_dtypes),
                "quantization": inspection.descriptor.quantization,
                "required_operators": list(inspection.descriptor.required_operators),
                "estimated_working_set_bytes": inspection.descriptor.estimated_working_set_bytes,
                "requires_streaming_weights": inspection.descriptor.requires_streaming_weights,
                "config_sha256": inspection.descriptor.config_sha256,
            },
            "adapter_resolution": report,
            "scope": "config-and-metadata-only; no checkpoint weights read, downloaded or imported",
        }, indent=2))
        return

    if args.command in RETIRED_LEGACY_COMMANDS:
        raise SystemExit(
            f"{args.command} is retired and disabled. This path used legacy GGUF, FUSE, "
            "llama.cpp or stock-Ollama integration. Use sifo model-setup-native-olmo3 "
            "for native SQLite checkpoint import; native generation remains experimental "
            "until full-checkpoint and target-hardware gates pass."
        )

    if args.command == "ollama-native-serve":
        from sifo.runtime.olmo3_graph import OLMo3CPUReferenceGraph
        from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model
        from sifo.runtime.ollama_native_bridge import create_native_ollama_server
        from sifo.runtime.ollama_native_executor import validate_native_chat_path
        from sifo.runtime.ollama_native_executor import create_olmo3_native_executor
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
        from sifo.storage.model_store import SQLiteModelStore

        if args.tensor_cache_mib < 1:
            raise SystemExit("--tensor-cache-mib must be positive")
        store = SQLiteModelStore(args.db)
        checkpoint = SQLiteOLMo3Checkpoint(store, args.model_id)
        print("Memverifikasi integritas checkpoint SQLite dan tokenizer...", flush=True)
        try:
            integrity = checkpoint.verify_integrity(require_all_layers=True)
        except Exception as exc:
            raise SystemExit(
                f"Validasi awal checkpoint gagal; server tidak dijalankan: {exc}"
            ) from exc
        print(
            "Checkpoint valid: "
            f"{integrity['verified_storage_entry_count']} entri SQLite, "
            f"{integrity['verified_bytes']} byte terverifikasi, "
            f"vocabulary tokenizer {integrity['tokenizer_vocab_size']} token.",
            flush=True,
        )
        model = SQLiteNativeOLMo3Model(
            checkpoint, tensor_cache_bytes=args.tensor_cache_mib * 1024 * 1024
        )
        try:
            backend = None
            cache_plan = model.cache_stats()
            print(f"Rencana cache bobot host/SQLite: {json.dumps(cache_plan, sort_keys=True)}", flush=True)
            projection_working_set = (
                model.device_projection_cache_bytes_int8
                if model.projection_weight_format == "int8"
                else model.device_projection_cache_bytes_bf16
            )
            print(
                "Format proyeksi Vulkan: "
                f"{model.projection_weight_format}; full transformer + vocabulary "
                f"working set: {projection_working_set / (1024 * 1024):.1f} MiB",
                flush=True,
            )
            if not cache_plan["projection_cache_admitted"]:
                print(
                    "INFO SQLITE WEIGHTS: dense model weights are not cached in host RAM "
                    "or a sidecar file; missing GPU-resident tiles are read directly from SQLite. "
                    "When the full BF16 working set fits, Vulkan keeps the packed weights in VRAM "
                    "and later decode steps skip SQLite weight reads.",
                    flush=True,
                )
            try:
                backend, backend_probe = _select_olmo3_backend(
                    model, args.backend, log=lambda message: print(message, flush=True)
                )
            except Exception as exc:
                raise SystemExit(str(exc)) from exc
            graph = OLMo3CPUReferenceGraph(
                model, context_tokens=args.context_tokens, backend=backend
            )
            # Backend selection is final: a Vulkan dispatch error must fail the
            # request, never restart the model graph on CPU.
            manifest_bytes = json.dumps(
                checkpoint.provenance["manifest"], sort_keys=True
            ).encode("utf-8")
            model_size = sum(
                int(item["byte_length"]) for item in store.list_tensors(args.model_id)
            )
            executor = create_olmo3_native_executor(model, graph, args.model_id)
            print("Mengujicoba jalur chat native (template, tokenizer, SQLite, dan graph)...", flush=True)
            try:
                smoke_test = validate_native_chat_path(executor, args.model_id, graph)
            except Exception as exc:
                raise SystemExit(
                    f"Uji awal chat native gagal; server tidak dijalankan: {exc}"
                ) from exc
            print(
                "Uji chat native lulus: "
                f"{smoke_test['generated_tokens']} token diproses, "
                f"{smoke_test['generated_characters']} karakter dihasilkan.",
                flush=True,
            )
            selected_backend = getattr(graph, "backend", None)
            warm_cache_stats = model.cache_stats()
            print(
                "Cache setelah pemanasan jalur chat: "
                + json.dumps(warm_cache_stats, sort_keys=True),
                flush=True,
            )
            if selected_backend is None:
                runtime_backend = "NumPy CPU inference (last-resort fallback; SQLite-streamed weights)"
                runtime_device = os.environ.get("PROCESSOR_IDENTIFIER") or "CPU"
                print(
                    "Vulkan hardware dan Mesa software tidak tersedia. "
                    "Fallback CPU aktif; seluruh operasi model berjalan melalui graph NumPy.",
                    flush=True,
                )
            else:
                gpu_stats = selected_backend.cache_stats()
                if int(gpu_stats.get("dispatches", 0)) < 1:
                    raise SystemExit(
                        "Vulkan selected but the startup smoke test produced no GPU dispatch."
                    )
                required_operator_counters = (
                    "operator_rms_norm_dispatches",
                    "operator_silu_dispatches",
                    "operator_binary_dispatches",
                    "operator_rope_dispatches",
                    "operator_attention_dispatches",
                    "operator_sample_dispatches",
                )
                missing_gpu_ops = [
                    name for name in required_operator_counters
                    if int(gpu_stats.get(name, 0)) < 1
                ]
                if missing_gpu_ops:
                    raise SystemExit(
                        "Vulkan startup rejected: mandatory model operators did not "
                        "dispatch on Vulkan: " + ", ".join(missing_gpu_ops)
                    )
                cache_bypasses = int(gpu_stats.get("model_cache_bypasses", 0))
                resident_bytes = int(gpu_stats.get("weight_cache_bytes", 0))
                if resident_bytes < 1 and cache_bypasses < 1:
                    raise SystemExit(
                        "Vulkan dispatched but neither resident model weights nor the "
                        "bounded streaming-weight path was observed."
                    )
                weight_mode = "streamed tiles" if cache_bypasses else "resident weights"
                print(
                    "Verifikasi Vulkan nyata lulus: "
                    f"{gpu_stats['dispatches']} dispatch compute, "
                    f"{resident_bytes / (1024 * 1024):.1f} MiB resident, "
                    f"{gpu_stats['weight_cache_hits']} cache hit, "
                    f"weight mode={weight_mode}.",
                    flush=True,
                )
                runtime_backend = (
                    f"Vulkan model compute ({weight_mode}); CPU handles I/O/tokenizer"
                )
                runtime_device = str(selected_backend.adapter_info)
            server = create_native_ollama_server(
                args.host, args.port,
                models={args.model_id: {
                    "name": args.name, "family": "olmo3",
                    "parameter_size": "1B", "quantization_level": "BF16",
                    "size": model_size,
                    "digest": hashlib.sha256(manifest_bytes).hexdigest(),
                }},
                executor=executor,
                runtime_info={"backend": runtime_backend, "device": runtime_device, "model": args.name},
            )
            print(f"SIFO native Ollama-compatible API listening at http://{args.host}:{args.port}")
            print(f"Use: OLLAMA_HOST=http://{args.host}:{args.port} ollama list")
            print(f"Run: OLLAMA_HOST=http://{args.host}:{args.port} ollama run {args.name}")
            if selected_backend is None:
                print(
                    "CPU fallback chat path verified: OLMo 3 projections, normalization, "
                    "RoPE, grouped attention, logits and sampling ran through the NumPy "
                    "CPU graph. The Ollama daemon is not started or modified.",
                    flush=True,
                )
            else:
                print(
                    "Vulkan operator verification passed: dense projections, RMSNorm, SiLU, "
                    "residual/binary operations, RoPE, grouped causal attention, and token "
                    "sampling all dispatched on the selected Vulkan device. Model weights "
                    "stay resident when admitted, otherwise bounded tiles stream through Vulkan. "
                    "The Ollama daemon is not started or modified.",
                    flush=True,
                )
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("Stopping SIFO native Ollama-compatible API.", flush=True)
            finally:
                server.shutdown()
                server.server_close()
        finally:
            print(f"Statistik cache bobot SQLite/RAM: {json.dumps(model.cache_stats(), sort_keys=True)}", flush=True)
            if backend is not None:
                print(f"Statistik cache Vulkan: {json.dumps(backend.cache_stats(), sort_keys=True)}", flush=True)
                backend.close()
            model.close()
    elif args.command == "model-generate-olmo3":
        import sys
        import numpy as np
        from sifo.runtime.olmo3_native import SQLiteNativeOLMo3Model
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
        from sifo.storage.model_store import SQLiteModelStore

        if args.tensor_cache_mib < 1:
            raise SystemExit("--tensor-cache-mib must be positive")
        checkpoint = SQLiteOLMo3Checkpoint(SQLiteModelStore(args.db), args.model_id)
        model = SQLiteNativeOLMo3Model(
            checkpoint, tensor_cache_bytes=args.tensor_cache_mib * 1024 * 1024
        )
        backend = None
        try:
            try:
                backend, backend_probe = _select_olmo3_backend(
                    model, args.backend, log=lambda message: print(message, flush=True)
                )
            except Exception as exc:
                raise SystemExit(str(exc)) from exc
            if backend is None:
                raise SystemExit(
                    "Vulkan-only generation refused: no Vulkan backend was selected; "
                    "CPU model-inference fallback is disabled."
                )

            generation_metrics = {}

            def report_progress(event):
                payload = dict(event)
                operation = str(payload.get("operation", ""))
                if operation in {"first_visible_character", "last_visible_character"}:
                    generation_metrics[operation] = dict(payload)
                payload.setdefault("phase", "vulkan_generation")
                print(
                    "SIFO_PROGRESS " + json.dumps(payload, sort_keys=True),
                    file=sys.stderr,
                    flush=True,
                )

            print(
                "SIFO_PROGRESS " + json.dumps({
                    "phase": "generation_start",
                    "detail": "Starting resident OLMo 3 Vulkan device graph",
                    "max_new_tokens": int(args.max_tokens),
                    "context_tokens": int(args.context_tokens),
                }, sort_keys=True),
                file=sys.stderr,
                flush=True,
            )
            formatted_prompt = checkpoint.format_chat_prompt(args.prompt)
            prompt_ids = checkpoint.encode(formatted_prompt)
            if not prompt_ids:
                raise SystemExit("Tokenizer produced an empty prompt.")
            eos_id = checkpoint.eos_token_id()
            profile_started = time.perf_counter()
            generated_ids = model.generate_device(
                prompt_ids,
                backend=backend,
                max_new_tokens=int(args.max_tokens),
                context_tokens=int(args.context_tokens),
                temperature=float(args.temperature),
                top_k=int(args.top_k),
                top_p=float(args.top_p),
                eos_token_id=eos_id,
                rng=np.random.default_rng(args.seed),
                telemetry_callback=report_progress,
            )
            result = checkpoint.decode(generated_ids, skip_special_tokens=True)
            if not result.strip():
                raise SystemExit(
                    "OLMo 3 Vulkan generation produced no visible response text; "
                    f"generated_token_ids={generated_ids!r}. Refusing an empty-success result."
                )
            profile_elapsed = time.perf_counter() - profile_started
            print(
                "SIFO_PROGRESS " + json.dumps({
                    "phase": "generation_complete",
                    "detail": "Resident Vulkan device-graph generation finished",
                    "generated_tokens": len(generated_ids),
                    "generated_characters": len(result),
                    "elapsed_seconds": round(profile_elapsed, 3),
                    "first_visible_character_seconds": generation_metrics.get(
                        "first_visible_character", {}
                    ).get("elapsed_seconds"),
                    "last_visible_character_seconds": generation_metrics.get(
                        "last_visible_character", {}
                    ).get("elapsed_seconds"),
                    "first_to_last_character_seconds": (
                        max(0.0,
                            float(generation_metrics["last_visible_character"]["elapsed_seconds"])
                            - float(generation_metrics["first_visible_character"]["elapsed_seconds"])
                        )
                        if "first_visible_character" in generation_metrics
                        and "last_visible_character" in generation_metrics else None
                    ),
                }, sort_keys=True),
                file=sys.stderr,
                flush=True,
            )
            if args.profile_json:
                profile = {
                    "schema_version": 2,
                    "execution_path": "resident-vulkan-device-graph",
                    "model_id": args.model_id,
                    "database": str(Path(args.db).expanduser().resolve()),
                    "prompt_sha256": hashlib.sha256(formatted_prompt.encode("utf-8")).hexdigest(),
                    "prompt_format": "olmo3-instruct-chat",
                    "max_new_tokens": int(args.max_tokens),
                    "generated_tokens": len(generated_ids),
                    "generated_characters": len(result),
                    "prompt_characters": len(args.prompt),
                    "time_to_first_visible_character_seconds": generation_metrics.get(
                        "first_visible_character", {}
                    ).get("elapsed_seconds"),
                    "time_to_last_visible_character_seconds": generation_metrics.get(
                        "last_visible_character", {}
                    ).get("elapsed_seconds"),
                    "first_to_last_visible_character_seconds": (
                        max(0.0,
                            float(generation_metrics["last_visible_character"]["elapsed_seconds"])
                            - float(generation_metrics["first_visible_character"]["elapsed_seconds"])
                        )
                        if "first_visible_character" in generation_metrics
                        and "last_visible_character" in generation_metrics else None
                    ),
                    "context_tokens": int(args.context_tokens),
                    "sampling": {
                        "temperature": float(args.temperature),
                        "top_k": int(args.top_k),
                        "top_p": float(args.top_p),
                        "seed": args.seed,
                    },
                    "backend_selection": backend_probe,
                    "adapter_info": dict(backend.adapter_info),
                    "capability_info": dict(backend.capability_info),
                    "elapsed_seconds": float(profile_elapsed),
                    "generated_text_sha256": hashlib.sha256(result.encode("utf-8")).hexdigest(),
                    "vulkan_stats": backend.cache_stats(),
                    "model_cache_stats": model.cache_stats(),
                }
                profile_path = Path(args.profile_json).expanduser()
                profile_path.parent.mkdir(parents=True, exist_ok=True)
                profile_path.write_text(
                    json.dumps(profile, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                print(f"Runtime profile written: {profile_path}", flush=True)

            gpu_stats = backend.cache_stats()
            required_gpu_counters = (
                "matmul_device_dispatches",
                "device_tensor_dispatches",
                "operator_rms_norm_dispatches",
                "operator_silu_dispatches",
                "operator_binary_dispatches",
                "operator_rope_dispatches",
                "operator_attention_device_dispatches",
                "operator_sample_dispatches",
            )
            missing_gpu_ops = [
                name for name in required_gpu_counters
                if int(gpu_stats.get(name, 0)) < 1
            ]
            if args.max_tokens > 0 and missing_gpu_ops:
                raise SystemExit(
                    "Resident Vulkan generation rejected: required device-resident "
                    "operators did not dispatch: " + ", ".join(missing_gpu_ops)
                )
            print(result)
            print(
                "SIFO_RESPONSE_JSON " + json.dumps({
                    "text": result,
                    "generated_tokens": len(generated_ids),
                    "prompt_format": "olmo3-instruct-chat",
                }, ensure_ascii=False, sort_keys=True),
                flush=True,
            )
        finally:
            if backend is not None:
                print(f"Vulkan cache stats: {backend.cache_stats()}", flush=True)
                backend.close()
            model.close()
    elif args.command == "model-export-sifo":
        from sifo.model_package import export_sifomodel
        from sifo.storage.model_store import SQLiteModelStore

        result = export_sifomodel(
            SQLiteModelStore(args.db), args.model_id, args.output, overwrite=args.overwrite
        )
        print(json.dumps(result, indent=2))
    elif args.command == "model-import-sifo":
        from sifo.model_package import import_sifomodel
        from sifo.storage.model_store import SQLiteModelStore

        result = import_sifomodel(
            SQLiteModelStore(args.db), args.package,
            model_id=args.model_id, replace=args.replace,
        )
        print(json.dumps(result, indent=2))
    elif args.command == "orch":
        from sifo.orchestration import SQLiteGitOrchestrator
        orchestrator = SQLiteGitOrchestrator(args.db)
        if args.orch_command == "repo" and args.repo_action == "add":
            result = orchestrator.register_repo(args.path)
        elif args.orch_command == "repo" and args.repo_action == "inspect":
            result = orchestrator.inspect_repo(args.path)
        elif args.orch_command == "plan":
            result = orchestrator.plan(
                args.repo, args.request, model=args.model, ollama_url=args.ollama_url
            )
        elif args.orch_command == "run" and args.run_action == "show":
            result = orchestrator.run_info(args.run_id)
        elif args.orch_command == "run" and args.run_action == "approve":
            result = orchestrator.approve_and_execute(args.run_id)
        else:
            raise SystemExit("Unsupported orchestration command")
        print(json.dumps(result, indent=2))
    elif args.command == "init":
        initialize(DEFAULT_HOME)
    elif args.command == "db-check":
        db = DEFAULT_HOME / "state.sqlite3"
        if not db.exists():
            raise SystemExit("Database not initialized; run: sifo init")
        with sqlite3.connect(db) as conn:
            result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        print(result)
        raise SystemExit(0 if result == "ok" else 1)
    elif args.command == "ollama":
        result = ollama_status(args.url)
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["available"] else 1)
    elif args.command == "generate":
        if args.model_id == OLMO3_MODEL_ID:
            raise SystemExit(
                "OLMo 3 import is supported, but OLMo 3 inference is not implemented yet. "
                "Do not route this checkpoint through the legacy OLMo-1 engine."
            )
        from sifo.runtime.olmo_engine import OLMoEngine
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMoCheckpoint
        from sifo.storage.model_store import SQLiteModelStore

        checkpoint = SQLiteOLMoCheckpoint(SQLiteModelStore(args.db), args.model_id)
        try:
            from sifo.runtime.vulkan_backend import VulkanComputeBackend
            backend = VulkanComputeBackend()
            print(
                f"Using Vulkan compute adapter: {backend.adapter_info}",
                file=__import__("sys").stderr,
            )
        except Exception as exc:
            raise SystemExit(
                "Vulkan backend unavailable; physical Vulkan is preferred and Mesa "
                "Lavapipe/llvmpipe is required when no compatible physical GPU exists. "
                f"CPU model-arithmetic fallback is disabled: {exc}"
            ) from exc
        engine = OLMoEngine(checkpoint, backend=backend)
        print(engine.generate(
            args.prompt,
            max_new_tokens=args.max_tokens,
            temperature=args.temperature,
            top_k=args.top_k,
            top_p=args.top_p,
            seed=args.seed,
        ))
    elif args.command == "model-info":
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMoCheckpoint
        from sifo.storage.model_store import SQLiteModelStore

        checkpoint = SQLiteOLMoCheckpoint(SQLiteModelStore(args.db), args.model_id)
        print(json.dumps({
            "provenance": checkpoint.provenance,
            "num_layers": checkpoint.num_layers,
            "hidden_size": checkpoint.hidden_size,
            "max_context": checkpoint.max_context,
            "layer_tensor_counts": {
                str(index): len(checkpoint.layer_tensors(index))
                for index in range(checkpoint.num_layers)
            },
            "tokenizer_asset_present": True,
            "inference_code_available": True,
            "checkpoint_validated": False,
            "note": "Legacy OLMo inference parity and target Vulkan execution have not been validated.",
        }, indent=2))
    elif args.command == "model-import-olmo1b":
        from sifo.importers.olmo_safetensors import import_olmo1b_safetensors
        from sifo.storage.model_store import SQLiteModelStore

        store = SQLiteModelStore(args.db, chunk_bytes=args.chunk_bytes)
        result = import_olmo1b_safetensors(
            store, args.source_dir, model_id=args.model_id,
            upstream_revision=args.revision, read_bytes=args.read_bytes,
        )
        print(json.dumps(result, indent=2))
    elif args.command == "model-setup-native-olmo3":
        from sifo.model_setup_native import setup_native_olmo3

        result = setup_native_olmo3(
            args.db, args.download_cache, model_id=args.model_id,
            revision=args.revision, chunk_bytes=args.chunk_bytes,
            read_bytes=args.read_bytes,
        )
        print(json.dumps(result, indent=2))
    elif args.command == "model-import-olmo3":
        from sifo.importers.olmo3_safetensors import import_olmo3_stage4_sft
        from sifo.storage.model_store import SQLiteModelStore

        store = SQLiteModelStore(args.db, chunk_bytes=args.chunk_bytes)
        result = import_olmo3_stage4_sft(
            store, args.source_dir, model_id=args.model_id,
            upstream_revision=args.revision, read_bytes=args.read_bytes,
            replace=args.replace, require_complete=True,
        )
        print(json.dumps(result, indent=2))
    elif args.command == "model-verify-olmo3":
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
        from sifo.storage.model_store import SQLiteModelStore

        checkpoint = SQLiteOLMo3Checkpoint(SQLiteModelStore(args.db), args.model_id)
        print(json.dumps(checkpoint.verify_integrity(), indent=2))

    elif args.command == "model-import-gguf":
        from sifo.runtime.virtual_gguf import import_gguf
        from sifo.storage.model_store import SQLiteModelStore

        store = SQLiteModelStore(args.db, chunk_bytes=args.chunk_bytes)
        print(json.dumps(import_gguf(
            store, args.source, model_id=args.model_id, read_bytes=args.read_bytes
        ), indent=2))

    elif args.command == "model-verify-gguf":
        from sifo.runtime.virtual_gguf import SQLiteVirtualGGUF
        from sifo.storage.model_store import SQLiteModelStore

        virtual = SQLiteVirtualGGUF(SQLiteModelStore(args.db), args.model_id)
        print(json.dumps(virtual.verify(), indent=2))

    elif args.command == "model-build-virtual-gguf":
        from sifo.runtime.virtual_gguf import build_virtual_gguf
        from sifo.storage.model_store import SQLiteModelStore

        result = build_virtual_gguf(
            SQLiteModelStore(args.db), llama_cpp_dir=args.llama_cpp_dir,
            model_id=args.model_id, quantize=args.quantize, read_bytes=args.read_bytes,
        )
        print(json.dumps(result, indent=2))

    elif args.command == "model-mount-gguf":
        from sifo.runtime.virtual_gguf import mount_virtual_gguf
        from sifo.storage.model_store import SQLiteModelStore

        mount_virtual_gguf(
            SQLiteModelStore(args.db), args.model_id, args.mountpoint,
            max_read_bytes=args.max_read_bytes,
        )

    elif args.command == "model-serve-gguf":
        from sifo.runtime.virtual_gguf import serve_virtual_gguf
        from sifo.storage.model_store import SQLiteModelStore

        result = serve_virtual_gguf(
            SQLiteModelStore(args.db), args.model_id,
            llama_server=args.llama_server, mountpoint=args.mountpoint,
            host=args.host, port=args.port, context_size=args.ctx_size,
            gpu_layers=args.gpu_layers, threads=args.threads,
            batch_size=args.batch_size, ubatch_size=args.ubatch_size,
            cache_type=args.cache_type, ollama_compat=args.ollama_compat,
            model_name=args.model_name,
        )
        raise SystemExit(result)

    elif args.command == "model-info-olmo3":
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
        from sifo.storage.model_store import SQLiteModelStore

        checkpoint = SQLiteOLMo3Checkpoint(SQLiteModelStore(args.db), args.model_id)
        tensors = checkpoint.store.list_tensors(args.model_id)
        canonical_tensors = [item for item in tensors if not item["tensor_name"].startswith("__")]
        virtual_tensors = [
            item for item in tensors
            if item["tensor_name"].startswith("__gguf_tensor__/")
        ]
        print(json.dumps({
            "provenance": checkpoint.provenance,
            "architecture": checkpoint.config.get("architectures"),
            "model_type": checkpoint.config.get("model_type"),
            "num_hidden_layers": checkpoint.num_layers,
            "hidden_size": checkpoint.hidden_size,
            "max_position_embeddings": checkpoint.max_context,
            "sliding_window": checkpoint.sliding_window,
            "layer_tensor_counts": {
                str(index): len(checkpoint.layer_tensors(index))
                for index in range(checkpoint.num_layers)
            },
            "canonical_weight_tensor_count": len(canonical_tensors),
            "virtual_gguf_tensor_count": len(virtual_tensors),
            "tensor_count": len(canonical_tensors),
            "assets": [item["tensor_name"] for item in tensors if item["tensor_name"].startswith("__asset__/")],
            "virtual_gguf": checkpoint.provenance["manifest"].get("virtual_gguf"),
            "inference_ready": False,
            "note": "This command verifies SQLite checkpoint metadata only; it does not claim OLMo 3 generation or Vulkan parity.",
        }, indent=2))

    elif args.command == "model-export-ollama-olmo3":
        from sifo.exporters.ollama_gguf import export_olmo3_sqlite_to_ollama_gguf
        from sifo.exporters.ollama_safetensors import export_olmo3_to_safetensors
        from sifo.storage.model_store import SQLiteModelStore

        store = SQLiteModelStore(args.db)
        if args.create:
            if not args.llama_cpp_dir:
                raise SystemExit("--create requires --llama-cpp-dir or LLAMA_CPP_DIR")
            if not shutil.which("ollama") or not ollama_status(os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))["available"]:
                raise SystemExit("Ollama is not available. SIFO will not start or reconfigure your existing Ollama service.")
            result = export_olmo3_sqlite_to_ollama_gguf(
                store, args.output_dir, llama_cpp_dir=args.llama_cpp_dir,
                model_id=args.model_id, quantize=args.quantize,
                model_name=args.name, create=True, overwrite=args.overwrite,
                require_gpu=not args.allow_cpu_smoke_test,
            )
        else:
            result = export_olmo3_to_safetensors(
                store, args.output_dir, model_id=args.model_id,
                max_chunk_bytes=args.chunk_bytes, overwrite=args.overwrite,
            )
        print(json.dumps(result, indent=2))

    elif args.command == "model-setup-virtual-gguf":
        from huggingface_hub import HfApi, snapshot_download
        from sifo.importers.olmo3_safetensors import import_olmo3_stage4_sft
        from sifo.runtime.sqlite_checkpoint import SQLiteOLMo3Checkpoint
        from sifo.runtime.virtual_gguf import build_virtual_gguf, SQLiteVirtualGGUF
        from sifo.storage.model_store import SQLiteModelStore

        repo_id = "ArchSpace-Collection/OLMo3-1B-stage4-instruct"
        llama_cpp_dir = Path(args.llama_cpp_dir).expanduser().resolve()
        if not (llama_cpp_dir / "convert_hf_to_gguf.py").is_file():
            raise SystemExit(f"llama.cpp converter not found in {llama_cpp_dir}")
        converter_model = llama_cpp_dir / "conversion" / "olmo.py"
        if not converter_model.is_file() or '@ModelBase.register("Olmo3ForCausalLM")' not in converter_model.read_text(encoding="utf-8"):
            raise SystemExit(
                "This llama.cpp checkout does not register Olmo3ForCausalLM in conversion/olmo.py; "
                "refusing to download/import a model that cannot be converted."
            )
        converter_requirements = llama_cpp_dir / "requirements" / "requirements-convert_hf_to_gguf.txt"
        if not converter_requirements.is_file():
            raise SystemExit(f"llama.cpp conversion requirements are missing: {converter_requirements}")
        quantizer_candidates = [
            llama_cpp_dir / "build-vulkan" / "bin" / "llama-quantize",
            llama_cpp_dir / "build" / "bin" / "llama-quantize",
            llama_cpp_dir / "llama-quantize",
        ]
        if not any(path.is_file() for path in quantizer_candidates) and not shutil.which("llama-quantize"):
            raise SystemExit("llama-quantize not found; build the converter/quantizer before downloading the model")
        revision = args.revision.lower() if args.revision else None
        if revision is not None and (
            len(revision) != 40 or any(ch not in "0123456789abcdef" for ch in revision.lower())
        ):
            raise SystemExit("--revision must be a 40-character immutable Hugging Face commit SHA")
        store = SQLiteModelStore(args.db, chunk_bytes=args.chunk_bytes)
        imported = None
        try:
            existing_info = store.model_info(args.model_id)
        except KeyError:
            existing_info = None
        if existing_info is not None:
            existing = SQLiteOLMo3Checkpoint(store, args.model_id)
            integrity = existing.verify_integrity()
            stored_revision = existing.provenance["upstream_revision"]
            if revision and revision != stored_revision:
                raise SystemExit(
                    f"SQLite already contains revision {stored_revision}; requested {revision}. "
                    "Use a separate model ID/database for another revision."
                )
            revision = stored_revision
            print("Using the already verified SQLite OLMo 3 checkpoint.", flush=True)
        else:
            integrity = None

        if integrity is None:
            endpoints = []
            for endpoint in (
                os.environ.get("HF_ENDPOINT"),
                "https://huggingface.co",
                "https://hf-mirror.com",
            ):
                if endpoint:
                    endpoint = endpoint.rstrip("/")
                    if endpoint not in endpoints:
                        endpoints.append(endpoint)
            if not endpoints:
                endpoints = ["https://huggingface.co"]
            # Keep each immutable HF revision in its own directory. This prevents
            # stale files from a previous snapshot being imported into the new DB.
            download_root = Path(args.download_dir).expanduser().resolve()
            download_root.mkdir(parents=True, exist_ok=True)
            last_error = None
            model_info = None
            for endpoint in endpoints:
                for attempt in range(1, 4):
                    try:
                        api = HfApi(endpoint=endpoint)
                        model_info = api.model_info(repo_id, revision=revision, timeout=30)
                        resolved_revision = revision or model_info.sha
                        if revision and getattr(model_info, "sha", None) and model_info.sha.lower() != revision.lower():
                            raise RuntimeError(
                                f"Hub resolved {repo_id}@{revision} to unexpected commit {model_info.sha}"
                            )
                        if not resolved_revision or len(resolved_revision) != 40:
                            raise RuntimeError("Hugging Face did not return an immutable commit SHA")
                        revision = resolved_revision
                        download_dir = download_root / resolved_revision
                        download_dir.mkdir(parents=True, exist_ok=True)
                        print(
                            f"Downloading {repo_id}@{resolved_revision} via {endpoint} "
                            f"(attempt {attempt}/3) into {download_dir}...", flush=True,
                        )
                        snapshot_download(
                            repo_id=repo_id, revision=resolved_revision,
                            local_dir=str(download_dir), endpoint=endpoint,
                            max_workers=2, etag_timeout=30,
                        )
                        revision = resolved_revision
                        last_error = None
                        break
                    except Exception as exc:
                        last_error = exc
                        if attempt < 3:
                            delay = min(5 * (2 ** (attempt - 1)), 20)
                            print(
                                f"Download attempt failed: {exc}; retrying in {delay}s.",
                                flush=True,
                            )
                            time.sleep(delay)
                if last_error is None:
                    break
            if last_error is not None or revision is None:
                raise SystemExit(f"OLMo 3 snapshot download failed: {last_error}")
            license_id = (getattr(model_info, "cardData", None) or {}).get("license") if model_info else None
            imported = import_olmo3_stage4_sft(
                store, download_dir, model_id=args.model_id,
                upstream_revision=revision, license_id=license_id,
                read_bytes=args.read_bytes,
            )
            checkpoint = SQLiteOLMo3Checkpoint(store, args.model_id)
            integrity = checkpoint.verify_integrity()

        existing_virtual = store.model_info(args.model_id)["manifest"].get("virtual_gguf")
        if existing_virtual and existing_virtual.get("quantization") == args.quantize.upper():
            virtual_info = SQLiteVirtualGGUF(store, args.model_id).verify()
            built = {"reused_existing_virtual_gguf": True, "virtual_gguf": virtual_info}
        else:
            built = build_virtual_gguf(
                store, llama_cpp_dir=args.llama_cpp_dir,
                model_id=args.model_id, quantize=args.quantize,
                read_bytes=args.read_bytes,
                temp_parent=Path(args.db).expanduser().resolve().parent,
            )
        print(json.dumps({
            "model_id": args.model_id,
            "revision": revision,
            "sqlite_import": imported,
            "source_checkpoint_verified": integrity,
            "virtual_gguf": built,
            "ollama_service_modified": False,
        }, indent=2))

    elif args.command == "model-setup-ollama-olmo3":
        from huggingface_hub import HfApi, snapshot_download
        from sifo.importers.olmo3_safetensors import import_olmo3_stage4_sft
        from sifo.exporters.ollama_gguf import export_olmo3_sqlite_to_ollama_gguf
        from sifo.storage.model_store import SQLiteModelStore

        llama_cpp_dir = Path(args.llama_cpp_dir).expanduser().resolve()
        if not (llama_cpp_dir / "convert_hf_to_gguf.py").is_file():
            raise SystemExit(f"llama.cpp converter not found in {llama_cpp_dir}")
        quantizer_candidates = [
            llama_cpp_dir / "build" / "bin" / "llama-quantize",
            llama_cpp_dir / "llama-quantize",
        ]
        if not any(path.is_file() for path in quantizer_candidates) and not shutil.which("llama-quantize"):
            raise SystemExit("llama-quantize not found; build llama.cpp before downloading the model")

        if not shutil.which("ollama"):
            raise SystemExit("ollama executable not found; SIFO will not install or alter Ollama")
        ollama_check = ollama_status(os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"))
        if not ollama_check["available"]:
            raise SystemExit(
                "Ollama API is unavailable; SIFO will not start or reconfigure your existing service. "
                f"Details: {ollama_check.get('reason')}"
            )

        repo_id = "ArchSpace-Collection/OLMo3-1B-stage4-instruct"
        download_dir = Path(args.download_dir).expanduser().resolve()

        # Try the configured endpoint first, then the official Hub and a public
        # mirror. snapshot_download uses the Hub cache, so interrupted transfers
        # can resume instead of restarting the entire checkpoint.
        endpoints = []
        for endpoint in (
            os.environ.get("HF_ENDPOINT"),
            "https://huggingface.co",
            "https://hf-mirror.com",
        ):
            if endpoint:
                endpoint = endpoint.rstrip("/")
                if endpoint not in endpoints:
                    endpoints.append(endpoint)

        model_info = None
        revision = args.revision
        if revision is not None and (
            len(revision) != 40 or any(ch not in "0123456789abcdef" for ch in revision.lower())
        ):
            raise SystemExit("--revision must be a 40-character immutable Hugging Face commit SHA")

        last_error = None
        for endpoint in endpoints:
            for attempt in range(1, 4):
                try:
                    if revision is None:
                        print(
                            f"Resolving {repo_id} via {endpoint} "
                            f"(attempt {attempt}/3)...",
                            flush=True,
                        )
                        model_info = HfApi(endpoint=endpoint).model_info(repo_id, timeout=30)
                        revision = model_info.sha
                        if not revision or len(revision) != 40:
                            raise RuntimeError(
                                "Hub did not return an immutable 40-character revision"
                            )
                    print(
                        f"Downloading pinned revision {revision} via {endpoint} "
                        f"(attempt {attempt}/3)...",
                        flush=True,
                    )
                    snapshot_download(
                        repo_id=repo_id,
                        revision=revision,
                        local_dir=str(download_dir),
                        endpoint=endpoint,
                        max_workers=2,
                        etag_timeout=30,
                    )
                    last_error = None
                    break
                except Exception as exc:
                    last_error = exc
                    if attempt < 3:
                        delay = min(5 * (2 ** (attempt - 1)), 20)
                        print(
                            f"Hub request failed via {endpoint}: {exc}. "
                            f"Retrying in {delay}s; partial downloads are retained.",
                            flush=True,
                        )
                        time.sleep(delay)
            if last_error is None:
                break

        if last_error is not None or revision is None:
            raise SystemExit(
                "Model download could not complete through the configured Hugging "
                "Face endpoints. Any completed files are retained for resumption. "
                f"Last error: {last_error}"
            )

        store = SQLiteModelStore(args.db, chunk_bytes=args.chunk_bytes)
        imported = import_olmo3_stage4_sft(
            store, download_dir, model_id=args.model_id, upstream_revision=revision,
            license_id=(getattr(model_info, "cardData", None) or {}).get("license") if model_info else None,
        )
        print(json.dumps({"downloaded_revision": revision, "sqlite_import": imported}, indent=2))
        exported = export_olmo3_sqlite_to_ollama_gguf(
            store, args.output_dir, llama_cpp_dir=llama_cpp_dir,
            model_id=args.model_id, quantize=args.quantize,
            model_name=args.name, create=True, overwrite=args.overwrite,
            require_gpu=not args.allow_cpu_smoke_test,
        )
        print(json.dumps({"ollama_model": exported}, indent=2))
    elif args.command == "doctor":
        import platform
        print(json.dumps({
            "python": platform.python_version(),
            "platform": platform.platform(),
            "home": str(DEFAULT_HOME),
            "ollama": ollama_status(os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")),
            "ollama_mutated": False,
        }, indent=2))


if __name__ == "__main__":
    main()
