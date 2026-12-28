from __future__ import annotations

import json

import pytest

from sifo.runtime.chat_template import ChatTemplateError, render_model_chat_template
from sifo.runtime.ollama_native_executor import create_olmo3_native_executor


class _Store:
    def __init__(self, assets):
        self.assets = assets

    def get_asset_bytes(self, model_id, name):
        if name not in self.assets:
            raise KeyError(name)
        return self.assets[name]


def test_renders_sandboxed_model_chat_template_with_special_tokens():
    store = _Store({
        "chat_template.jinja": (
            "{{ bos_token }}{% for message in messages %}"
            "{{ message['role'] }}: {{ message['content'] }}\n{% endfor %}assistant:"
        ).encode(),
        "tokenizer_config.json": json.dumps({
            "bos_token": "<s>", "eos_token": "</s>",
        }).encode(),
    })
    prompt = render_model_chat_template(
        store, "fixture", [{"role": "user", "content": "hello"}],
    )
    assert prompt == "<s>user: hello\nassistant:"


def test_missing_chat_template_fails_closed():
    with pytest.raises(ChatTemplateError, match="no chat_template"):
        render_model_chat_template(_Store({}), "fixture", [
            {"role": "user", "content": "hello"},
        ])


def test_native_ollama_executor_uses_chat_template_and_serialized_graph():
    store = _Store({
        "chat_template.jinja": (
            "{% for message in messages %}{{ message['role'] }}={{ message['content'] }};"
            "{% endfor %}assistant="
        ).encode(),
    })

    class Checkpoint:
        def __init__(self):
            self.store = store

        def encode(self, prompt):
            return [1, 2]

    class Model:
        checkpoint = Checkpoint()

    class Graph:
        context_tokens = 64

        def __init__(self):
            self.calls = []

        def generate(self, prompt, **options):
            self.calls.append((prompt, options))
            return "native completion"

    graph = Graph()
    execute = create_olmo3_native_executor(Model(), graph, "fixture")
    streamed = []
    token_callback = streamed.append
    result = execute("fixture", [{"role": "user", "content": "hi"}], {
        "_sifo_api_mode": "chat", "temperature": 0.2, "top_k": 8,
        "top_p": 0.9, "num_predict": 12, "seed": 4,
        "_sifo_token_callback": token_callback,
    })
    assert result == "native completion"
    assert graph.calls == [(
        "user=hi;assistant=",
        {"max_new_tokens": 12, "temperature": 0.2, "top_k": 8,
         "top_p": 0.9, "seed": 4, "repeat_penalty": 1.0,
         "repeat_last_n": 64, "stop": [],
         "prompt_token_ids": [1, 2],
         "token_callback": token_callback},
    )]


def test_native_ollama_executor_rejects_unsupported_options():
    class Checkpoint:
        store = _Store({})

    class Model:
        checkpoint = Checkpoint()

    class Graph:
        def generate(self, *_args, **_kwargs):
            raise AssertionError("unsupported option must be rejected before inference")

    execute = create_olmo3_native_executor(Model(), Graph(), "fixture")
    with pytest.raises(Exception, match="unsupported Ollama generation options"):
        execute("fixture", [{"role": "user", "content": "hi"}], {
            "_sifo_api_mode": "generate", "mirostat": 1,
        })
