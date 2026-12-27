from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

from sifo.runtime.ollama_native_bridge import create_native_ollama_server


def _request(url: str, payload: dict | None = None):
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=3) as response:
        raw = response.read()
        return response.status, response.headers.get("Content-Type", ""), raw


def test_native_bridge_lists_only_registered_sifo_models():
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"olmo3-stage4": {"name": "sifo/olmo3:stage4", "family": "olmo3"}},
        executor=lambda model, messages, options: "native answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(f"http://{host}:{port}/api/tags")
        assert status == 200
        models = json.loads(raw)["models"]
        assert [item["name"] for item in models] == ["sifo/olmo3:stage4"]
        assert models[0]["details"]["format"] == "sifo"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_bridge_calls_injected_executor_and_returns_ollama_chat_shape():
    calls = []

    def executor(model, messages, options):
        calls.append((model, messages, options))
        return "SIFO native response"

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"olmo3-stage4": {"name": "sifo/olmo3:stage4"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(f"http://{host}:{port}/api/chat", {
            "model": "sifo/olmo3:stage4",
            "messages": [{"role": "user", "content": "hello"}],
            "options": {"temperature": 0.2},
            "stream": False,
        })
        assert status == 200
        result = json.loads(raw)
        assert result["message"]["content"] == "SIFO native response"
        assert calls == [(
            "olmo3-stage4",
            [{"role": "user", "content": "hello"}],
            {"temperature": 0.2, "_sifo_api_mode": "chat"},
        )]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_bridge_does_not_fallback_for_unknown_model():
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"known": {"name": "sifo/known"}},
        executor=lambda model, messages, options: "must not run",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        request = urllib.request.Request(
            f"http://{host}:{port}/api/chat",
            data=json.dumps({
                "model": "not-installed",
                "messages": [{"role": "user", "content": "hello"}],
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(request, timeout=3)
            raise AssertionError("unknown model unexpectedly succeeded")
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
            assert "not found in SIFO registry" in exc.read().decode()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_bridge_streams_valid_ndjson_with_terminal_chunk():
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "streamed answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, content_type, raw = _request(
            f"http://{host}:{port}/api/chat",
            {"model": "sifo/fixture", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert status == 200
        assert content_type.startswith("application/x-ndjson")
        lines = [json.loads(line) for line in raw.decode().splitlines()]
        assert len(lines) == 2
        assert lines[0]["message"]["content"] == "streamed answer"
        assert lines[0]["done"] is False
        assert lines[1]["done"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

def test_native_bridge_serves_sifo_web_chat_at_root():
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"olmo3-stage4": {"name": "sifo/olmo3:stage4"}},
        executor=lambda model, messages, options: "native answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, content_type, raw = _request(f"http://{host}:{port}/")
        page = raw.decode("utf-8")
        assert status == 200
        assert content_type.startswith("text/html")
        assert "SIFO Assistant" in page
        assert 'fetch("/api/chat"' in page
        assert "No Ollama daemon" in page
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
