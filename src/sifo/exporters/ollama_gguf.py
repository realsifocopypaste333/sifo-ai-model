"""Convert the SQLite-canonical OLMo 3 checkpoint to an Ollama-loadable GGUF.

Ollama's Safetensors importer is not a generic architecture loader. This path
uses llama.cpp's OLMo 3 converter, then creates an Ollama model from GGUF.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from sifo.exporters.ollama_safetensors import export_olmo3_to_safetensors
from sifo.storage.model_store import SQLiteModelStore

QUANTIZATIONS = {"q4_K_M": "Q4_K_M", "q8_0": "Q8_0"}

SYSTEM_PROMPT = """You are SIFO SQLite-Git Orchestrator, a local-first repository and SQLite assistant.
Return exactly one JSON object and no Markdown, prose, or code fences:
{"actions":[{"action":"ACTION_NAME","args":{}}]}

Allowed actions only:
- status, diff, log, branches: args must be {}
- create_branch: args {"name":"safe-branch-name"}
- stage: args {"paths":["repository/relative/path"]}
- commit: args {"message":"clear commit message"}
- sqlite_tables: args {"database":"explicit/path/from/user"}
- sqlite_schema: args {"database":"explicit/path/from/user","table":"table_name"}
- sqlite_select: args {"database":"explicit/path/from/user","query":"SELECT ..."}
Rules:
1. Never output shell commands, scripts, arbitrary tool names, or actions outside this list.
2. Never invent repository paths, SQLite database paths, table names, columns, branch names, or commit facts.
3. SQLite database paths must be copied exactly from the user's request. If no path is supplied, do not emit a SQLite action.
4. sqlite_select must be one read-only SELECT or WITH query, with no semicolon, write operation, PRAGMA, ATTACH, or multiple statements.
5. Prefer read-only actions. Use create_branch, stage, or commit only when explicitly requested.
6. Git writes are approval-gated by the SIFO runtime. Planning a write is not permission to execute it.
7. Return 1 to 20 actions. If ambiguous or unsafe, return {"actions":[]}.
8. Do not claim an action has run. The SIFO runtime reports execution results.
9. Never expose secrets unless the user explicitly requests the relevant data.
"""


class OllamaGGUFError(RuntimeError):
    """Raised when conversion or Ollama model creation fails."""


def _converter_python(llama_cpp_dir: Path) -> str:
    """Select the interpreter where llama.cpp conversion requirements were installed."""
    configured = os.environ.get("LLAMA_CPP_PYTHON")
    if configured:
        candidate = Path(configured).expanduser()
        if not candidate.is_file():
            raise OllamaGGUFError(f"LLAMA_CPP_PYTHON does not exist: {candidate}")
        return str(candidate)
    for relative in (".venv-convert/bin/python", "venv/bin/python"):
        candidate = llama_cpp_dir / relative
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _run(command: list[str], *, label: str) -> None:
    try:
        subprocess.run(command, check=True)
    except FileNotFoundError as exc:
        raise OllamaGGUFError(f"{label}: executable not found: {command[0]}") from exc
    except subprocess.CalledProcessError as exc:
        raise OllamaGGUFError(f"{label} failed with exit code {exc.returncode}") from exc


def _smoke_test_ollama(model_name: str, *, ollama_bin: str = "ollama", require_gpu: bool = True, timeout: int = 180) -> dict[str, Any]:
    """Run one constrained planner request against the newly created local Ollama model."""
    base_url = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    if "://" not in base_url:
        base_url = "http://" + base_url
    schema = {
        "type": "object",
        "properties": {
            "actions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string"},
                        "args": {"type": "object"},
                    },
                    "required": ["action", "args"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["actions"],
        "additionalProperties": False,
    }
    body = json.dumps({
        "model": model_name,
        "messages": [{
            "role": "user",
            "content": "Check repository status. Return exactly one status action.",
        }],
        "stream": False,
        "keep_alive": "5m",
        "format": schema,
        "options": {"temperature": 0, "num_predict": 128},
    }).encode("utf-8")
    request = urllib.request.Request(
        base_url + "/api/chat", data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        content = payload["message"]["content"]
        parsed = json.loads(content)
        actions = parsed.get("actions")
        if not isinstance(actions, list) or not actions:
            raise OllamaGGUFError("Ollama smoke test returned no typed actions")
        if not any(
            isinstance(item, dict) and item.get("action") == "status" and item.get("args") == {}
            for item in actions
        ):
            raise OllamaGGUFError("Ollama smoke test did not return the expected status action")
        ps = subprocess.run(
            [ollama_bin, "ps"], capture_output=True, text=True, check=False, timeout=10
        )
        if ps.returncode != 0:
            raise OllamaGGUFError(f"ollama ps failed: {ps.stderr.strip()}")
        processor_rows = [
            line for line in ps.stdout.splitlines()
            if model_name in line
        ]
        if require_gpu and not any(re.search(r"\b[1-9][0-9]*%\s*GPU\b", line, re.IGNORECASE) for line in processor_rows):
            raise OllamaGGUFError(
                "Ollama generated a valid plan, but ollama ps does not show GPU offload for this model. "
                "Vulkan execution is not verified; check the existing Ollama Vulkan backend."
            )
        return {
            "ok": True,
            "actions": actions,
            "ollama_ps": ps.stdout.strip(),
            "gpu_offload_verified": any(
                re.search(r"\b[1-9][0-9]*%\s*GPU\b", line, re.IGNORECASE)
                for line in processor_rows
            ),
        }
    except OllamaGGUFError:
        raise
    except (OSError, urllib.error.URLError, KeyError, TypeError, ValueError) as exc:
        raise OllamaGGUFError(f"Ollama prompt smoke test failed: {exc}") from exc


def export_olmo3_sqlite_to_ollama_gguf(
    store: SQLiteModelStore,
    output_dir: str | Path,
    *,
    llama_cpp_dir: str | Path,
    model_id: str = "olmo3-1b-stage4-instruct",
    quantize: str = "q4_K_M",
    model_name: str = "sifo-sqlite-git-orchestrator",
    create: bool = True,
    ollama_bin: str = "ollama",
    overwrite: bool = False,
    require_gpu: bool = True,
) -> dict[str, Any]:
    """Export SQLite weights, convert with llama.cpp, quantize and optionally register."""
    if quantize not in QUANTIZATIONS:
        raise ValueError(f"quantize must be one of: {', '.join(sorted(QUANTIZATIONS))}")

    source = Path(llama_cpp_dir).expanduser().resolve()
    converter = source / "convert_hf_to_gguf.py"
    if not converter.is_file():
        raise OllamaGGUFError(f"llama.cpp converter not found: {converter}")
    quantizer_candidates = (
        source / "build-vulkan" / "bin" / "llama-quantize",
        source / "build" / "bin" / "llama-quantize",
        source / "llama-quantize",
    )
    quantizer = next((p for p in quantizer_candidates if p.is_file()), None)
    if quantizer is None:
        found = shutil.which("llama-quantize")
        if found:
            quantizer = Path(found)
    if quantizer is None:
        raise OllamaGGUFError(
            "llama-quantize not found; build llama.cpp or put llama-quantize on PATH"
        )

    destination = Path(output_dir).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not overwrite:
        raise FileExistsError(destination)

    work = Path(tempfile.mkdtemp(prefix=f".{destination.name}.work-", dir=destination.parent))
    backup: Path | None = None
    try:
        hf_dir = work / "hf"
        export_info = export_olmo3_to_safetensors(
            store, hf_dir, model_id=model_id, overwrite=False
        )
        f16_file = work / "model-f16.gguf"
        quant_file = work / f"model-{quantize}.gguf"

        converter_python = _converter_python(source)
        _run(
            [converter_python, str(converter), str(hf_dir), "--outfile", str(f16_file), "--outtype", "f16"],
            label="llama.cpp HF-to-GGUF conversion",
        )
        if not f16_file.is_file() or f16_file.stat().st_size == 0:
            raise OllamaGGUFError("llama.cpp conversion did not produce a non-empty F16 GGUF")
        _run(
            [str(quantizer), str(f16_file), str(quant_file), QUANTIZATIONS[quantize]],
            label="llama.cpp GGUF quantization",
        )
        if not quant_file.is_file() or quant_file.stat().st_size == 0:
            raise OllamaGGUFError("llama-quantize did not produce a non-empty GGUF")

        final_stage = work / "final"
        final_stage.mkdir()
        final_model = final_stage / quant_file.name
        quant_file.rename(final_model)
        modelfile = "\n".join([
            f"FROM {destination / quant_file.name}",
            "PARAMETER num_ctx 2048",
            "PARAMETER temperature 0",
            "PARAMETER top_p 0.9",
            'SYSTEM """',
            SYSTEM_PROMPT,
            '"""',
        ]) + "\n"
        (final_stage / "Modelfile").write_text(modelfile, encoding="utf-8")
        manifest = {
            "model_id": model_id,
            "format": "GGUF",
            "quantization": quantize,
            "source_revision": export_info["upstream_revision"],
            "llama_cpp_dir": str(source),
            "converter_python": converter_python,
            "model_file": quant_file.name,
            "ollama_model": model_name if create else None,
            "system_profile": "SIFO SQLite-Git Orchestrator",
        }
        (final_stage / "sifo-ollama-manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )

        if destination.exists():
            backup = destination.with_name(destination.name + ".previous")
            if backup.exists():
                shutil.rmtree(backup)
            destination.rename(backup)
        final_stage.rename(destination)

        smoke_test = None
        if create:
            # Validate a staging tag first. Do not replace the user's existing
            # Ollama model name until generation and the requested GPU check pass.
            staging_name = f"{model_name}-sifo-staging"
            _run(
                [ollama_bin, "create", staging_name, "-f", str(destination / "Modelfile")],
                label="Ollama staging model creation",
            )
            smoke_test = _smoke_test_ollama(
                staging_name, ollama_bin=ollama_bin, require_gpu=require_gpu
            )
            _run(
                [ollama_bin, "cp", staging_name, model_name],
                label="Promoting validated Ollama model",
            )
            _run(
                [ollama_bin, "rm", staging_name],
                label="Removing temporary Ollama staging model",
            )
        if backup:
            shutil.rmtree(backup)
        return {
            **manifest,
            "output_dir": str(destination),
            "model_file_path": str(destination / quant_file.name),
            "model_bytes": (destination / quant_file.name).stat().st_size,
            "created_in_ollama": create,
            "smoke_test": smoke_test,
        }
    except Exception:
        # Preserve the previous exported checkpoint if model creation or
        # validation fails. Keep the new directory only when there was no
        # previous export to restore.
        if backup and backup.exists():
            if destination.exists():
                shutil.rmtree(destination, ignore_errors=True)
            backup.rename(destination)
        raise
    finally:
        if work.exists():
            shutil.rmtree(work, ignore_errors=True)
