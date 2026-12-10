"""Ollama public-API compatibility shim backed by a local llama-server.

This is not the Ollama daemon or its internal runner protocol. It lets the
Ollama CLI target an isolated SIFO endpoint through OLLAMA_HOST.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class OllamaCompatError(RuntimeError):
    """Raised when the SIFO Ollama-compatible API cannot serve a request."""


def _json_bytes(value: dict) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


def _ollama_options(options: dict) -> dict:
    mapping = {
        "temperature": "temperature",
        "top_p": "top_p",
        "top_k": "top_k",
        "seed": "seed",
        "num_predict": "max_tokens",
        "stop": "stop",
        "repeat_penalty": "repeat_penalty",
        "presence_penalty": "presence_penalty",
        "frequency_penalty": "frequency_penalty",
    }
    return {target: options[source] for source, target in mapping.items() if source in options}


def _response_format(value):
    if value == "json":
        return {"type": "json_object"}
    if isinstance(value, dict):
        return {
            "type": "json_schema",
            "json_schema": {"name": "sifo_response", "schema": value, "strict": True},
        }
    return None


def create_ollama_compat_server(
    host: str,
    port: int,
    *,
    upstream_url: str,
    model_name: str,
    model_size: int,
    model_digest: str,
    quantization: str = "Q4_K_M",
):
    upstream = upstream_url.rstrip("/")
    created = datetime.now(timezone.utc).isoformat()
    tagged_model_name = model_name if ":" in model_name else f"{model_name}:latest"
    accepted_model_names = {model_name, tagged_model_name}
    details = {
        "format": "gguf",
        "family": "olmo",
        "families": ["olmo"],
        "parameter_size": "1B",
        "quantization_level": quantization,
    }

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            return

        def _send_json(self, status: int, payload: dict):
            body = _json_bytes(payload)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 16 * 1024 * 1024:
                raise ValueError("request body exceeds 16 MiB")
            value = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(value, dict):
                raise ValueError("request body must be a JSON object")
            return value

        def _check_model(self, payload: dict):
            requested = payload.get("model")
            if requested and requested not in accepted_model_names:
                self._send_json(404, {"error": f"model not found: {requested}"})
                return False
            return True

        def do_GET(self):
            if self.path == "/":
                body = b"Ollama is running (SIFO compatibility mode)"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/api/version":
                self._send_json(200, {"version": "0.5.0-sifo"})
                return
            model = {
                "name": tagged_model_name,
                "model": tagged_model_name,
                "modified_at": created,
                "size": model_size,
                "digest": f"sha256:{model_digest}",
                "details": details,
            }
            if self.path == "/api/tags":
                self._send_json(200, {"models": [model]})
            elif self.path == "/api/ps":
                self._send_json(200, {"models": [model]})
            else:
                self._send_json(404, {"error": "endpoint not found"})

        def do_POST(self):
            try:
                payload = self._read_json()
                if self.path == "/api/show":
                    if not self._check_model(payload):
                        return
                    self._send_json(200, {
                        "license": "",
                        "modelfile": f"FROM {tagged_model_name}",
                        "parameters": "",
                        "template": "",
                        "details": details,
                        "model_info": {
                            "general.architecture": "olmo3",
                            "general.parameter_count": 1_000_000_000,
                        },
                        "capabilities": ["completion"],
                    })
                    return
                if self.path == "/api/stop":
                    self._send_json(200, {"status": "success"})
                    return
                if self.path not in {"/api/chat", "/api/generate"}:
                    self._send_json(404, {"error": "endpoint not found"})
                    return
                if not self._check_model(payload):
                    return
                messages = payload.get("messages")
                if self.path == "/api/generate":
                    prompt = payload.get("prompt", "")
                    if not isinstance(prompt, str):
                        raise ValueError("prompt must be a string")
                    messages = []
                    if payload.get("system"):
                        messages.append({"role": "system", "content": payload["system"]})
                    messages.append({"role": "user", "content": prompt})
                if not isinstance(messages, list) or not messages:
                    raise ValueError("messages must be a non-empty array")
                for message in messages:
                    if not isinstance(message, dict) or not isinstance(message.get("content", ""), str):
                        raise ValueError("only text chat messages are supported by this OLMo model")
                    if message.get("images"):
                        raise ValueError("this OLMo 3 checkpoint is text-only")
                options = payload.get("options") or {}
                if not isinstance(options, dict):
                    raise ValueError("options must be an object")
                body = {
                    "model": model_name,
                    "messages": messages,
                    "stream": bool(payload.get("stream", True)),
                    **_ollama_options(options),
                }
                response_format = _response_format(payload.get("format"))
                if response_format:
                    body["response_format"] = response_format
                if "tools" in payload:
                    body["tools"] = payload["tools"]
                self._proxy_chat(body, payload)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send_json(400, {"error": str(exc)})
            except (OSError, URLError, HTTPError, KeyError) as exc:
                self._send_json(502, {"error": f"SIFO inference upstream unavailable: {exc}"})

        def _proxy_chat(self, body: dict, original: dict):
            request = Request(
                upstream + "/v1/chat/completions",
                data=_json_bytes(body),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            started = time.monotonic()
            with urlopen(request, timeout=600) as response:
                if not body["stream"]:
                    result = json.loads(response.read().decode("utf-8"))
                    choice = result["choices"][0]
                    content = choice.get("message", {}).get("content") or ""
                    usage = result.get("usage", {})
                    if self.path == "/api/generate":
                        output = {
                            "model": model_name, "created_at": created,
                            "response": content, "done": True,
                            "done_reason": choice.get("finish_reason"),
                            "prompt_eval_count": usage.get("prompt_tokens", 0),
                            "eval_count": usage.get("completion_tokens", 0),
                            "total_duration": int((time.monotonic() - started) * 1e9),
                        }
                    else:
                        output = {
                            "model": model_name, "created_at": created,
                            "message": {"role": "assistant", "content": content},
                            "done": True, "done_reason": choice.get("finish_reason"),
                            "prompt_eval_count": usage.get("prompt_tokens", 0),
                            "eval_count": usage.get("completion_tokens", 0),
                            "total_duration": int((time.monotonic() - started) * 1e9),
                        }
                    self._send_json(200, output)
                    return

                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Connection", "close")
                self.end_headers()
                last_reason = "stop"
                for raw_line in response:
                    line = raw_line.decode("utf-8").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    event = json.loads(data)
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    delta = choice.get("delta", {}).get("content") or ""
                    if delta:
                        if self.path == "/api/generate":
                            item = {"model": model_name, "created_at": created,
                                    "response": delta, "done": False}
                        else:
                            item = {"model": model_name, "created_at": created,
                                    "message": {"role": "assistant", "content": delta},
                                    "done": False}
                        self._write_chunk(_json_bytes(item) + b"\n")
                    if choice.get("finish_reason"):
                        last_reason = choice["finish_reason"]
                final = {
                    "model": model_name, "created_at": created, "done": True,
                    "done_reason": last_reason,
                    "total_duration": int((time.monotonic() - started) * 1e9),
                }
                self._write_chunk(_json_bytes(final) + b"\n")
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()

        def _write_chunk(self, payload: bytes):
            self.wfile.write(f"{len(payload):X}\r\n".encode("ascii"))
            self.wfile.write(payload + b"\r\n")
            self.wfile.flush()

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def serve_ollama_compat(
    host: str,
    port: int,
    *,
    upstream_url: str,
    model_name: str,
    model_size: int,
    model_digest: str,
    quantization: str = "Q4_K_M",
) -> None:
    server = create_ollama_compat_server(
        host, port, upstream_url=upstream_url, model_name=model_name,
        model_size=model_size, model_digest=model_digest,
        quantization=quantization,
    )
    try:
        print(f"Ollama-compatible SIFO endpoint: http://{host}:{port}", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
