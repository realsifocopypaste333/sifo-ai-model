from __future__ import annotations

import json

import pytest

from sifo.runtime.chat_template import ChatTemplateError, render_model_chat_template
from sifo.runtime.ollama_native_executor import (
    create_olmo3_native_executor,
    validate_native_chat_path,
)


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
    assert len(graph.calls) == 1
    prompt, generation_options = graph.calls[0]
    assert prompt == "user=hi;assistant="
    assert {key: value for key, value in generation_options.items()
            if key != "token_callback"} == {
        "max_new_tokens": 12, "temperature": 0.2, "top_k": 8,
        "top_p": 0.9, "seed": 4, "repeat_penalty": 1.0,
        "repeat_last_n": 64, "stop": [], "prompt_token_ids": [1, 2],
        "reuse_prefix_tokens": 0,
        "reuse_prefix_tokens": 0,
    }
    assert callable(generation_options["token_callback"])
    generation_options["token_callback"]("wrapped callback")
    assert streamed == ["wrapped callback"]



def test_executor_reuses_verified_prefix_for_same_conversation_only(monkeypatch):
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
            return [ord(character) for character in prompt]

        def decode(self, token_ids, *, skip_special_tokens=True):
            return "".join(chr(token_id) for token_id in token_ids)

    class Model:
        checkpoint = Checkpoint()

    class KV:
        def __init__(self, nbytes):
            self.nbytes = nbytes

    class Graph:
        context_tokens = 4096

        def __init__(self):
            self.kv = KV(0)
            self._position = 0
            self.last_generated_token_ids = ()
            self.calls = []

        def reset(self):
            self.kv = KV(0)
            self._position = 0
            self.last_generated_token_ids = ()

        def truncate(self, length):
            assert length <= self._position
            self._position = length
            self.kv = KV(length)

        def generate(self, prompt, **options):
            self.calls.append((prompt, dict(options)))
            ids = options["prompt_token_ids"]
            assert options["reuse_prefix_tokens"] < len(ids)
            self._position = len(ids) + 1
            self.kv = KV(self._position)
            self.last_generated_token_ids = (ord("x"), ord("y"))
            return "x"

    monkeypatch.setenv("SIFO_SESSION_KV_CACHE_MIB", "1")
    graph = Graph()
    execute = create_olmo3_native_executor(Model(), graph, "fixture")

    execute("fixture", [{"role": "user", "content": "first"}], {
        "_sifo_api_mode": "chat", "_sifo_session_id": "conversation-a",
    })
    execute("fixture", [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "x"},
        {"role": "user", "content": "second"},
    ], {
        "_sifo_api_mode": "chat", "_sifo_session_id": "conversation-a",
    })
    same_session_prefix = graph.calls[-1][1]["reuse_prefix_tokens"]
    assert same_session_prefix > 0

    execute("fixture", [{"role": "user", "content": "other"}], {
        "_sifo_api_mode": "chat", "_sifo_session_id": "conversation-b",
    })
    assert graph.calls[-1][1]["reuse_prefix_tokens"] == 0


def test_native_chat_startup_probe_runs_template_tokenizer_and_graph_then_resets():
    store = _Store({
        "chat_template.jinja": (
            "{% for message in messages %}{{ message['role'] }}={{ message['content'] }};"
            "{% endfor %}assistant="
        ).encode(),
    })

    class Checkpoint:
        def __init__(self):
            self.store = store
            self.encode_calls = []

        def encode(self, prompt):
            self.encode_calls.append(prompt)
            return [1, 2]

    class Model:
        checkpoint = Checkpoint()

    class Graph:
        context_tokens = 64

        def __init__(self):
            self.generate_calls = []
            self.reset_calls = 0

        def generate(self, prompt, **options):
            self.generate_calls.append((prompt, options))
            options["progress_callback"]({
                "phase": "complete", "generated_tokens": 1,
            })
            return "x"

        def reset(self):
            self.reset_calls += 1

    graph = Graph()
    executor = create_olmo3_native_executor(Model(), graph, "fixture")

    report = validate_native_chat_path(executor, "fixture", graph)

    assert report == {
        "ok": True, "generated_tokens": 1, "generated_characters": 1,
    }
    assert graph.generate_calls[0][0] == "user=Halo;assistant="
    assert graph.generate_calls[0][1]["prompt_token_ids"] == [1, 2]
    assert graph.generate_calls[0][1]["max_new_tokens"] == 2
    assert graph.reset_calls == 1
    assert Model.checkpoint.encode_calls == ["user=Halo;assistant="]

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


def test_native_executor_compacts_old_history_when_prompt_exceeds_num_ctx():
    store = _Store({
        "chat_template.jinja": (
            "{% for message in messages %}{{ message['role'] }}:{{ message['content'] }}\n"
            "{% endfor %}assistant:"
        ).encode(),
    })

    class Checkpoint:
        def __init__(self):
            self.store = store

        def encode(self, text):
            return [ord(character) for character in text]

        def decode(self, token_ids, *, skip_special_tokens=True):
            return "".join(chr(token_id) for token_id in token_ids)

    class Model:
        checkpoint = Checkpoint()

    class Graph:
        context_tokens = 2048

        def __init__(self):
            self.calls = []

        def generate(self, prompt, **options):
            self.calls.append((prompt, options))
            assert len(options["prompt_token_ids"]) + options["max_new_tokens"] <= self.context_tokens
            return "answer"

    graph = Graph()
    execute = create_olmo3_native_executor(Model(), graph, "fixture")
    messages = [
        {"role": "user", "content": "A" * 1400},
        {"role": "assistant", "content": "B" * 600},
        {"role": "user", "content": "C" * 305},
    ]
    original_prompt = render_model_chat_template(store, "fixture", messages)
    assert len(Model.checkpoint.encode(original_prompt)) > 2300

    progress = []
    result = execute("fixture", messages, {
        "_sifo_api_mode": "chat",
        "num_ctx": 2048,
        "num_predict": 512,
        "_sifo_progress_callback": progress.append,
    })

    assert result == "answer"
    assert len(graph.calls) == 1
    prompt, options = graph.calls[0]
    assert "A" * 100 not in prompt
    assert "C" * 100 in prompt
    assert len(options["prompt_token_ids"]) <= 1536
    assert options["max_new_tokens"] == 512
    assert "removed 1 older message" in progress[-1]["detail"]
    assert len(messages) == 3  # Caller-owned history is never mutated.


def test_native_executor_truncates_an_oversized_latest_message_without_context_error():
    store = _Store({
        "chat_template.jinja": (
            "{% for message in messages %}{{ message['role'] }}:{{ message['content'] }}\n"
            "{% endfor %}assistant:"
        ).encode(),
    })

    class Checkpoint:
        def __init__(self):
            self.store = store

        def encode(self, text):
            return [ord(character) for character in text]

        def decode(self, token_ids, *, skip_special_tokens=True):
            return "".join(chr(token_id) for token_id in token_ids)

    class Model:
        checkpoint = Checkpoint()

    class Graph:
        context_tokens = 64

        def __init__(self):
            self.calls = []

        def generate(self, prompt, **options):
            self.calls.append((prompt, options))
            assert len(options["prompt_token_ids"]) + options["max_new_tokens"] <= self.context_tokens
            return "answer"

    graph = Graph()
    execute = create_olmo3_native_executor(Model(), graph, "fixture")
    latest = "begin-" + ("middle-" * 30) + "KEEP-THIS-END"
    result = execute("fixture", [{"role": "user", "content": latest}], {
        "_sifo_api_mode": "chat",
        "num_ctx": 64,
        "num_predict": 8,
    })

    assert result == "answer"
    prompt, options = graph.calls[0]
    assert len(options["prompt_token_ids"]) <= 56
    assert options["max_new_tokens"] == 8
    assert "begin-" in prompt
    assert "KEEP-THIS-END" in prompt
    assert prompt.count("middle-") < 30


def test_native_executor_reports_when_system_template_cannot_fit_context():
    store = _Store({
        "chat_template.jinja": (
            "{% for message in messages %}{{ message['role'] }}:{{ message['content'] }}\n"
            "{% endfor %}assistant:"
        ).encode(),
    })

    class Checkpoint:
        def __init__(self):
            self.store = store

        def encode(self, text):
            return [ord(character) for character in text]

        def decode(self, token_ids, *, skip_special_tokens=True):
            return "".join(chr(token_id) for token_id in token_ids)

    class Model:
        checkpoint = Checkpoint()

    class Graph:
        context_tokens = 32

        def generate(self, *_args, **_kwargs):
            raise AssertionError("an impossible system prompt must fail before graph execution")

    execute = create_olmo3_native_executor(Model(), Graph(), "fixture")
    with pytest.raises(Exception, match="system prompt and chat template require at least"):
        execute("fixture", [
            {"role": "system", "content": "S" * 80},
            {"role": "user", "content": "hello"},
        ], {"_sifo_api_mode": "chat", "num_ctx": 32, "num_predict": 4})


def test_native_executor_rejects_num_ctx_above_actual_server_graph_budget():
    class Store:
        def get_asset_bytes(self, *_args):
            raise KeyError("no asset")

    class Checkpoint:
        store = Store()

        def encode(self, text):
            return [ord(character) for character in text]

        def decode(self, token_ids, *, skip_special_tokens=True):
            return "".join(chr(token_id) for token_id in token_ids)

    class Model:
        checkpoint = Checkpoint()

    class Graph:
        context_tokens = 64

        def generate(self, *_args, **_kwargs):
            raise AssertionError("invalid context must fail before graph execution")

    execute = create_olmo3_native_executor(Model(), Graph(), "fixture")
    with pytest.raises(Exception, match="exceeds SIFO server context budget 64"):
        execute("fixture", [{"role": "user", "content": "hello"}], {
            "_sifo_api_mode": "generate", "num_ctx": 2048, "num_predict": 8
        })


def test_executor_retries_on_cpu_when_vulkan_fails_before_emitting_text():
    from sifo.runtime.vulkan_backend import VulkanBackendError

    store = _Store({
        "chat_template.jinja": (
            "{% for message in messages %}{{ message['role'] }}:{{ message['content'] }}\\n"
            "{% endfor %}assistant:"
        ).encode(),
    })

    class Checkpoint:
        def __init__(self):
            self.store = store

        def encode(self, text):
            return [ord(character) for character in text]

        def decode(self, token_ids, *, skip_special_tokens=True):
            return "".join(chr(token_id) for token_id in token_ids)

    class Model:
        checkpoint = Checkpoint()

    class Backend:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    class Graph:
        context_tokens = 128
        auto_fallback_to_cpu = True

        def __init__(self):
            self.backend = Backend()
            self.calls = 0
            self.resets = 0

        def reset(self):
            self.resets += 1

        def generate(self, _prompt, **options):
            self.calls += 1
            if self.backend is not None:
                raise VulkanBackendError("simulated device allocation failure")
            options["progress_callback"]({
                "phase": "complete", "prompt_tokens": 5,
                "processed_prompt_tokens": 5, "generated_tokens": 2,
            })
            return "CPU fallback answer"

    graph = Graph()
    original_backend = graph.backend
    execute = create_olmo3_native_executor(Model(), graph, "fixture")
    progress = []
    answer = execute("fixture", [{"role": "user", "content": "hello"}], {
        "_sifo_api_mode": "chat", "num_ctx": 128, "num_predict": 8,
        "_sifo_progress_callback": progress.append,
    })

    assert answer == "CPU fallback answer"
    assert graph.calls == 2
    assert graph.resets == 1
    assert graph.backend is None
    assert original_backend.closed


def test_executor_does_not_retry_after_streamed_text_has_been_emitted():
    from sifo.runtime.vulkan_backend import VulkanBackendError
    from sifo.runtime.ollama_native_executor import NativeBridgeError

    store = _Store({
        "chat_template.jinja": (
            "{% for message in messages %}{{ message['role'] }}:{{ message['content'] }}\\n"
            "{% endfor %}assistant:"
        ).encode(),
    })

    class Checkpoint:
        def __init__(self):
            self.store = store

        def encode(self, text):
            return [ord(character) for character in text]

        def decode(self, token_ids, *, skip_special_tokens=True):
            return "".join(chr(token_id) for token_id in token_ids)

    class Model:
        checkpoint = Checkpoint()

    class Backend:
        def close(self):
            raise AssertionError("partially streamed requests must not close/retry Vulkan")

    class Graph:
        context_tokens = 128
        auto_fallback_to_cpu = True

        def __init__(self):
            self.backend = Backend()
            self.calls = 0

        def reset(self):
            raise AssertionError("partially streamed requests must not be reset")

        def generate(self, _prompt, **options):
            self.calls += 1
            options["token_callback"]("partial output")
            raise VulkanBackendError("simulated post-output device failure")

    graph = Graph()
    execute = create_olmo3_native_executor(Model(), graph, "fixture")
    fragments = []
    with pytest.raises(NativeBridgeError, match="native OLMo 3 generation failed"):
        execute("fixture", [{"role": "user", "content": "hello"}], {
            "_sifo_api_mode": "chat", "num_ctx": 128, "num_predict": 8,
            "_sifo_token_callback": fragments.append,
        })
    assert fragments == ["partial output"]
    assert graph.calls == 1
