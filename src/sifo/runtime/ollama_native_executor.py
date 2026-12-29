"""Ollama request adapter that executes only the SIFO OLMo 3 CPU graph."""
from __future__ import annotations

from collections import OrderedDict
import os
import threading
from typing import Any, Mapping

from sifo.runtime.chat_template import render_model_chat_template
from sifo.runtime.ollama_native_bridge import NativeBridgeError


_SUPPORTED_OPTIONS = {
    "temperature", "top_k", "top_p", "num_predict", "seed", "num_ctx",
    "repeat_penalty", "repeat_last_n", "stop",
}


def _render_prompt(
    model: Any, model_id: str, mode: str, messages: list[dict[str, str]]
) -> str:
    if mode == "chat":
        return render_model_chat_template(model.checkpoint.store, model_id, messages)
    if mode == "generate":
        system = [item["content"] for item in messages if item["role"] == "system"]
        user = [item["content"] for item in messages if item["role"] == "user"]
        if not user:
            raise NativeBridgeError("generate request is missing a user prompt")
        return "\n\n".join(system + user)
    raise NativeBridgeError(f"unknown SIFO API mode: {mode}")


def _fit_prompt_to_context(
    model: Any,
    model_id: str,
    mode: str,
    messages: list[dict[str, str]],
    context_limit: int,
    requested_max_new_tokens: int,
) -> tuple[str, list[int], int, int]:
    """Compact old conversation turns, then shorten an oversized latest message.

    System messages and the newest prompt-bearing message are always retained.
    Older turns are removed first; if necessary, the latest message is shortened
    with a marker while retaining both its beginning and ending. The rendered
    prompt is re-tokenized so accounting includes the model-owned chat template.
    """
    working = [dict(message) for message in messages]

    def render_and_encode() -> tuple[str, list[int]]:
        prompt_text = _render_prompt(model, model_id, mode, working)
        return prompt_text, list(model.checkpoint.encode(prompt_text))

    prompt, prompt_ids = render_and_encode()
    if len(prompt_ids) <= context_limit:
        return prompt, prompt_ids, 0, 0

    def is_prompt_message(message: Mapping[str, Any]) -> bool:
        if message.get("role") == "system":
            return False
        return mode != "generate" or message.get("role") == "user"

    def latest_prompt_message_index() -> int:
        return max(
            (index for index, message in enumerate(working)
             if is_prompt_message(message)),
            default=-1,
        )

    if requested_max_new_tokens == 0:
        response_reserve = 0
    elif requested_max_new_tokens < 0:
        response_reserve = min(512, max(1, context_limit // 3))
    else:
        # Honour the caller's requested answer budget when compacting an
        # oversized prompt. The previous 256-token ceiling could silently
        # truncate a requested 512–1024-token answer after context compaction.
        response_reserve = min(
            requested_max_new_tokens, max(1, context_limit // 2)
        )
    prompt_budget = max(1, context_limit - response_reserve)

    latest_index = latest_prompt_message_index()
    if latest_index < 0:
        raise NativeBridgeError(
            f"system prompt and chat template require {len(prompt_ids)} tokens, "
            f"exceeding the {context_limit}-token context; no conversation history "
            "can be compacted"
        )

    removed_messages = 0
    while len(prompt_ids) > prompt_budget:
        removable_index = next(
            (
                index for index, message in enumerate(working)
                if index != latest_index and is_prompt_message(message)
            ),
            None,
        )
        if removable_index is None:
            break
        working.pop(removable_index)
        removed_messages += 1
        latest_index = latest_prompt_message_index()
        prompt, prompt_ids = render_and_encode()
    if len(prompt_ids) <= prompt_budget:
        return prompt, prompt_ids, removed_messages, 0

    # The latest prompt-bearing message is still too large. Preserve both
    # its leading instructions and its ending query, and account for template text.
    latest_index = latest_prompt_message_index()
    latest_message = working[latest_index]
    original_content = latest_message.get("content")
    if not isinstance(original_content, str):
        raise NativeBridgeError("latest conversation message must contain text")
    content_token_ids = list(model.checkpoint.encode(original_content))
    decode = getattr(model.checkpoint, "decode", None)
    if not callable(decode) or not content_token_ids:
        raise NativeBridgeError(
            f"prompt has {len(prompt_ids)} tokens but request num_ctx is {context_limit}; "
            "the oversized latest message cannot be safely shortened by this tokenizer"
        )

    def decode_part(token_ids: list[int]) -> str:
        try:
            return decode(token_ids, skip_special_tokens=True)
        except TypeError:
            return decode(token_ids)

    def compact_content(keep: int) -> str:
        if keep >= len(content_token_ids):
            return original_content
        prefix_count = (keep + 1) // 2
        suffix_count = keep // 2
        prefix = decode_part(content_token_ids[:prefix_count])
        suffix = decode_part(content_token_ids[-suffix_count:]) if suffix_count else ""
        return prefix + "\n[…]\n" + suffix

    low, high = 1, len(content_token_ids)
    best_prompt: str | None = None
    best_ids: list[int] | None = None
    best_keep = 0
    while low <= high:
        keep = (low + high) // 2
        latest_message["content"] = compact_content(keep)
        candidate_prompt, candidate_ids = render_and_encode()
        if len(candidate_ids) <= prompt_budget:
            best_prompt, best_ids, best_keep = candidate_prompt, candidate_ids, keep
            low = keep + 1
        else:
            high = keep - 1

    if best_prompt is None or best_ids is None:
        latest_message["content"] = ""
        _, empty_content_ids = render_and_encode()
        raise NativeBridgeError(
            f"system prompt and chat template require at least {len(empty_content_ids)} "
            f"tokens, leaving no room for the latest message within num_ctx={context_limit}; "
            "reduce the system prompt or increase the server context budget"
        )

    latest_message["content"] = compact_content(best_keep)
    prompt, prompt_ids = render_and_encode()
    if len(prompt_ids) > prompt_budget:
        # Defensive guard for tokenizers whose decode/encode boundary is not
        # perfectly monotonic; never hand an over-budget prompt to the graph.
        raise NativeBridgeError(
            "could not compact the latest message to a verified token-safe prompt "
            f"within num_ctx={context_limit}"
        )
    return (
        prompt,
        prompt_ids,
        removed_messages,
        len(content_token_ids) - best_keep,
    )


def create_olmo3_native_executor(model: Any, graph: Any, model_id: str):
    """Build a serialized executor closure for one already-loaded SIFO model."""
    lock = threading.Lock()
    inactive_sessions: OrderedDict[str, dict[str, Any]] = OrderedDict()
    active_session_id: str | None = None
    active_processed_tokens: tuple[int, ...] = ()
    try:
        cache_mib = int(os.environ.get("SIFO_SESSION_KV_CACHE_MIB", "256"))
    except (TypeError, ValueError):
        cache_mib = 256
    try:
        max_sessions = int(os.environ.get("SIFO_SESSION_KV_CACHE_MAX_SESSIONS", "8"))
    except (TypeError, ValueError):
        max_sessions = 8
    session_cache_limit = max(0, min(cache_mib, 65536)) * 1024 * 1024
    max_sessions = max(1, min(max_sessions, 128))

    def _kv_bytes() -> int:
        cache = getattr(graph, "kv", None)
        return int(getattr(cache, "nbytes", 0) or 0)

    def _total_cached_bytes() -> int:
        return _kv_bytes() + sum(
            int(getattr(state.get("kv"), "nbytes", 0) or 0)
            for state in inactive_sessions.values()
        )

    def _evict_inactive_sessions() -> None:
        while inactive_sessions and (
            _total_cached_bytes() > session_cache_limit
            or len(inactive_sessions) + (1 if active_session_id else 0) > max_sessions
        ):
            inactive_sessions.popitem(last=False)

    def _save_active_session() -> None:
        if not active_session_id:
            return
        position = int(getattr(graph, "_position", 0) or 0)
        cache = getattr(graph, "kv", None)
        if (
            position > 0 and cache is not None
            and int(getattr(cache, "nbytes", 0) or 0) <= session_cache_limit
            and len(active_processed_tokens) == position
        ):
            inactive_sessions[active_session_id] = {
                "kv": cache,
                "position": position,
                "tokens": active_processed_tokens,
            }
            inactive_sessions.move_to_end(active_session_id)
        else:
            inactive_sessions.pop(active_session_id, None)

    def _prepare_session(session_id: str | None, prompt_ids: list[int]) -> int:
        nonlocal active_session_id, active_processed_tokens
        if session_id != active_session_id:
            _save_active_session()
            if session_id is None:
                graph.reset()
                active_session_id = None
                active_processed_tokens = ()
            else:
                saved = inactive_sessions.pop(session_id, None)
                if saved is not None:
                    graph.kv = saved["kv"]
                    graph._position = int(saved["position"])
                    active_processed_tokens = tuple(saved["tokens"])
                else:
                    graph.reset()
                    active_processed_tokens = ()
                active_session_id = session_id
            _evict_inactive_sessions()
        if session_id is None:
            return 0
        # Only an exact token prefix may reuse K/V. Any edit, context compaction,
        # tokenizer-boundary difference, or changed system prompt forces a shorter
        # match (or a clean prefill), never stale attention state.
        prefix = 0
        for old_token, new_token in zip(active_processed_tokens, prompt_ids):
            if old_token != new_token:
                break
            prefix += 1
        return min(prefix, max(0, len(prompt_ids) - 1))

    def _finish_session(session_id: str | None, prompt_ids: list[int]) -> None:
        nonlocal active_processed_tokens
        if session_id is None:
            return
        generated = tuple(getattr(graph, "last_generated_token_ids", ()) or ())
        processed = tuple(prompt_ids) + generated[:-1]
        position = int(getattr(graph, "_position", -1))
        if position != len(processed):
            graph.reset()
            active_processed_tokens = ()
        else:
            active_processed_tokens = processed
        _evict_inactive_sessions()
        if (
            _kv_bytes() > session_cache_limit
            or _total_cached_bytes() > session_cache_limit
        ):
            graph.reset()
            active_processed_tokens = ()
            _evict_inactive_sessions()

    def execute(
        requested_model_id: str,
        messages: list[dict[str, str]],
        options: Mapping[str, Any],
    ) -> str:
        if requested_model_id != model_id:
            raise NativeBridgeError("requested model is not the loaded SIFO model")
        if not messages:
            raise NativeBridgeError("request has no messages")
        mode = options.get("_sifo_api_mode", "chat")
        raw_session_id = options.get("_sifo_session_id")
        session_id = (
            raw_session_id.strip()
            if mode == "chat" and isinstance(raw_session_id, str)
            and raw_session_id.strip() and len(raw_session_id) <= 128
            else None
        )
        cancel_event = options.get("_sifo_cancel_event")
        progress_callback = options.get("_sifo_progress_callback")
        token_callback = options.get("_sifo_token_callback")
        unsupported = set(options) - _SUPPORTED_OPTIONS - {
            "_sifo_api_mode", "_sifo_cancel_event", "_sifo_progress_callback",
            "_sifo_token_callback", "_sifo_session_id",
        }
        if unsupported:
            raise NativeBridgeError(
                "unsupported Ollama generation options: " + ", ".join(sorted(unsupported))
            )
        temperature = float(options.get("temperature", 0.7))
        top_k = int(options.get("top_k", 50))
        top_p = float(options.get("top_p", 0.95))
        max_new_tokens = int(options.get("num_predict", 128))
        server_context_limit = int(graph.context_tokens)
        requested_context = options.get("num_ctx")
        context_limit = server_context_limit if requested_context is None else int(requested_context)
        if context_limit < 1:
            raise NativeBridgeError("requested num_ctx must be a positive integer")
        if context_limit > server_context_limit:
            raise NativeBridgeError(
                f"requested num_ctx={context_limit} exceeds SIFO server context budget "
                f"{server_context_limit}; increase the server/model context setting first"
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
            progress_callback({
                "phase": "preparing",
                "detail": "Preparing the conversation template",
                "prompt_tokens": 0,
                "processed_prompt_tokens": 0,
                "generated_tokens": 0,
            })
        try:
            prompt, prompt_token_ids, removed_messages, shortened_tokens = (
                _fit_prompt_to_context(
                    model,
                    model_id,
                    mode,
                    messages,
                    context_limit,
                    max_new_tokens,
                )
            )
        except NativeBridgeError:
            raise
        except Exception as exc:
            raise NativeBridgeError(str(exc)) from exc

        prompt_tokens = len(prompt_token_ids)
        remaining = context_limit - prompt_tokens
        if max_new_tokens < 0:
            max_new_tokens = remaining
        else:
            max_new_tokens = min(max_new_tokens, remaining)
        detail = "Prompt fits the configured model context"
        if removed_messages or shortened_tokens:
            detail = (
                f"Context compacted safely: removed {removed_messages} older message(s)"
                + (
                    f", compacted the middle of the latest message by "
                    f"{shortened_tokens} token(s) while preserving its beginning and ending"
                    if shortened_tokens else ""
                )
            )
        if callable(progress_callback):
            progress_callback({
                "phase": "tokenizing",
                "detail": detail,
                "prompt_tokens": prompt_tokens,
                "processed_prompt_tokens": 0,
                "generated_tokens": 0,
            })
        with lock:
            reuse_prefix_tokens = _prepare_session(session_id, prompt_token_ids)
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
                    "reuse_prefix_tokens": reuse_prefix_tokens,
                }
                emitted_output = False

                def forward_progress(update: Mapping[str, Any]) -> None:
                    if callable(progress_callback):
                        progress_callback(update)

                def forward_token(fragment: str) -> None:
                    nonlocal emitted_output
                    if isinstance(fragment, str) and fragment:
                        emitted_output = True
                    if callable(token_callback):
                        token_callback(fragment)

                if cancel_event is not None:
                    generation_options["cancel_event"] = cancel_event
                if callable(progress_callback):
                    generation_options["progress_callback"] = forward_progress
                if callable(token_callback):
                    generation_options["token_callback"] = forward_token
                try:
                    result = graph.generate(prompt, **generation_options)
                    _finish_session(session_id, prompt_token_ids)
                    return result
                except Exception as exc:
                    from sifo.runtime.olmo3_graph import GenerationCancelledError
                    if isinstance(exc, GenerationCancelledError):
                        active_processed_tokens = ()
                        if not emitted_output:
                            graph.reset()
                        if session_id is not None:
                            inactive_sessions.pop(session_id, None)
                        return ""
                    if (
                        not isinstance(exc, NativeBridgeError)
                        and not emitted_output
                        and (cancel_event is None or not cancel_event.is_set())
                    ):
                        from sifo.runtime.vulkan_backend import VulkanBackendError
                        backend = getattr(graph, "backend", None)
                        if (
                            isinstance(exc, VulkanBackendError)
                            and backend is not None
                            and getattr(graph, "auto_fallback_to_cpu", False) is True
                        ):
                            try:
                                backend.close()
                            except Exception:
                                pass
                            graph.backend = None
                            graph.reset()
                            active_processed_tokens = ()
                            generation_options["reuse_prefix_tokens"] = 0
                            forward_progress({
                                "phase": "prefill",
                                "detail": (
                                    "Vulkan failed before output; retrying this request "
                                    "with the CPU reference backend"
                                ),
                                "prompt_tokens": prompt_tokens,
                                "processed_prompt_tokens": 0,
                                "generated_tokens": 0,
                            })
                            try:
                                fallback_result = graph.generate(prompt, **generation_options)
                                _finish_session(session_id, prompt_token_ids)
                                return fallback_result
                            except GenerationCancelledError:
                                graph.reset()
                                active_processed_tokens = ()
                                return ""
                            except Exception as fallback_exc:
                                raise NativeBridgeError(
                                    "SIFO Vulkan failed and CPU fallback also failed: "
                                    f"{fallback_exc}"
                                ) from fallback_exc
                    if emitted_output:
                        # Do not mutate a graph after visible partial output.
                        # The next request will see an invalidated token key and reset.
                        active_processed_tokens = ()
                    else:
                        graph.reset()
                        active_processed_tokens = ()
                    if session_id is not None:
                        inactive_sessions.pop(session_id, None)
                    raise NativeBridgeError(
                        f"SIFO native OLMo 3 generation failed: {exc}"
                    ) from exc
            except NativeBridgeError:
                raise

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
