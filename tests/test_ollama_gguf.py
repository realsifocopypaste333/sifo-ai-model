import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from sifo.exporters import ollama_gguf


def test_sqlite_export_is_converted_to_gguf_and_profiled(tmp_path, monkeypatch):
    llama_cpp = tmp_path / "llama.cpp"
    (llama_cpp / "build" / "bin").mkdir(parents=True)
    (llama_cpp / "convert_hf_to_gguf.py").write_text("# converter fixture")
    quantizer = llama_cpp / "build" / "bin" / "llama-quantize"
    quantizer.write_text("quantizer fixture")
    output = tmp_path / "ollama-model"

    def fake_export(_store, output_dir, **_kwargs):
        Path(output_dir).mkdir(parents=True)
        return {"upstream_revision": "0123456789abcdef0123456789abcdef01234567"}

    def fake_run(command, *, label):
        if label == "llama.cpp HF-to-GGUF conversion":
            outfile = Path(command[command.index("--outfile") + 1])
            outfile.write_bytes(b"GGUF-F16")
        elif label == "llama.cpp GGUF quantization":
            Path(command[2]).write_bytes(b"GGUF-Q4")

    monkeypatch.setattr(ollama_gguf, "export_olmo3_to_safetensors", fake_export)
    monkeypatch.setattr(ollama_gguf, "_run", fake_run)

    result = ollama_gguf.export_olmo3_sqlite_to_ollama_gguf(
        object(), output, llama_cpp_dir=llama_cpp, create=False,
    )

    assert result["format"] == "GGUF"
    assert result["quantization"] == "q4_K_M"
    assert result["created_in_ollama"] is False
    assert (output / "model-q4_K_M.gguf").read_bytes() == b"GGUF-Q4"
    modelfile = (output / "Modelfile").read_text()
    assert f"FROM {output / 'model-q4_K_M.gguf'}" in modelfile
    assert "SIFO SQLite-Git Orchestrator" in modelfile
    assert "PARAMETER num_ctx 2048" in modelfile


def test_rejects_unknown_quantization_before_conversion(tmp_path):
    with pytest.raises(ValueError, match="quantize must be one of"):
        ollama_gguf.export_olmo3_sqlite_to_ollama_gguf(
            object(), tmp_path / "out", llama_cpp_dir=tmp_path, quantize="int4",
        )


def test_ollama_smoke_test_requires_valid_status_action(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            content = json.dumps({"actions": [{"action": "status", "args": {}}]})
            return json.dumps({"message": {"content": content}}).encode()

    monkeypatch.setattr(
        ollama_gguf.urllib.request, "urlopen", lambda *_args, **_kwargs: FakeResponse()
    )
    monkeypatch.setattr(
        ollama_gguf.subprocess, "run",
        lambda *_args, **_kwargs: SimpleNamespace(stdout="sifo-sqlite-git-orchestrator 100% GPU", returncode=0),
    )

    result = ollama_gguf._smoke_test_ollama("sifo-sqlite-git-orchestrator")
    assert result["ok"] is True
    assert result["actions"] == [{"action": "status", "args": {}}]
    assert result["gpu_offload_verified"] is True
    assert "100% GPU" in result["ollama_ps"]


def test_ollama_smoke_test_rejects_wrong_action(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            content = json.dumps({"actions": [{"action": "commit", "args": {"message": "bad"}}]})
            return json.dumps({"message": {"content": content}}).encode()

    monkeypatch.setattr(
        ollama_gguf.urllib.request, "urlopen", lambda *_args, **_kwargs: FakeResponse()
    )
    with pytest.raises(ollama_gguf.OllamaGGUFError, match="expected status action"):
        ollama_gguf._smoke_test_ollama("sifo-sqlite-git-orchestrator")


def test_converter_uses_llama_cpp_virtualenv(tmp_path):
    env_python = tmp_path / ".venv-convert" / "bin" / "python"
    env_python.parent.mkdir(parents=True)
    env_python.write_text("#!/bin/sh")
    assert ollama_gguf._converter_python(tmp_path) == str(env_python)


def test_converter_honors_explicit_python_override(tmp_path, monkeypatch):
    python = tmp_path / "custom-python"
    python.write_text("#!/bin/sh")
    monkeypatch.setenv("LLAMA_CPP_PYTHON", str(python))
    assert ollama_gguf._converter_python(tmp_path) == str(python)


def test_ollama_smoke_test_rejects_cpu_only_execution(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            content = json.dumps({"actions": [{"action": "status", "args": {}}]})
            return json.dumps({"message": {"content": content}}).encode()

    monkeypatch.setattr(
        ollama_gguf.urllib.request, "urlopen", lambda *_args, **_kwargs: FakeResponse()
    )
    monkeypatch.setattr(
        ollama_gguf.subprocess, "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            stdout="sifo-sqlite-git-orchestrator 100% CPU", stderr="", returncode=0
        ),
    )
    with pytest.raises(ollama_gguf.OllamaGGUFError, match="Vulkan execution is not verified"):
        ollama_gguf._smoke_test_ollama("sifo-sqlite-git-orchestrator")


def test_ollama_smoke_test_can_be_cpu_only_only_when_explicitly_allowed(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            content = json.dumps({"actions": [{"action": "status", "args": {}}]})
            return json.dumps({"message": {"content": content}}).encode()

    monkeypatch.setattr(
        ollama_gguf.urllib.request, "urlopen", lambda *_args, **_kwargs: FakeResponse()
    )
    monkeypatch.setattr(
        ollama_gguf.subprocess, "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            stdout="sifo-sqlite-git-orchestrator 100% CPU", stderr="", returncode=0
        ),
    )
    result = ollama_gguf._smoke_test_ollama(
        "sifo-sqlite-git-orchestrator", require_gpu=False
    )
    assert result["ok"] is True
    assert result["gpu_offload_verified"] is False
