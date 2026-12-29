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


def test_model_inspect_config_reports_family_without_claiming_inference(monkeypatch, tmp_path, capsys):
    import json

    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({
        "model_type": "llama",
        "architectures": ["LlamaForCausalLM"],
        "hidden_size": 4096,
        "num_hidden_layers": 32,
        "num_attention_heads": 32,
        "vocab_size": 32000,
    }), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "sifo", "model-inspect-config",
        "--config", str(config_path),
        "--model-id", "example/llama",
        "--source-format", "safetensors",
        "--revision", "a" * 40,
        "--license", "Apache-2.0",
        "--task", "text-generation",
        "--tensor-dtype", "BF16",
        "--processor-file", "tokenizer.json",
    ])

    main()

    report = json.loads(capsys.readouterr().out)
    assert report["inspection"]["family"] == "decoder-only"
    assert report["descriptor"]["tensor_dtypes"] == ["bfloat16"]
    assert report["adapter_resolution"]["status"] == "recognized-but-not-supported"
    assert report["adapter_resolution"]["native_execution_claim"] is False
    assert report["scope"].startswith("config-and-metadata-only")


def test_model_inspect_config_rejects_invalid_json_without_loading_model(monkeypatch, tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text("{invalid json", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "sifo", "model-inspect-config",
        "--config", str(config_path),
        "--model-id", "broken-model",
    ])

    with pytest.raises(SystemExit, match="Could not read model config"):
        main()


@pytest.mark.parametrize("command", ["ollama-native-serve", "model-generate-olmo3"])
def test_native_olmo3_commands_default_to_32k_context(monkeypatch, command):
    import argparse

    monkeypatch.delenv("SIFO_CONTEXT_TOKENS", raising=False)
    captured = {}
    original_parse_args = argparse.ArgumentParser.parse_args

    class StopAfterParse(Exception):
        pass

    def capture_parse_args(parser, *args, **kwargs):
        namespace = original_parse_args(parser, *args, **kwargs)
        captured.update(vars(namespace))
        raise StopAfterParse

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", capture_parse_args)
    argv = ["sifo", command]
    if command == "model-generate-olmo3":
        argv.extend(["--prompt", "hello"])
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(StopAfterParse):
        main()

    assert captured["context_tokens"] == 32768


def test_native_olmo3_commands_allow_65k_context_environment_override(monkeypatch):
    import argparse

    captured = {}
    original_parse_args = argparse.ArgumentParser.parse_args

    class StopAfterParse(Exception):
        pass

    def capture_parse_args(parser, *args, **kwargs):
        namespace = original_parse_args(parser, *args, **kwargs)
        captured.update(vars(namespace))
        raise StopAfterParse

    monkeypatch.setenv("SIFO_CONTEXT_TOKENS", "65536")
    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", capture_parse_args)
    monkeypatch.setattr(sys, "argv", ["sifo", "ollama-native-serve"])
    with pytest.raises(StopAfterParse):
        main()

    assert captured["context_tokens"] == 65536
