from pathlib import Path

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
