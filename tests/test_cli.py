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



def test_workspace_cli_lists_safe_source_files(tmp_path, monkeypatch, capsys):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("VALUE = 7\\n", encoding="utf-8")
    (tmp_path / ".env").write_text("TOKEN=hidden\\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["sifo", "workspace", "list", str(tmp_path)])
    main()
    output = capsys.readouterr().out
    assert "src/app.py" in output
    assert ".env" not in output


def test_workspace_cli_searches_source(tmp_path, monkeypatch, capsys):
    (tmp_path / "engine.py").write_text("def run():\\n    return 'SIFO native'\\n", encoding="utf-8")
    monkeypatch.setattr(
        sys, "argv",
        ["sifo", "workspace", "search", str(tmp_path), "SIFO native", "--glob", "*.py"],
    )
    main()
    output = capsys.readouterr().out
    assert '"count": 1' in output
    assert "engine.py" in output
