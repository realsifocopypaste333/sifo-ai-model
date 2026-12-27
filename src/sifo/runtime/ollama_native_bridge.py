"""Ollama HTTP protocol adapter for SIFO-native inference.

No upstream/proxy URL exists here. A caller must inject a qualified SIFO model
registry and native executor. The adapter fails closed when either is absent.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Iterable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from urllib.request import Request, urlopen
import threading
import uuid

from sifo.runtime.webchat import WEB_CHAT_HTML


class _DuckDuckGoResultsParser(HTMLParser):
    """Extract ordinary result links from DuckDuckGo's HTML search page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[dict[str, str]] = []
        self._current: dict[str, str] | None = None
        self._capture: str | None = None
        self._capture_tag: str | None = None
        self._capture_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        if tag == "div" and "result" in classes:
            self._finish_current()
            self._current = {"title": "", "url": "", "snippet": ""}
        if self._current is None:
            return
        if self._capture is not None:
            self._capture_depth += 1
        if tag == "a" and "result__a" in classes:
            self._capture = "title"
            self._capture_tag = "a"
            self._capture_depth = 0
            self._current["url"] = attributes.get("href") or ""
        elif tag in {"a", "div"} and "result__snippet" in classes:
            self._capture = "snippet"
            self._capture_tag = tag
            self._capture_depth = 0

    def handle_endtag(self, tag: str) -> None:
        if self._capture is None:
            return
        if tag == self._capture_tag and self._capture_depth == 0:
            self._capture = None
            self._capture_tag = None
            return
        if self._capture_depth:
            self._capture_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._current is not None and self._capture is not None:
            self._current[self._capture] += data

    def _finish_current(self) -> None:
        if self._current is None:
            return
        title = " ".join(self._current["title"].split())
        snippet = " ".join(self._current["snippet"].split())
        target = self._current["url"].strip()
        parsed = urlsplit(target)
        if parsed.hostname and parsed.hostname.lower().endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
            redirected = parse_qs(parsed.query).get("uddg")
            if redirected:
                target = unquote(redirected[0])
                parsed = urlsplit(target)
        if (
            title
            and parsed.scheme in {"http", "https"}
            and parsed.hostname
            and len(self.results) < 20
        ):
            self.results.append({
                "title": title[:400],
                "url": target[:2048],
                "domain": parsed.hostname.lower(),
                "snippet": snippet[:1200],
            })
        self._current = None

    def close(self) -> None:
        super().close()
        self._finish_current()


def _search_duckduckgo(query: str, search_type: str = "web") -> list[dict[str, str]]:
    """Search DuckDuckGo directly; results never enter the model executor."""
    params = {"q": query}
    if search_type == "news":
        params["ia"] = "news"
    request = Request(
        "https://html.duckduckgo.com/html/?" + urlencode(params),
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urlopen(request, timeout=12) as response:
        page = response.read(2_000_000).decode("utf-8", errors="replace")
    parser = _DuckDuckGoResultsParser()
    parser.feed(page)
    parser.close()
    return parser.results


class NativeBridgeError(RuntimeError):
    """The native SIFO bridge cannot safely serve the requested model."""


NativeExecutor = Callable[[str, list[dict[str, str]], Mapping[str, Any]], str | Iterable[str]]


def _json_bytes(value: dict[str, Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _normalise_model_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ValueError("model name cannot be empty")
    return name if ":" in name else f"{name}:latest"


def create_native_ollama_server(
    host: str,
    port: int,
    *,
    models: Mapping[str, Mapping[str, Any]],
    executor: NativeExecutor,
    runtime_info: Mapping[str, Any] | None = None,
) -> ThreadingHTTPServer:
    """Create an Ollama-compatible server backed only by an injected SIFO executor."""
    if not callable(executor):
        raise TypeError("a SIFO-native executor is required")
    if not models:
        raise ValueError("at least one API-qualified SIFO model is required")

    registry: dict[str, tuple[str, dict[str, Any]]] = {}
    for model_id, metadata in models.items():
        if not isinstance(model_id, str) or not model_id.strip():
            raise ValueError("model registry contains an invalid model id")
        if not isinstance(metadata, Mapping):
            raise ValueError(f"metadata for {model_id!r} must be an object")
        public_name = _normalise_model_name(str(metadata.get("name") or model_id))
        family = str(metadata.get("family") or "unknown")
        public = {
            "name": public_name,
            "model": public_name,
            "modified_at": str(metadata.get("modified_at") or datetime.now(timezone.utc).isoformat()),
            "size": int(metadata.get("size") or 0),
            "digest": str(metadata.get("digest") or ""),
            "details": {
                "format": "sifo",
                "family": family,
                "families": [family],
                "parameter_size": str(metadata.get("parameter_size") or "unknown"),
                "quantization_level": str(metadata.get("quantization_level") or "unknown"),
            },
        }
        registry[public_name] = (model_id, public)
        registry[model_id] = (model_id, public)

    runtime = dict(runtime_info or {})
    request_states: dict[str, dict[str, Any]] = {}
    request_events: dict[str, threading.Event] = {}
    request_lock = threading.Lock()

    def _set_state(request_id: str, **updates: Any) -> None:
        with request_lock:
            state = request_states.get(request_id)
            if state is not None:
                state.update(updates)
                state["elapsed_seconds"] = round(time.monotonic() - state["started_monotonic"], 1)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            body = _json_bytes(payload)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _read(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ValueError("invalid Content-Length") from exc
            if length <= 0 or length > 16 * 1024 * 1024:
                raise ValueError("request body must be between 1 byte and 16 MiB")
            value = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError("request body must be a JSON object")
            return value

        def _resolve(self, requested: Any):
            if not isinstance(requested, str) or not requested:
                self._send(400, {"error": "model is required"})
                return None
            resolved = registry.get(requested)
            if resolved is None:
                try:
                    resolved = registry.get(_normalise_model_name(requested))
                except ValueError:
                    resolved = None
            if resolved is None:
                self._send(404, {"error": f"model not found in SIFO registry: {requested}"})
            return resolved

        def _serve_web_search(self) -> None:
            params = parse_qs(urlsplit(self.path).query)
            query = (params.get("q") or [""])[0].strip()
            search_type = (params.get("type") or ["web"])[0].strip().lower()
            if not query:
                self._send(400, {"error": "A search query is required."})
                return
            if len(query) > 240:
                self._send(400, {"error": "Search queries must be 240 characters or fewer."})
                return
            if search_type not in {"web", "news"}:
                self._send(400, {"error": "Search type must be web or news."})
                return
            try:
                results = _search_duckduckgo(query, search_type)
            except (HTTPError, URLError, TimeoutError, OSError, UnicodeError):
                self._send(502, {
                    "error": "DuckDuckGo could not be reached. Check this machine’s internet connection and retry."
                })
                return
            self._send(200, {
                "query": query,
                "type": search_type,
                "provider": "DuckDuckGo",
                "results": results,
            })

        def do_GET(self) -> None:
            if self.path == "/":
                body = WEB_CHAT_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/version":
                self._send(200, {"version": "0.1.0-sifo-native"})
            elif self.path in {"/api/tags", "/api/ps"}:
                unique = {entry[1]["name"]: entry[1] for entry in registry.values()}
                self._send(200, {"models": list(unique.values())})
            elif urlsplit(self.path).path == "/api/web-search":
                self._serve_web_search()
            elif urlsplit(self.path).path == "/api/status":
                query = parse_qs(urlsplit(self.path).query)
                request_id = (query.get("request_id") or [None])[0]
                if request_id:
                    with request_lock:
                        state = dict(request_states.get(request_id) or {})
                    state.pop("started_monotonic", None)
                    self._send(200, {"request_id": request_id, "known": bool(state), **state})
                else:
                    with request_lock:
                        active = sum(1 for state in request_states.values() if state.get("active"))
                    self._send(200, {"ready": True, "active_requests": active,
                                     "backend": str(runtime.get("backend") or "Native"),
                                     "device": str(runtime.get("device") or "Local device"),
                                     "model": str(runtime.get("model") or "OLMo 3 1B")})
            else:
                self._send(404, {"error": "endpoint not found"})

        def do_POST(self) -> None:
            try:
                payload = self._read()
                if self.path == "/api/cancel":
                    request_id = payload.get("request_id")
                    if not isinstance(request_id, str) or not request_id:
                        raise ValueError("request_id is required")
                    with request_lock:
                        cancel_event = request_events.get(request_id)
                        state = request_states.get(request_id)
                        active = bool(state and state.get("active"))
                    if cancel_event is not None and active:
                        cancel_event.set()
                        _set_state(request_id, phase="cancelling", detail="Stop requested; waiting for the next safe stopping point")
                    self._send(200, {"request_id": request_id, "cancelled": bool(cancel_event is not None and active)})
                    return
                if self.path == "/api/show":
                    resolved = self._resolve(payload.get("model"))
                    if resolved is None:
                        return
                    model_id, public = resolved
                    self._send(200, {
                        "license": "",
                        "modelfile": f"FROM {public['name']}",
                        "parameters": "",
                        "template": "",
                        "details": public["details"],
                        "model_info": {"general.architecture": public["details"]["family"]},
                        "capabilities": ["completion"],
                        "sifo": {"model_id": model_id, "runtime": "native"},
                    })
                    return
                if self.path not in {"/api/chat", "/api/generate"}:
                    self._send(404, {"error": "endpoint not found"})
                    return
                resolved = self._resolve(payload.get("model"))
                if resolved is None:
                    return
                model_id, public = resolved
                if self.path == "/api/chat":
                    messages = payload.get("messages")
                    if not isinstance(messages, list) or not messages:
                        raise ValueError("messages must be a non-empty array")
                    normalised = []
                    for item in messages:
                        if not isinstance(item, dict):
                            raise ValueError("each message must be an object")
                        role, text = item.get("role"), item.get("content")
                        if role not in {"system", "user", "assistant"} or not isinstance(text, str):
                            raise ValueError("only system/user/assistant text messages are supported")
                        if item.get("images") or item.get("tool_calls"):
                            raise ValueError("this native executor currently accepts text messages only")
                        normalised.append({"role": role, "content": text})
                else:
                    prompt = payload.get("prompt")
                    if not isinstance(prompt, str) or not prompt:
                        raise ValueError("prompt must be a non-empty string")
                    normalised = []
                    if payload.get("system"):
                        normalised.append({"role": "system", "content": str(payload["system"])})
                    normalised.append({"role": "user", "content": prompt})
                options = payload.get("options") or {}
                if not isinstance(options, dict):
                    raise ValueError("options must be an object")
                options = dict(options)
                options["_sifo_api_mode"] = "generate" if self.path == "/api/generate" else "chat"
                request_id = payload.get("request_id") or uuid.uuid4().hex
                if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
                    raise ValueError("request_id must be a non-empty string of at most 128 characters")
                cancel_event = threading.Event()
                started = time.monotonic()
                state = {
                    "active": True, "phase": "starting", "detail": "Preparing inference",
                    "prompt_tokens": 0, "processed_prompt_tokens": 0, "generated_tokens": 0,
                    "backend": str(runtime.get("backend") or "Native"),
                    "device": str(runtime.get("device") or "Local device"),
                    "model": str(runtime.get("model") or "OLMo 3 1B"),
                    "started_monotonic": started, "elapsed_seconds": 0.0, "cancelled": False,
                }
                with request_lock:
                    if request_id in request_states and request_states[request_id].get("active"):
                        raise ValueError("request_id is already active")
                    request_states[request_id] = state
                    request_events[request_id] = cancel_event
                    if len(request_states) > 64:
                        for old_id, old_state in list(request_states.items()):
                            if not old_state.get("active") and old_id != request_id:
                                request_states.pop(old_id, None)
                                request_events.pop(old_id, None)
                                if len(request_states) <= 48:
                                    break

                def progress(update: Mapping[str, Any]) -> None:
                    if not isinstance(update, Mapping):
                        return
                    safe = {key: update[key] for key in (
                        "phase", "detail", "prompt_tokens", "processed_prompt_tokens", "generated_tokens"
                    ) if key in update}
                    _set_state(request_id, **safe)

                if getattr(executor, "supports_sifo_control", False):
                    options["_sifo_cancel_event"] = cancel_event
                    options["_sifo_progress_callback"] = progress
                try:
                    result = executor(model_id, normalised, options)
                    chunks = (result,) if isinstance(result, str) else result
                    if payload.get("stream", True):
                        self.send_response(200)
                        self.send_header("Content-Type", "application/x-ndjson")
                        self.send_header("Transfer-Encoding", "chunked")
                        self.send_header("Connection", "close")
                        self.end_headers()
                        for chunk in chunks:
                            if not isinstance(chunk, str):
                                raise NativeBridgeError("native executor yielded a non-text chunk")
                            if not chunk:
                                continue
                            if self.path == "/api/generate":
                                item = {"model": public["name"], "created_at": public["modified_at"],
                                        "response": chunk, "done": False}
                            else:
                                item = {"model": public["name"], "created_at": public["modified_at"],
                                        "message": {"role": "assistant", "content": chunk}, "done": False}
                            self._write_chunk(_json_bytes(item) + b"\n")
                        _set_state(request_id, phase="cancelled" if cancel_event.is_set() else "complete",
                                   detail="Generation stopped" if cancel_event.is_set() else "Response complete",
                                   cancelled=cancel_event.is_set())
                        final = {"model": public["name"], "created_at": public["modified_at"],
                                 "done": True, "cancelled": cancel_event.is_set(),
                                 "total_duration": int((time.monotonic()-started)*1e9)}
                        self._write_chunk(_json_bytes(final) + b"\n")
                        self.wfile.write(b"0\r\n\r\n")
                        self.wfile.flush()
                    else:
                        text = "".join(chunks)
                        if self.path == "/api/generate":
                            output = {"model": public["name"], "created_at": public["modified_at"],
                                      "response": text, "done": True,
                                      "cancelled": cancel_event.is_set(),
                                      "total_duration": int((time.monotonic()-started)*1e9)}
                        else:
                            output = {"model": public["name"], "created_at": public["modified_at"],
                                      "message": {"role": "assistant", "content": text}, "done": True,
                                      "cancelled": cancel_event.is_set(),
                                      "total_duration": int((time.monotonic()-started)*1e9)}
                        self._send(200, output)
                finally:
                    _set_state(request_id, active=False,
                               phase="cancelled" if cancel_event.is_set() else "complete",
                               detail="Generation stopped" if cancel_event.is_set() else "Ready",
                               cancelled=cancel_event.is_set())
                    with request_lock:
                        request_events.pop(request_id, None)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send(400, {"error": str(exc)})
            except Exception as exc:
                try:
                    self._send(500, {"error": f"SIFO native inference failed: {exc}"})
                except OSError:
                    pass

        def _write_chunk(self, payload: bytes) -> None:
            self.wfile.write(f"{len(payload):X}\r\n".encode("ascii"))
            self.wfile.write(payload + b"\r\n")
            self.wfile.flush()

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server
