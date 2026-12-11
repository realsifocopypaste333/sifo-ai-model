"""Ollama request adapter that executes only the SIFO OLMo 3 CPU graph."""
from __future__ import annotations

import threading
from typing import Any, Mapping

from sifo.runtime.chat_template import render_model_chat_template
from sifo.runtime.ollama_native_bridge import NativeBridgeError


_SUPPORTED_OPTIONS = {"temperature", "top_k", "top_p", "num_predict", "seed"}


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
        unsupported = set(options) - _SUPPORTED_OPTIONS - {"_sifo_api_mode"}
        if unsupported:
            raise NativeBridgeError(
                "unsupported Ollama generation options: " + ", ".join(sorted(unsupported))
            )
        temperature = float(options.get("temperature", 0.7))
        top_k = int(options.get("top_k", 50))
        top_p = float(options.get("top_p", 0.95))
        max_new_tokens = int(options.get("num_predict", 128))
        seed_value = options.get("seed")
        seed = None if seed_value is None or int(seed_value) < 0 else int(seed_value)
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
            prompt = "\\n\\n".join(system + user)
        else:
            raise NativeBridgeError(f"unknown SIFO API mode: {mode}")
        with lock:
            try:
                return graph.generate(
                    prompt,
                    max_new_tokens=max_new_tokens,
                    temperature=temperature,
                    top_k=top_k,
                    top_p=top_p,
                    seed=seed,
                )
            except Exception as exc:
                raise NativeBridgeError(f"SIFO native OLMo 3 generation failed: {exc}") from exc

    return execute
