"""Ollama request adapter that executes only the SIFO OLMo 3 CPU graph."""
from __future__ import annotations

import threading
from typing import Any, Mapping

from sifo.runtime.chat_template import render_model_chat_template
from sifo.runtime.ollama_native_bridge import NativeBridgeError


_SUPPORTED_OPTIONS = {"temperature", "top_k", "top_p", "num_predict", "seed", "num_ctx", "repeat_penalty", "repeat_last_n", "stop"}


def create_olmo3_native_executor(model: Any, graph: Any, model_id: str):
    """Build a serialized executor closure for one already-loaded SIFO model."""
    lock = threading.Lock()

    def execute(requested_model_id: str, messages: list[dict[str, str]],
                options: Mapping[str, Any]) -> str:
        if requested_model_id != model_id:
            raise NativeBridgeError("requested model is not the loaded SIFO model")
        if not messages:
            raise NativeBridgeError("request has no messages")
        mode = options.get("_sifo_api_mode", "chat")
        cancel_event = options.get("_sifo_cancel_event")
        progress_callback = options.get("_sifo_progress_callback")
        token_callback = options.get("_sifo_token_callback")
        unsupported = set(options) - _SUPPORTED_OPTIONS - {
            "_sifo_api_mode", "_sifo_cancel_event", "_sifo_progress_callback",
            "_sifo_token_callback",
        }
        if unsupported:
            raise NativeBridgeError(
                "unsupported Ollama generation options: " + ", ".join(sorted(unsupported))
            )
        temperature = float(options.get("temperature", 0.7))
        top_k = int(options.get("top_k", 50))
        top_p = float(options.get("top_p", 0.95))
        max_new_tokens = int(options.get("num_predict", 128))
        context_limit = int(options.get("num_ctx", graph.context_tokens))
        if context_limit < 1 or context_limit > graph.context_tokens:
            raise NativeBridgeError(
                f"requested num_ctx={context_limit} exceeds SIFO server context budget {graph.context_tokens}"
            )
        seed_value = options.get("seed")
        seed = None if seed_value is None or int(seed_value) < 0 else int(seed_value)
        repeat_penalty = float(options.get("repeat_penalty", 1.0))
        repeat_last_n = int(options.get("repeat_last_n", 64))
        stop_value = options.get("stop") or []
        stop = [stop_value] if isinstance(stop_value, str) else stop_value
        if not isinstance(stop, list) or any(not isinstance(item, str) for item in stop):
            raise NativeBridgeError("stop must be a string or an array of strings")
        if callable(progress_callback):
            progress_callback({"phase": "preparing", "detail": "Preparing the conversation template",
                               "prompt_tokens": 0, "processed_prompt_tokens": 0, "generated_tokens": 0})
        if mode == "chat":
            try:
                prompt = render_model_chat_template(
                    model.checkpoint.store, model_id, messages
                )
            except Exception as exc:
                raise NativeBridgeError(str(exc)) from exc
        elif mode == "generate":
            system = [item["content"] for item in messages if item["role"] == "system"]
            user = [item["content"] for item in messages if item["role"] == "user"]
            if not user:
                raise NativeBridgeError("generate request is missing a user prompt")
            prompt = "\n\n".join(system + user)
        else:
            raise NativeBridgeError(f"unknown SIFO API mode: {mode}")
        prompt_token_ids = model.checkpoint.encode(prompt)
        prompt_tokens = len(prompt_token_ids)
        remaining = context_limit - prompt_tokens
        if remaining < 0:
            raise NativeBridgeError(
                f"prompt has {prompt_tokens} tokens but request num_ctx is {context_limit}"
            )
        if max_new_tokens < 0:
            max_new_tokens = remaining
        else:
            max_new_tokens = min(max_new_tokens, remaining)
        if callable(progress_callback):
            progress_callback({"phase": "tokenizing", "detail": "Calculating prompt length",
                               "prompt_tokens": prompt_tokens, "processed_prompt_tokens": 0,
                               "generated_tokens": 0})
        with lock:
            try:
                generation_options = {
                    "max_new_tokens": max_new_tokens,
                    "temperature": temperature,
                    "top_k": top_k,
                    "top_p": top_p,
                    "seed": seed,
                    "repeat_penalty": repeat_penalty,
                    "repeat_last_n": repeat_last_n,
                    "stop": stop,
                    "prompt_token_ids": prompt_token_ids,
                }
                if cancel_event is not None:
                    generation_options["cancel_event"] = cancel_event
                if callable(progress_callback):
                    generation_options["progress_callback"] = progress_callback
                if callable(token_callback):
                    generation_options["token_callback"] = token_callback
                return graph.generate(prompt, **generation_options)
            except Exception as exc:
                from sifo.runtime.olmo3_graph import GenerationCancelledError
                if isinstance(exc, GenerationCancelledError):
                    return ""
                raise NativeBridgeError(f"SIFO native OLMo 3 generation failed: {exc}") from exc

    execute.supports_sifo_control = True
    return execute


def validate_native_chat_path(executor: Any, model_id: str, graph: Any) -> dict[str, Any]:
    """Exercise the exact template → tokenizer → SQLite graph path before HTTP serving."""
    progress: dict[str, Any] = {}

    def capture_progress(update: Mapping[str, Any]) -> None:
        if isinstance(update, Mapping):
            progress.update(update)

    try:
        result = executor(
            model_id,
            [{"role": "user", "content": "Halo"}],
            {
                "_sifo_api_mode": "chat",
                "_sifo_progress_callback": capture_progress,
                "temperature": 0.0,
                "top_k": 1,
                "top_p": 1.0,
                "num_predict": 2,
            },
        )
        if not isinstance(result, str):
            raise NativeBridgeError("native chat startup test returned a non-text result")
        if progress.get("phase") != "complete":
            raise NativeBridgeError(
                "native chat startup test did not reach the completed generation phase"
            )
        return {
            "ok": True,
            "generated_tokens": int(progress.get("generated_tokens", 0)),
            "generated_characters": len(result),
        }
    finally:
        reset = getattr(graph, "reset", None)
        if callable(reset):
            reset()

