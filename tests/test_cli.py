import sys

import pytest

from sifo.cli import main, ollama_status


def test_ollama_status_is_graceful_when_unavailable():
    result = ollama_status("http://127.0.0.1:1")
    assert result["available"] is False
    assert result["url"] == "http://127.0.0.1:1"


@pytest.mark.parametrize(
    "arguments",
    [
        ("model-import-gguf", "--source", "/tmp/unused.gguf"),
        ("model-verify-gguf",),
        ("model-build-virtual-gguf", "--llama-cpp-dir", "/tmp/unused"),
        ("model-mount-gguf", "--mountpoint", "/tmp/unused"),
        ("model-serve-gguf", "--llama-server", "/tmp/unused", "--mountpoint", "/tmp/unused"),
        ("model-export-ollama-olmo3", "--create", "--llama-cpp-dir", "/tmp/unused"),
        ("model-setup-ollama-olmo3", "--llama-cpp-dir", "/tmp/unused"),
        ("model-setup-virtual-gguf", "--llama-cpp-dir", "/tmp/unused"),
    ],
)
def test_legacy_model_commands_fail_closed_without_side_effects(monkeypatch, arguments):
    monkeypatch.setattr(sys, "argv", ["sifo", *arguments])
    with pytest.raises(SystemExit) as error:
        main()
    assert "retired and disabled" in str(error.value)
