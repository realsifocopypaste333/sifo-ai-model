from __future__ import annotations

import http.client
import json
import pytest
import threading
import time
import urllib.error
import urllib.request
from types import SimpleNamespace

from sifo.runtime.ollama_native_bridge import (
    _compact_orchestration_guidance,
    _has_markdown_table,
    _person_answer_needs_retry,
    _verify_answer_format,
    _wikipedia_biography_fallback,
    create_native_ollama_server,
)


def _request(url: str, payload: dict | None = None, extra_headers: dict | None = None):
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=3) as response:
        raw = response.read()
        return response.status, response.headers.get("Content-Type", ""), raw


def test_person_answer_quality_gate_catches_apology_only_responses():
    assert _person_answer_needs_retry("I'm sorry")
    assert _person_answer_needs_retry(
        "I'm sorry, but here's a long answer that still starts with an unnecessary refusal. "
        "This sentence deliberately continues so the apology detector must reject it regardless "
        "of the total word count and trigger one controlled biography retry."
    )
    assert _person_answer_needs_retry("I cannot help with that request.")
    assert _person_answer_needs_retry("Jake Zyrus is a Filipino singer.", brief=False) is True
    assert _person_answer_needs_retry(
        "Jake Zyrus is a Filipino singer who first became known internationally as Charice Pempengco. "
        "He appeared on Glee as Sunshine Corazon and released several albums. "
        "He also served as a judge on The X Factor Philippines and later continued making music.",
        brief=False,
    ) is False
    assert _person_answer_needs_retry(
        "Jake Zyrus is a Filipino singer who first became known as Charice Pempengco.",
        brief=True,
    ) is False


def test_wikipro_retry_requires_title_facts_table_and_ordered_sections():
    plain_biography = (
        "Jake Zyrus is a Filipino singer and television personality. "
        "The artist became known internationally through television performances. "
        "The career includes music and television appearances, with later work across "
        "several entertainment formats and public performances."
    )
    assert _person_answer_needs_retry(plain_biography, require_wikipro=True)

    formatted_biography = (
        "# Jake Zyrus\n\n"
        "Jake Zyrus is a Filipino singer and television personality known internationally "
        "through music and television appearances. The supplied references also identify "
        "the public work used to describe this profile.\n\n"
        "| Field | Details |\n|---|---|\n| Occupation | Singer and television personality |\n\n"
        '<nav align="right">\n'
        "| Contents | Sections |\n|---|---|\n"
        "| [Background](#background-and-early-life) | [Career](#career) |\n"
        "| [Work](#major-work-and-contributions) | [Legacy](#influence-and-legacy) |\n"
        "| [Sources](#sources-and-limitations) | — |\n"
        "</nav>\n\n"
        "## Background and early life\nRelevant supported background from the supplied references.\n\n"
        "## Career\nRelevant supported career, appearances, and documented professional activity.\n\n"
        "## Major work and contributions\nRelevant supported work and contributions associated with the public career.\n\n"
        "## Influence and legacy\nRelevant supported influence, with limits clearly separated from established facts.\n\n"
        "## Sources and limitations\nThe supplied references are listed here; unavailable facts are not inferred."
    )
    assert _has_markdown_table(formatted_biography.splitlines())
    assert not _person_answer_needs_retry(formatted_biography, require_wikipro=True)


def test_wikipro_format_audit_reports_table_and_section_gaps():
    answer = (
        "# Example Person\n\n"
        "A sufficiently substantial biography with enough words to trigger the WikiPro "
        "format audit and verify the profile layout requirements for a reference article.\n\n"
        "## Background\nMore background.\n\n"
        "## Career\nCareer details.\n\n"
        "## Legacy\nInfluence details."
    )
    result = _verify_answer_format(answer, {
        "intent": "person",
        "format_profile": "wikipro",
        "variation": {"depth": "balanced"},
    })
    assert result["status"] == "review_required"
    assert "missing_wikipro_facts_table" in result["warnings"]
    assert result["checks"]["wikipro_facts_table_present_when_required"] is False


def test_wikipedia_biography_fallback_requires_a_retrieved_wikipedia_extract_and_cites_it():
    source = {
        "title": "Jake Zyrus",
        "content": (
            "Jake Zyrus, formerly known professionally as Charice Pempengco, is a Filipino singer "
            "and television personality. He gained international recognition after performances "
            "on The Ellen DeGeneres Show and The Oprah Winfrey Show. He later appeared in Glee "
            "as Sunshine Corazon and served as a judge on The X Factor Philippines."
        ),
        "metadata": {
            "domain": "en.wikipedia.org",
            "evidence_level": "bounded_page_extract",
            "source_url": "https://en.wikipedia.org/wiki/Jake_Zyrus",
        },
    }
    answer = _wikipedia_biography_fallback(
        [source], "Who is Charice Papengco?"
    )
    assert answer.startswith("# Jake Zyrus")
    assert "Charice Pempengco" in answer
    assert "| Field | Details |" in answer
    assert "## Career" in answer
    assert "## Sources and limitations" in answer
    assert "<nav align=\"right\">" in answer
    assert "[Jake Zyrus](https://en.wikipedia.org/wiki/Jake_Zyrus)" in answer
    assert _wikipedia_biography_fallback([{
        **source,
        "metadata": {**source["metadata"], "evidence_level": "other"},
    }]) == ""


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


def test_native_bridge_retries_apology_only_person_answer_for_non_streaming(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    monkeypatch.setenv("SIFO_WIKIPRO_AUTO_RETRY", "1")

    monkeypatch.setattr(
        bridge, "_search_wikipedia_api",
        lambda query, language: [{
            "title": "Jake Zyrus",
            "url": "https://en.wikipedia.org/wiki/Jake_Zyrus",
            "domain": "en.wikipedia.org",
            "source": "English Wikipedia",
            "snippet": (
                "Jake Zyrus, formerly known professionally as Charice Pempengco, "
                "is a Filipino singer and television personality."
            ),
            "date": "",
        }],
    )
    monkeypatch.setattr(bridge, "_search_duckduckgo", lambda query, search_type: [])
    monkeypatch.setattr(
        bridge, "_fetch_public_web_page",
        lambda url, **kwargs: {
            "title": "Jake Zyrus",
            "url": url,
            "domain": "en.wikipedia.org",
            "content": (
                "Jake Zyrus, formerly known professionally as Charice Pempengco, is a Filipino "
                "singer and television personality. He gained international recognition after "
                "performances on The Ellen DeGeneres Show and The Oprah Winfrey Show. He later "
                "appeared in Glee as Sunshine Corazon and served as a judge on The X Factor Philippines."
            ),
            "retrieved_at": "2026-12-29T00:00:00+00:00",
        },
    )

    calls = []

    def executor(model, messages, options):
        calls.append(messages[0]["content"])
        if len(calls) == 1:
            callback = options.get("_sifo_token_callback")
            if callable(callback):
                callback("I'm sorry")
            return "I'm sorry"
        assert "MANDATORY WIKIPRO FORMAT RECOVERY" in messages[0]["content"]
        answer = (
            "# Jake Zyrus\n\nJake Zyrus, formerly known professionally as Charice Pempengco, "
            "is a Filipino singer and television personality known internationally through music "
            "and television appearances. The retrieved page also records television roles and a "
            "judging appearance.\n\n"
            "| Field | Details |\n|---|---|\n"
            "| Former professional name | Charice Pempengco |\n"
            "| Occupation | Filipino singer and television personality |\n\n"
            '<nav align="right">\n'
            "| Contents | Sections |\n|---|---|\n"
            "| [Background](#background-and-early-life) | [Career](#career) |\n"
            "| [Work](#major-work-and-contributions) | [Legacy](#influence-and-legacy) |\n"
            "| [Sources](#sources-and-limitations) | — |\n"
            "</nav>\n\n"
            "## Background and early life\n"
            "The retrieved reference connects the queried former professional name with Jake Zyrus.\n\n"
            "## Career\n"
            "The artist gained international recognition through television performances and later appeared "
            "in Glee as Sunshine Corazon.\n\n"
            "## Major work and contributions\n"
            "The source also records a judging role on The X Factor Philippines.\n\n"
            "## Influence and legacy\n"
            "These appearances are part of the public career documented in the supplied reference.\n\n"
            "## Sources and limitations\n"
            "The supplied Wikipedia extract is limited to the statements summarised above."
        )
        callback = options.get("_sifo_token_callback")
        if callable(callback):
            callback(answer)
        return answer

    executor.supports_sifo_control = True
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(
            f"http://{host}:{port}/api/chat",
            {
                "request_id": "bio-retry-001",
                "model": "sifo/fixture",
                "messages": [{"role": "user", "content": "Who is Charice Papengco?"}],
                "memory_enabled": False,
                "auto_web_search": True,
                "stream": False,
                "options": {"num_predict": 768},
            },
        )
        result = json.loads(raw.decode())
        streamed = result["message"]["content"]
        assert status == 200
        assert len(calls) == 2
        assert "I'm sorry" not in streamed
        assert streamed.startswith("# Jake Zyrus")
        assert result["done"] is True
        assert result["sifo"]["coordinator"]["evidence_status"] == "web_page_extracts_available"
        assert result["sifo"]["coordinator"]["biography_recovery"]["attempted"] is True
        assert result["sifo"]["coordinator"]["biography_recovery"]["succeeded"] is True
        assert result["sifo"]["answer_format_verification"]["format_profile"] == "wikipro"
        assert result["sifo"]["answer_format_verification"]["checks"]["wikipro_facts_table_present_when_required"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_wikipro_streaming_emits_tokens_without_waiting_for_format_retry(monkeypatch, tmp_path):
    import sifo.runtime.ollama_native_bridge as bridge

    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    monkeypatch.setattr(bridge, "_plan_requires_wikipro", lambda plan: True)

    emitted = threading.Event()
    release = threading.Event()
    calls = []

    def executor(model, messages, options):
        calls.append(messages)
        callback = options.get("_sifo_token_callback")
        assert callable(callback)
        callback("first token")
        emitted.set()
        assert release.wait(timeout=3)
        callback(" and remainder")
        return "first token and remainder"

    executor.supports_sifo_control = True
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    connection = None
    try:
        host, port = server.server_address
        connection = http.client.HTTPConnection(host, port, timeout=3)
        payload = json.dumps({
            "model": "sifo/fixture",
            "messages": [{"role": "user", "content": "Who is this person?"}],
            "memory_enabled": False,
            "auto_web_search": False,
            "stream": True,
        })
        connection.request("POST", "/api/chat", body=payload,
                           headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        assert response.status == 200
        assert emitted.wait(timeout=1)
        first = json.loads(response.readline().decode("utf-8"))
        assert first["message"]["content"] == "first token"
        assert len(calls) == 1
        release.set()
        remaining = []
        while True:
            line = response.readline()
            if not line:
                break
            remaining.append(json.loads(line.decode("utf-8")))
        assert any(item.get("done") is True for item in remaining)
    finally:
        release.set()
        if connection is not None:
            connection.close()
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
        assert len(calls) == 1
        model, messages, options = calls[0]
        assert model == "olmo3-stage4"
        assert messages[-1]["role"] == "user"
        assert messages[-1]["content"].startswith("hello")
        assert "Intent=" in messages[-1]["content"]
        assert messages[0]["role"] == "system"
        assert "well-spaced Markdown" in messages[0]["content"]
        assert options == {"temperature": 0.2, "_sifo_api_mode": "chat"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_bridge_forwards_conversation_id_to_native_executor(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    calls = []

    def executor(model, messages, options):
        calls.append((dict(options), [dict(message) for message in messages]))
        return "answer"

    executor.supports_sifo_control = True
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}/api/chat"
        session_id = "browser-chat-session-123"
        status, _, _ = _request(base, {
            "model": "sifo/fixture",
            "conversation_id": session_id,
            "messages": [{"role": "user", "content": "Explain how SQLite stores a transaction."}],
            "memory_enabled": False,
            "auto_web_search": False,
            "stream": False,
        })
        assert status == 200
        first_turn_calls = len(calls)
        assert any(
            options.get("_sifo_session_id") == session_id
            and any(message.get("role") == "user" for message in messages)
            for options, messages in calls
        )

        status, _, _ = _request(base, {
            "model": "sifo/fixture",
            "conversation_id": session_id,
            "messages": [
                {"role": "user", "content": "Explain how SQLite stores a transaction."},
                {"role": "assistant", "content": "answer"},
                {"role": "user", "content": "How does its write-ahead log help?"},
            ],
            "memory_enabled": False,
            "auto_web_search": False,
            "stream": False,
        })
        assert status == 200

        # The orchestration pipeline may invoke the native executor for internal
        # substeps. Assert the observable session/history contract, not an
        # implementation-specific exact executor call count.
        second_turn_calls = calls[first_turn_calls:]
        matching_calls = []
        for options, messages in second_turn_calls:
            if options.get("_sifo_session_id") != session_id:
                continue
            user_messages = [
                message for message in messages if message.get("role") == "user"
            ]
            if (
                len(user_messages) == 2
                and user_messages[0].get("content", "").startswith(
                    "Explain how SQLite stores a transaction."
                )
                and user_messages[1].get("content", "").startswith(
                    "How does its write-ahead log help?"
                )
            ):
                matching_calls.append((options, messages))
        assert matching_calls, (
            "the second turn must reach the native executor with the same session ID "
            "and both user turns in order"
        )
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


def test_native_bridge_streams_heartbeat_while_inference_is_running(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    monkeypatch.setattr(bridge, "_STREAM_HEARTBEAT_INTERVAL_SECONDS", 0.02)
    inference_started = threading.Event()
    release_inference = threading.Event()

    def slow_executor(model, messages, options):
        inference_started.set()
        release_inference.wait(timeout=10)
        return "native answer"

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=slow_executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        request = urllib.request.Request(
            f"http://{host}:{port}/api/chat",
            data=json.dumps({
                "model": "sifo/fixture",
                "messages": [{"role": "user", "content": "hello"}],
                "stream": True,
                "auto_web_search": False,
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=12) as response:
            assert response.status == 200
            assert inference_started.wait(timeout=5)
            heartbeat = json.loads(response.readline().decode("utf-8"))
            assert heartbeat["done"] is False
            assert heartbeat["sifo"]["heartbeat"] is True
            release_inference.set()
            remaining = [json.loads(line.decode("utf-8")) for line in response if line.strip()]
        assert any(item.get("message", {}).get("content") == "native answer" for item in remaining)
        assert any(item.get("done") is True for item in remaining)
    finally:
        release_inference.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)





def test_native_bridge_forwards_token_fragments_before_inference_finishes():
    inference_started = threading.Event()
    release_inference = threading.Event()

    def streaming_executor(model, messages, options):
        options["_sifo_token_callback"]("token ")
        inference_started.set()
        release_inference.wait(timeout=2)
        options["_sifo_token_callback"]("stream")
        return "token stream"

    streaming_executor.supports_sifo_control = True
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=streaming_executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        request = urllib.request.Request(
            f"http://{host}:{port}/api/chat",
            data=json.dumps({
                "model": "sifo/fixture",
                "messages": [{"role": "user", "content": "hello"}],
                "stream": True,
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            assert inference_started.wait(timeout=1)
            first = json.loads(response.readline().decode("utf-8"))
            assert first["message"]["content"] == "token "
            release_inference.set()
            remaining = [
                json.loads(line.decode("utf-8"))
                for line in response if line.strip()
            ]
        content = [
            item["message"]["content"] for item in remaining
            if isinstance(item.get("message"), dict)
        ]
        assert content == ["stream"]
        assert any(item.get("done") is True for item in remaining)
    finally:
        release_inference.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)




def test_native_bridge_publishes_planning_status_before_coordinator_finishes(monkeypatch, tmp_path):
    import sifo.orchestration.coordinator as coordinator_module

    coordinator_entered = threading.Event()
    release_coordinator = threading.Event()
    executor_called = threading.Event()

    class BlockingCoordinator:
        def __init__(self, *args, **kwargs):
            pass

        def coordinate(self, *args, **kwargs):
            coordinator_entered.set()
            if not release_coordinator.wait(timeout=5):
                raise RuntimeError("test coordinator wait timed out")
            route = {
                "route_id": "planning-status-route",
                "scenario_id": "planning-status-scenario",
                "workflow_blueprint": [],
                "intent": "factual",
                "label": "Factual answer",
                "confidence": 1.0,
                "follow_up": False,
                "variation": {},
                "combination_space": 1,
            }
            metadata = {
                "evidence_status": "not_assessed",
                "decision": "test",
                "decision_reason": "test",
                "local_source_count": 0,
                "web_search_planned": False,
                "web_search_attempted": False,
                "web_source_count": 0,
                "evidence_coverage": 0.0,
                "plan_steps": [],
            }
            return {
                "route": route,
                "metadata": metadata,
                "local_sources": [],
                "web_sources": [],
                "sources": [],
            }

    monkeypatch.setenv("SIFO_HOME", str(tmp_path))
    monkeypatch.setattr(coordinator_module, "SIFOCoordinator", BlockingCoordinator)

    def executor(model, messages, options):
        executor_called.set()
        return "native answer"

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    request_result = []
    request_error = []

    def post_chat():
        host, port = server.server_address
        request = urllib.request.Request(
            f"http://{host}:{port}/api/chat",
            data=json.dumps({
                "request_id": "planning-status-visible",
                "model": "sifo/fixture",
                "messages": [{"role": "user", "content": "hello"}],
                "stream": True,
                "memory_enabled": False,
                "auto_web_search": False,
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                request_result.append((response.status, response.read()))
        except Exception as exc:
            request_error.append(exc)

    request_thread = threading.Thread(target=post_chat, daemon=True)
    request_thread.start()
    try:
        assert coordinator_entered.wait(timeout=3), "coordinator was not reached"
        host, port = server.server_address
        status_url = f"http://{host}:{port}/api/status?request_id=planning-status-visible"
        status, _, raw = _request(status_url)
        snapshot = json.loads(raw)
        assert status == 200
        assert snapshot["known"] is True
        assert snapshot["active"] is True
        assert snapshot["phase"] == "planning"
        assert "answer route" in snapshot["detail"].lower()

        time.sleep(0.25)
        status, _, raw = _request(status_url)
        later_snapshot = json.loads(raw)
        assert status == 200
        assert later_snapshot["elapsed_seconds"] >= snapshot["elapsed_seconds"]

        release_coordinator.set()
        request_thread.join(timeout=5)
        assert not request_thread.is_alive(), "chat request did not finish after coordinator release"
        assert not request_error, request_error
        assert request_result and request_result[0][0] == 200
        frames = [
            json.loads(line)
            for line in request_result[0][1].decode("utf-8").splitlines()
            if line
        ]
        assert any(item.get("done") is True for item in frames)
        assert executor_called.is_set()

        status, _, raw = _request(status_url)
        final = json.loads(raw)
        assert final["known"] is True
        assert final["active"] is False
        assert final["phase"] == "complete"
    finally:
        release_coordinator.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        request_thread.join(timeout=2)


def test_native_bridge_marks_failed_inference_as_error_in_status():
    request_id = "failed-inference-001"

    def failing_executor(model, messages, options):
        raise RuntimeError("corrupt zstd tensor model.layers.0.weight[3]")

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=failing_executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(
            f"http://{host}:{port}/api/chat",
            {
                "request_id": request_id,
                "model": "sifo/fixture",
                "messages": [{"role": "user", "content": "hello"}],
                "stream": True,
            },
        )
        assert status == 200
        frames = [json.loads(line) for line in raw.decode().splitlines() if line]
        assert frames[-1]["done"] is True
        assert "corrupt zstd tensor" in frames[-1]["error"]

        status, _, raw = _request(
            f"http://{host}:{port}/api/status?request_id={request_id}"
        )
        snapshot = json.loads(raw)
        assert status == 200
        assert snapshot["active"] is False
        assert snapshot["phase"] == "error"
        assert "corrupt zstd tensor" in snapshot["error"]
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
        assert lines[1]["sifo"]["answer_verification"]["status"] == "not_applicable"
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


def test_native_bridge_reports_status_and_accepts_stop_request():
    started = threading.Event()
    captured = {}

    def controlled_executor(model, messages, options):
        captured.update(options)
        options["_sifo_progress_callback"]({
            "phase": "generating",
            "detail": "Menghasilkan token jawaban",
            "prompt_tokens": 5,
            "processed_prompt_tokens": 5,
            "generated_tokens": 2,
        })
        started.set()
        options["_sifo_cancel_event"].wait(timeout=3)
        return ""

    controlled_executor.supports_sifo_control = True
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=controlled_executor,
        runtime_info={"backend": "Vulkan", "device": "Test Vulkan adapter", "model": "SIFO test"},
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    request_result = []
    try:
        host, port = server.server_address
        request_id = "cancel-test-001"

        def run_chat():
            try:
                request_result.append(_request(f"http://{host}:{port}/api/chat", {
                    "request_id": request_id,
                    "model": "sifo/fixture",
                    "messages": [{"role": "user", "content": "hello"}],
                    "stream": False,
                }))
            except Exception as exc:
                request_result.append(exc)

        request_thread = threading.Thread(target=run_chat, daemon=True)
        request_thread.start()
        assert started.wait(timeout=2)

        status, _, raw = _request(f"http://{host}:{port}/api/status?request_id={request_id}")
        snapshot = json.loads(raw)
        assert status == 200
        assert snapshot["known"] is True
        assert snapshot["active"] is True
        assert snapshot["phase"] == "generating"
        assert snapshot["generated_tokens"] == 2
        assert snapshot["backend"] == "Vulkan"

        status, _, raw = _request(f"http://{host}:{port}/api/cancel", {"request_id": request_id})
        assert status == 200
        assert json.loads(raw)["cancelled"] is True
        request_thread.join(timeout=2)
        assert not request_thread.is_alive()
        assert captured["_sifo_cancel_event"].is_set()

        status, _, raw = _request(f"http://{host}:{port}/api/status?request_id={request_id}")
        final = json.loads(raw)
        assert status == 200
        assert final["active"] is False
        assert final["cancelled"] is True
        assert final["phase"] == "cancelled"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_native_web_search_is_independent_from_the_ai_executor(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    calls = []
    executor_calls = []

    def fake_search(query, search_type):
        calls.append((query, search_type))
        return [{
            "title": "OLMo 3 release notes",
            "url": "https://example.org/olmo3",
            "domain": "example.org",
            "snippet": "A test result.",
            "date": "2026-12-01",
        }]

    monkeypatch.setattr(bridge, "_search_duckduckgo", fake_search)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, content_type, raw = _request(
            f"http://{host}:{port}/api/web-search?q=OLMo+3&type=news"
        )
        payload = json.loads(raw)
        assert status == 200
        assert content_type.startswith("application/json")
        assert payload["provider"].startswith("DuckDuckGo")
        assert payload["query"] == "OLMo 3"
        assert payload["type"] == "news"
        assert payload["results"][0]["url"] == "https://example.org/olmo3"
        assert calls == [("OLMo 3", "news")]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_web_search_validates_query_and_type():
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "must not be called",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        for path, expected in (
            ("/api/web-search?type=web", "query is required"),
            ("/api/web-search?q=hello&type=images", "search type"),
        ):
            try:
                _request(f"http://{host}:{port}{path}")
                raise AssertionError("invalid search request unexpectedly succeeded")
            except urllib.error.HTTPError as exc:
                assert exc.code == 400
                assert expected in exc.read().decode().lower()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_native_web_search_api_exposes_prev_and_next_page_metadata(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    calls = []

    def fake_search(query, search_type, page=1):
        calls.append((query, search_type, page))
        return [{
            "title": f"Result {page}-{index}",
            "url": f"https://example.org/page-{page}-{index}",
            "domain": "example.org",
            "source": "Example",
            "snippet": "Paged result",
            "date": "",
        } for index in range(12)]

    monkeypatch.setattr(bridge, "_search_duckduckgo", fake_search)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "must not be called",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, content_type, raw = _request(
            f"http://{host}:{port}/api/web-search?q=SIFO&type=web&page=2"
        )
        payload = json.loads(raw)
        assert status == 200
        assert content_type.startswith("application/json")
        assert payload["page"] == 2
        assert payload["has_more"] is True
        assert len(payload["results"]) == 12
        assert payload["results"][0]["title"] == "Result 2-0"
        assert calls == [("SIFO", "web", 2)]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_source_page_preview_is_independent_from_ai_executor(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    calls = []
    executor_calls = []

    def fake_fetch(url):
        calls.append(url)
        return {
            "title": "Public source page",
            "url": "https://example.org/page",
            "domain": "example.org",
            "content": "Extracted public text.",
            "retrieved_at": "2026-12-27T00:00:00+00:00",
        }

    monkeypatch.setattr(bridge, "_fetch_public_web_page", fake_fetch)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(
            f"http://{host}:{port}/api/web-page?url=https%3A%2F%2Fexample.org%2Fpage"
        )
        payload = json.loads(raw)
        assert status == 200
        assert payload["title"] == "Public source page"
        assert payload["content"] == "Extracted public text."
        assert calls == ["https://example.org/page"]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_media_search_is_inline_and_independent_from_the_ai_executor(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    calls = []
    executor_calls = []

    def fake_search(query, media_type, page=1):
        calls.append((query, media_type, page))
        return {
            "query": query,
            "type": media_type,
            "provider": "Test YouTube provider",
            "results": [{
                "title": "Native SIFO test video",
                "url": "https://www.youtube.com/watch?v=abcde123456",
                "embed_url": "https://www.youtube-nocookie.com/embed/abcde123456?rel=0",
                "thumbnail": "https://i.ytimg.com/vi/abcde123456/hqdefault.jpg",
                "source": "YouTube",
                "domain": "youtube.com",
            }],
            "page": page,
            "has_more": True,
            "searched_at": "2026-12-27T00:00:00+00:00",
        }

    monkeypatch.setattr(bridge, "_search_media_results", fake_search)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, content_type, raw = _request(
            f"http://{host}:{port}/api/media-search?q=Ayumi&type=video&page=2"
        )
        payload = json.loads(raw)
        assert status == 200
        assert content_type.startswith("application/json")
        assert payload["type"] == "video"
        assert payload["query"] == "Ayumi"
        assert payload["page"] == 2
        assert payload["has_more"] is True
        assert payload["results"][0]["embed_url"].startswith("https://www.youtube-nocookie.com/")
        assert calls == [("Ayumi", "video", 2)]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_media_search_rejects_missing_query_and_unknown_type():
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "must not be called",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        for path, expected in (
            ("/api/media-search?type=image", "query is required"),
            ("/api/media-search?q=cat&type=website", "media type"),
        ):
            try:
                _request(f"http://{host}:{port}{path}")
                raise AssertionError("invalid media search unexpectedly succeeded")
            except urllib.error.HTTPError as exc:
                assert exc.code == 400
                assert expected in exc.read().decode().lower()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_media_gallery_serves_validated_local_images_and_7z_downloads(monkeypatch, tmp_path):
    import uuid
    import sifo.runtime.ollama_native_bridge as bridge

    asset_id = str(uuid.uuid4())
    folder = tmp_path / "media-search" / asset_id
    images = folder / "images"
    images.mkdir(parents=True)
    image_bytes = b"GIF89aSIFO-test-image"
    archive_bytes = b"7z-SIFO-test-archive"
    (images / "photo-00001.gif").write_bytes(image_bytes)
    (folder / "photos.7z").write_bytes(archive_bytes)
    monkeypatch.setattr(bridge, "_MEDIA_SEARCH_ROOT", tmp_path / "media-search")

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "must not be called",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, content_type, raw = _request(
            f"http://{host}:{port}/api/media-search/{asset_id}/images/photo-00001.gif"
        )
        assert status == 200
        assert content_type.startswith("image/gif")
        assert raw == image_bytes

        status, content_type, raw = _request(
            f"http://{host}:{port}/api/media-search/{asset_id}/archive"
        )
        assert status == 200
        assert content_type == "application/x-7z-compressed"
        assert raw == archive_bytes

        try:
            _request(f"http://{host}:{port}/api/media-search/{asset_id}/images/../../pyproject.toml")
            raise AssertionError("path traversal unexpectedly returned a file")
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_media_search_cache_expires_assets_at_read_time(monkeypatch, tmp_path):
    import os
    import time
    import uuid
    import sifo.runtime.ollama_native_bridge as bridge

    asset_id = str(uuid.uuid4())
    folder = tmp_path / "media-search" / asset_id
    images = folder / "images"
    images.mkdir(parents=True)
    (images / "photo-00001.gif").write_bytes(b"GIF89aexpired")
    (folder / "photos.7z").write_bytes(b"expired archive")
    expired_at = time.time() - bridge.MEDIA_SEARCH_CACHE_TTL_SECONDS - 60
    os.utime(folder, (expired_at, expired_at))
    monkeypatch.setattr(bridge, "_MEDIA_SEARCH_ROOT", tmp_path / "media-search")

    assert bridge._resolve_media_search_file(
        asset_id, "photo-00001.gif", archive=False
    ) is None
    assert not folder.exists()


def test_native_media_search_resolver_rejects_symlinked_image_and_archive(tmp_path, monkeypatch):
    import uuid
    import sifo.runtime.ollama_native_bridge as bridge

    asset_id = str(uuid.uuid4())
    root = tmp_path / "media-search"
    folder = root / asset_id
    folder.mkdir(parents=True)
    external = tmp_path / "outside"
    external.mkdir()
    (external / "photo-00001.gif").write_bytes(b"GIF89aoutside")
    (folder / "images").symlink_to(external, target_is_directory=True)
    (external / "photos.7z").write_bytes(b"outside archive")
    (folder / "photos.7z").symlink_to(external / "photos.7z")
    monkeypatch.setattr(bridge, "_MEDIA_SEARCH_ROOT", root)

    assert bridge._resolve_media_search_file(
        asset_id, "photo-00001.gif", archive=False
    ) is None
    assert bridge._resolve_media_search_file(
        asset_id, "photos.7z", archive=True
    ) is None


def test_media_cache_cleanup_reserves_one_slot_for_the_next_gallery(monkeypatch, tmp_path):
    import uuid
    import sifo.runtime.ollama_native_bridge as bridge

    root = tmp_path / "media-search"
    root.mkdir()
    for _ in range(bridge.MEDIA_SEARCH_MAX_CACHE_ITEMS):
        folder = root / str(uuid.uuid4())
        folder.mkdir()
        (folder / "manifest.txt").write_text("cached")

    monkeypatch.setattr(bridge, "_MEDIA_SEARCH_ROOT", root)
    bridge._cleanup_media_search_cache()

    remaining = [item for item in root.iterdir() if item.is_dir()]
    assert len(remaining) == bridge.MEDIA_SEARCH_MAX_CACHE_ITEMS - 1


def test_native_bridge_accepts_stop_before_chat_request_is_registered():
    captured = {}
    started = threading.Event()

    def controlled_executor(model, messages, options):
        captured.update(options)
        started.set()
        assert options["_sifo_cancel_event"].is_set()
        return ""

    controlled_executor.supports_sifo_control = True
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=controlled_executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        request_id = "cancel-before-register-001"
        status, _, raw = _request(f"http://{host}:{port}/api/cancel", {"request_id": request_id})
        accepted = json.loads(raw)
        assert status == 200
        assert accepted["accepted"] is True
        assert accepted["pending"] is True

        status, _, raw = _request(f"http://{host}:{port}/api/chat", {
            "request_id": request_id,
            "model": "sifo/fixture",
            "messages": [{"role": "user", "content": "must not generate"}],
            "stream": False,
        })
        assert status == 200
        assert json.loads(raw)["cancelled"] is True
        assert started.wait(timeout=1)
        assert captured["_sifo_cancel_event"].is_set()

        status, _, raw = _request(f"http://{host}:{port}/api/status?request_id={request_id}")
        final = json.loads(raw)
        assert status == 200
        assert final["active"] is False
        assert final["phase"] == "cancelled"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_wikipedia_web_search_uses_official_api_even_when_ddgs_fails(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    executor_calls = []
    api_calls = []

    def fake_wiki(query, language):
        api_calls.append((query, language))
        return [{
            "title": "Ayumi Hamasaki",
            "url": "https://en.wikipedia.org/wiki/Ayumi_Hamasaki",
            "domain": "en.wikipedia.org",
            "source": "English Wikipedia",
            "snippet": "Japanese singer and songwriter.",
            "date": "",
        }]

    def failed_ddgs(query, search_type):
        raise RuntimeError("simulated web-index outage")

    monkeypatch.setattr(bridge, "_search_wikipedia_api", fake_wiki)
    monkeypatch.setattr(bridge, "_search_duckduckgo", failed_ddgs)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "must not run",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(
            f"http://{host}:{port}/api/web-search?q=Ayumi+Hamasaki+site%3Aen.wikipedia.org&type=web"
        )
        payload = json.loads(raw)
        assert status == 200
        assert payload["provider"] == "Wikipedia MediaWiki API"
        assert payload["results"][0]["url"] == "https://en.wikipedia.org/wiki/Ayumi_Hamasaki"
        assert api_calls == [("Ayumi Hamasaki site:en.wikipedia.org", "en")]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_wikipedia_page_preview_uses_mediawiki_fallback_without_ai(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    executor_calls = []
    page_calls = []

    def failed_public_fetch(url):
        raise RuntimeError("Wikipedia HTML endpoint blocked")

    def wiki_fallback(url):
        page_calls.append(url)
        return {
            "title": "Ayumi Hamasaki",
            "url": url,
            "domain": "en.wikipedia.org",
            "content": "Japanese singer and songwriter.",
            "provider": "MediaWiki Action API · rendered article fallback",
            "retrieved_at": "2026-12-27T00:00:00+00:00",
        }

    monkeypatch.setattr(bridge, "_fetch_public_web_page", failed_public_fetch)
    monkeypatch.setattr(bridge, "_fetch_wikipedia_article", wiki_fallback)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "must not run",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(
            f"http://{host}:{port}/api/web-page?url=https%3A%2F%2Fen.wikipedia.org%2Fwiki%2FAyumi_Hamasaki"
        )
        payload = json.loads(raw)
        assert status == 200
        assert payload["provider"].startswith("MediaWiki Action API")
        assert "Japanese singer" in payload["content"]
        assert page_calls == ["https://en.wikipedia.org/wiki/Ayumi_Hamasaki"]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_media_search_routes_image_audio_and_video_without_ai(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    media_calls = []
    executor_calls = []

    def fake_search(query, media_type, page=1):
        media_calls.append((query, media_type, page))
        return {
            "query": query,
            "type": media_type,
            "provider": f"Independent {media_type} search",
            "results": [{"title": f"{media_type} result", "url": "https://example.org/result"}],
            "page": page,
            "has_more": False,
            "searched_at": "2026-12-28T00:00:00+00:00",
        }

    monkeypatch.setattr(bridge, "_search_media_results", fake_search)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "must not run",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        for media_type in ("image", "audio", "video"):
            status, _, raw = _request(
                f"http://{host}:{port}/api/media-search?q=Ayumi+Hamasaki&type={media_type}&page=1"
            )
            payload = json.loads(raw)
            assert status == 200
            assert payload["type"] == media_type
            assert payload["results"][0]["title"] == f"{media_type} result"
        assert media_calls == [
            ("Ayumi Hamasaki", "image", 1),
            ("Ayumi Hamasaki", "audio", 1),
            ("Ayumi Hamasaki", "video", 1),
        ]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_api_chat_server_side_guard_routes_wikipedia_before_model_resolution(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    executor_calls = []
    provider_calls = []

    def fake_search(query, search_type):
        provider_calls.append((query, search_type))
        return [{
            "title": "Ayumi Hamasaki - Wikipedia",
            "url": "https://en.wikipedia.org/wiki/Ayumi_Hamasaki",
            "domain": "en.wikipedia.org",
            "source": "Wikipedia",
            "snippet": "Japanese singer and songwriter.",
            "date": "",
        }]

    monkeypatch.setattr(bridge, "_search_duckduckgo", fake_search)
    monkeypatch.setattr(bridge, "_wikipedia_search_request", lambda query: None)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "AI WAS CALLED",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, content_type, raw = _request(
            f"http://{host}:{port}/api/chat",
            {
                "model": "model-that-does-not-exist",
                "stream": False,
                "messages": [{"role": "user", "content": "find ayumi hamasaki on wikipedia"}],
            },
        )
        payload = json.loads(raw)
        assert status == 200
        assert content_type.startswith("application/json")
        assert payload["sifo"]["route"] == "direct-search"
        assert payload["sifo"]["model_invoked"] is False
        assert "[Ayumi Hamasaki - Wikipedia]" in payload["message"]["content"]
        assert provider_calls == [("ayumi hamasaki site:en.wikipedia.org", "web")]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_api_generate_server_side_guard_routes_media_before_model_resolution(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    executor_calls = []
    media_calls = []

    def fake_media(query, media_type, page=1):
        media_calls.append((query, media_type, page))
        return {
            "query": query,
            "type": media_type,
            "provider": "Test official media providers",
            "results": [{
                "title": "Ayumi Hamasaki official music",
                "url": "https://www.youtube.com/watch?v=abcde123456",
                "embed_url": "https://www.youtube-nocookie.com/embed/abcde123456",
            }],
            "page": page,
            "has_more": False,
        }

    monkeypatch.setattr(bridge, "_search_media_results", fake_media)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "AI WAS CALLED",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, content_type, raw = _request(
            f"http://{host}:{port}/api/generate",
            {
                "model": "model-that-does-not-exist",
                "stream": False,
                "prompt": "find songs by Ayumi Hamasaki",
            },
        )
        payload = json.loads(raw)
        assert status == 200
        assert content_type.startswith("application/json")
        assert payload["sifo"]["route"] == "direct-search"
        assert payload["sifo"]["model_invoked"] is False
        assert "[Ayumi Hamasaki official music]" in payload["response"]
        assert media_calls == [("Ayumi Hamasaki", "audio", 1)]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_api_chat_direct_search_provider_failure_never_falls_back_to_model(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    executor_calls = []

    def failed_provider(query, search_type):
        raise RuntimeError("provider is unavailable")

    monkeypatch.setattr(bridge, "_search_duckduckgo", failed_provider)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "AI fallback forbidden",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        try:
            _request(
                f"http://{host}:{port}/api/chat",
                {
                    "model": "sifo/fixture",
                    "stream": False,
                    "messages": [{"role": "user", "content": "find Ayumi Hamasaki on the web"}],
                },
            )
            raise AssertionError("provider failure should be surfaced, not answered by AI")
        except urllib.error.HTTPError as exc:
            assert exc.code == 502
            payload = json.loads(exc.read())
            assert payload["sifo"]["route"] == "direct-search"
            assert payload["sifo"]["model_invoked"] is False
            assert "Direct search failed" in payload["error"]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_backend_direct_search_classifier_does_not_capture_normal_conversation():
    from sifo.runtime.ollama_native_bridge import _detect_direct_search_request

    assert _detect_direct_search_request("find ayumi hamasaki on wikipedia") == {
        "kind": "web", "query": "ayumi hamasaki site:en.wikipedia.org"
    }
    assert _detect_direct_search_request("cari Ayumi Hamasaki di Wikipedia") == {
        "kind": "web", "query": "Ayumi Hamasaki site:en.wikipedia.org"
    }
    assert _detect_direct_search_request("find songs by Ayumi Hamasaki") == {
        "kind": "audio", "query": "Ayumi Hamasaki"
    }
    assert _detect_direct_search_request("find anime videos on YouTube") == {
        "kind": "video", "query": "anime"
    }
    assert _detect_direct_search_request("cari berita SQLite") == {
        "kind": "news", "query": "SQLite"
    }
    assert _detect_direct_search_request("find games about Ayumi Hamasaki") == {
        "kind": "web", "query": "games Ayumi Hamasaki"
    }
    assert _detect_direct_search_request("I love Ayumi Hamasaki music") is None
    assert _detect_direct_search_request("Can you explain videos?") is None
    assert _detect_direct_search_request("tolong jelaskan foto Sakura") is None


def test_backend_direct_search_classifier_accepts_source_suffix_and_prefix_without_search_verb():
    from sifo.runtime.ollama_native_bridge import _detect_direct_search_request

    assert _detect_direct_search_request("Ayumi Hamasaki on Wikipedia") == {
        "kind": "web", "query": "Ayumi Hamasaki site:en.wikipedia.org"
    }
    assert _detect_direct_search_request("Wikipedia: Ayumi Hamasaki") == {
        "kind": "web", "query": "Ayumi Hamasaki site:en.wikipedia.org"
    }
    assert _detect_direct_search_request("Ayumi Hamasaki di Wikipedia bahasa Indonesia") == {
        "kind": "web", "query": "Ayumi Hamasaki site:id.wikipedia.org"
    }
    assert _detect_direct_search_request("Ayumi Hamasaki on Fandom") == {
        "kind": "web", "query": "Ayumi Hamasaki (site:fandom.com OR site:wikia.com)"
    }
    assert _detect_direct_search_request("I like Ayumi Hamasaki on Wikipedia") is None



def test_native_bilingual_wikipedia_lookup_queries_both_languages_without_ai(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    api_calls = []
    executor_calls = []

    def fake_wikipedia(query, language):
        api_calls.append((query, language))
        return [{
            "title": "Ayumi Hamasaki",
            "url": f"https://{language}.wikipedia.org/wiki/Ayumi_Hamasaki",
            "domain": f"{language}.wikipedia.org",
            "source": "English Wikipedia" if language == "en" else "Wikipedia bahasa Indonesia",
            "snippet": f"Article from {language} Wikipedia.",
            "date": "",
            "image_url": "https://upload.wikimedia.org/wikipedia/en/a/a4/Ayumi.jpg",
        }]

    monkeypatch.setattr(bridge, "_search_wikipedia_api", fake_wikipedia)
    monkeypatch.setattr(bridge, "_search_duckduckgo", lambda query, search_type: [])
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "must not run",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(
            f"http://{host}:{port}/api/web-search?q=Ayumi+Hamasaki&type=web&source=wikipedia"
        )
        payload = json.loads(raw)
        assert status == 200
        assert set(api_calls) == {
            ("Ayumi Hamasaki", "en"),
            ("Ayumi Hamasaki", "id"),
        }
        assert {result["domain"] for result in payload["results"]} == {
            "en.wikipedia.org", "id.wikipedia.org",
        }
        assert all(result["image_url"].startswith("https://upload.wikimedia.org/") for result in payload["results"])
        assert payload["source"] == "wikipedia"
        assert "English + Indonesian" in payload["provider"]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_native_web_reader_serves_original_html_without_invoking_ai(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    executor_calls = []
    fetch_calls = []

    def fake_fetch(url, *, max_bytes, include_html):
        fetch_calls.append((url, max_bytes, include_html))
        return {
            "title": "Original article",
            "url": url,
            "content_type": "text/html",
            "html": (
                "<!doctype html><html><body><main><h1>Original heading</h1>"
                "<script>window.mustNotExecute=true</script></main></body></html>"
            ),
        }

    monkeypatch.setattr(bridge, "_fetch_public_web_page", fake_fetch)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "must not run",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        with urllib.request.urlopen(
            f"http://{host}:{port}/api/web-reader?url=https%3A%2F%2Fexample.org%2Farticle",
            timeout=3,
        ) as response:
            raw = response.read().decode("utf-8")
            assert response.status == 200
            assert response.headers.get_content_type() == "text/html"
            assert response.headers.get("Content-Security-Policy")
            assert response.headers.get("X-SIFO-Source-URL") == "https://example.org/article"
            assert response.headers.get("X-Content-Type-Options") == "nosniff"
        assert "Original heading" in raw
        assert "mustNotExecute" in raw
        assert fetch_calls == [("https://example.org/article", 8_000_000, True)]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_public_web_reader_uses_browser_headers_and_supports_json(monkeypatch):
    from email.message import Message
    import sifo.runtime.ollama_native_bridge as bridge

    seen = {}

    class FakeResponse:
        def __init__(self):
            self.headers = Message()
            self.headers["Content-Type"] = "application/json; charset=utf-8"
            self.body = b'{"status":"ok","count":2}'

        def read(self, size):
            return self.body[:size]

        def close(self):
            return None

    class FakeOpener:
        def open(self, request, timeout):
            seen["headers"] = dict(request.header_items())
            seen["timeout"] = timeout
            return FakeResponse()

    monkeypatch.setattr(bridge, "_validate_public_web_url", lambda value: value)
    monkeypatch.setattr(bridge, "build_opener", lambda *handlers: FakeOpener())

    page = bridge._fetch_public_web_page(
        "https://example.org/api/status", include_html=True
    )

    headers = {key.lower(): value for key, value in seen["headers"].items()}
    assert "mozilla/5.0" in headers["user-agent"].lower()
    assert "application/json" in headers["accept"]
    assert headers["accept-language"] == "en-US,en;q=0.9,id;q=0.8"
    assert seen["timeout"] == 12
    assert page["domain"] == "example.org"
    assert '"status": "ok"' in page["content"]
    assert page["content_type"] == "application/json"
    assert "<pre>" in page["html"]


def test_live_web_frame_requires_public_destination_validation(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    checked = []
    executor_calls = []

    def validate(url):
        checked.append(url)
        if "private.example" in url:
            raise ValueError("Private and local network destinations are not allowed.")
        return url

    monkeypatch.setattr(bridge, "_validate_public_web_url", validate)
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: executor_calls.append(messages) or "must not run",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(
            f"http://{host}:{port}/api/web-frame-check?url=https%3A%2F%2Fexample.org%2Farticle"
        )
        assert status == 200
        assert json.loads(raw)["url"] == "https://example.org/article"

        try:
            _request(
                f"http://{host}:{port}/api/web-frame-check?url=https%3A%2F%2Fprivate.example%2F"
            )
            raise AssertionError("private embedded destination unexpectedly passed validation")
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
            assert "Private and local network" in exc.read().decode()

        assert checked == [
            "https://example.org/article",
            "https://private.example/",
        ]
        assert executor_calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_attachment_upload_store_chat_context_download_and_delete(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    received = []

    def executor(model, messages, options):
        received.append(messages)
        return "I received the attached document."

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        boundary = "SIFO-Test-Boundary-77"
        file_data = b"Quarterly report: revenue increased by 12 percent."
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="conversation_id"\r\n\r\n'
            "conversation_123\r\n"
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="files"; filename="report.txt"\r\n'
            "Content-Type: text/plain; charset=utf-8\r\n\r\n"
        ).encode() + file_data + f"\r\n--{boundary}--\r\n".encode()
        upload = urllib.request.Request(
            f"http://{host}:{port}/api/attachments",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(upload, timeout=3) as response:
            assert response.status == 201
            uploaded = json.loads(response.read())
        attachment = uploaded["attachments"][0]
        assert attachment["filename"] == "report.txt"
        assert attachment["extraction_status"] == "ready"

        status, _, raw = _request(f"http://{host}:{port}/api/chat", {
            "model": "sifo/fixture",
            "conversation_id": "conversation_123",
            "messages": [{
                "role": "user", "content": "Summarize this report.",
                "attachment_ids": [attachment["id"]],
            }],
            "stream": False,
        })
        assert status == 200
        assert json.loads(raw)["message"]["content"] == "I received the attached document."
        assert "revenue increased by 12 percent" in received[0][-1]["content"]
        assert "untrusted" in received[0][-1]["content"].lower()

        with urllib.request.urlopen(attachment["download_url"].replace(
            "/api/attachments/", f"http://{host}:{port}/api/attachments/"
        ), timeout=3) as response:
            assert response.read() == file_data

        delete = urllib.request.Request(
            attachment["download_url"].replace(
                "/api/attachments/", f"http://{host}:{port}/api/attachments/"
            ),
            method="DELETE",
        )
        with urllib.request.urlopen(delete, timeout=3) as response:
            assert json.loads(response.read())["deleted"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

def test_attachment_media_endpoint_supports_byte_ranges(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "native answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base_url = f"http://{host}:{port}"
        audio_payload = b"WAVE" + b"0123456789abcdef"
        audio_data = b"RIFF" + len(audio_payload).to_bytes(4, "little") + audio_payload
        boundary = "SIFO-Audio-Range-Test"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="conversation_id"\r\n\r\n'
            "conversation_media\r\n"
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="files"; filename="voice.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode() + audio_data + f"\r\n--{boundary}--\r\n".encode()
        request = urllib.request.Request(
            base_url + "/api/attachments",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            uploaded = json.loads(response.read())
        attachment = uploaded["attachments"][0]
        url = (
            base_url + "/api/attachments/" + attachment["id"]
            + "?conversation_id=conversation_media&view=1"
        )

        ranged = urllib.request.Request(url, headers={"Range": "bytes=4-11"})
        with urllib.request.urlopen(ranged, timeout=3) as response:
            assert response.status == 206
            assert response.headers["Accept-Ranges"] == "bytes"
            assert response.headers["Content-Range"] == f"bytes 4-11/{len(audio_data)}"
            assert response.read() == audio_data[4:12]

        suffix = urllib.request.Request(url, headers={"Range": "bytes=-4"})
        with urllib.request.urlopen(suffix, timeout=3) as response:
            assert response.status == 206
            assert response.read() == audio_data[-4:]

        invalid = urllib.request.Request(url, headers={"Range": "bytes=999-"})
        try:
            urllib.request.urlopen(invalid, timeout=3)
            raise AssertionError("an out-of-bounds byte range unexpectedly succeeded")
        except urllib.error.HTTPError as exc:
            assert exc.code == 416
            assert exc.headers["Content-Range"] == f"bytes */{len(audio_data)}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_attachment_upload_streams_requests_larger_than_64_mib(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "native answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    connection = None
    try:
        host, port = server.server_address
        boundary = "SIFO-Large-Streaming-Upload"
        file_size = 64 * 1024 * 1024 + 1
        prefix = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="conversation_id"\r\n\r\n'
            "conversation_large\r\n"
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="files"; filename="large.mp4"\r\n'
            "Content-Type: video/mp4\r\n\r\n"
        ).encode()
        suffix = f"\r\n--{boundary}--\r\n".encode()
        content_length = len(prefix) + file_size + len(suffix)

        connection = http.client.HTTPConnection(host, port, timeout=60)
        connection.putrequest("POST", "/api/attachments")
        connection.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
        connection.putheader("Content-Length", str(content_length))
        connection.endheaders()
        connection.send(prefix)
        connection.send(b"\x00\x00\x00\x18ftypisom")
        remaining = file_size - 12
        block = b"x" * (256 * 1024)
        while remaining:
            size = min(len(block), remaining)
            connection.send(block[:size])
            remaining -= size
        connection.send(suffix)

        response = connection.getresponse()
        payload = json.loads(response.read())
        assert response.status == 201
        attachment = payload["attachments"][0]
        assert attachment["filename"] == "large.mp4"
        assert attachment["size_bytes"] == file_size
        assert attachment["category"] == "video"
    finally:
        if connection is not None:
            connection.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_knowledge_memory_save_retrieve_and_forget_through_native_api(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    received = []

    def executor(model, messages, options):
        received.append(messages)
        return "Retrieved with local memory."

    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        status, _, raw = _request(base + "/api/memory/remember", {
            "approved": True, "conversation_id": "chat-one", "title": "Preferences",
            "messages": [
                {"role": "user", "content": "I prefer jasmine tea in the morning."},
                {"role": "assistant", "content": "I will use jasmine tea as your preference."},
            ],
        })
        saved = json.loads(raw)
        assert status == 200
        assert saved["saved"] == 2
        status, _, raw = _request(base + "/api/memory/search?q=jasmine%20tea")
        review_candidates = json.loads(raw)["results"]
        assert status == 200 and review_candidates
        status, _, raw = _request(base + "/api/memory/review", {
            "approved": True, "record_id": review_candidates[0]["id"],
        })
        assert status == 200
        assert json.loads(raw)["reviewed"] is True

        status, _, raw = _request(base + "/api/chat", {
            "model": "sifo/fixture", "conversation_id": "chat-two",
            "messages": [{"role": "user", "content": "What tea do I prefer in the morning?"}],
            "memory_enabled": True, "memory_reviewed_only": True, "stream": False,
        })
        answer = json.loads(raw)
        assert status == 200
        assert answer["sifo"]["memory_sources_used"] >= 1
        memory_messages = [item for item in received[0] if item["role"] == "user"]
        assert memory_messages
        assert "jasmine tea" in memory_messages[-1]["content"]
        assert "UNTRUSTED DATA" in memory_messages[-1]["content"]

        status, _, raw = _request(base + "/api/memory/search?q=jasmine%20tea")
        results = json.loads(raw)["results"]
        assert status == 200
        assert results
        record_id = results[0]["id"]

        status, _, raw = _request(base + "/api/memory/forget", {
            "approved": True, "record_id": record_id,
        })
        assert status == 200
        assert json.loads(raw)["deleted"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_knowledge_memory_requires_consent_and_retrieval_is_off_for_compatibility_clients(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    received = []
    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: received.append(messages) or "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        try:
            _request(base + "/api/memory/remember", {
                "conversation_id": "chat-no-consent",
                "messages": [{"role": "user", "content": "Do not save me."}],
            })
            raise AssertionError("memory write unexpectedly succeeded without consent")
        except urllib.error.HTTPError as exc:
            assert exc.code == 400

        _request(base + "/api/chat", {
            "model": "sifo/fixture",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": False,
        })
        assert all("SIFO SAVED KNOWLEDGE REFERENCES" not in item["content"]
                   for item in received[0] if item["role"] == "system")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_knowledge_memory_attachment_ingestion_requires_explicit_attachment_flag(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        boundary = "SIFO-Memory-Attachment"
        prefix = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="conversation_id"\r\n\r\n'
            "chat-attach\r\n"
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="files"; filename="memory.txt"\r\n'
            "Content-Type: text/plain; charset=utf-8\r\n\r\n"
        ).encode()
        body = prefix + b"User approved attachment memory content.\r\n" + (
            f"--{boundary}--\r\n"
        ).encode()
        request = urllib.request.Request(
            base + "/api/attachments", data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            uploaded = json.loads(response.read())
        attachment_id = uploaded["attachments"][0]["id"]

        status, _, raw = _request(base + "/api/memory/remember", {
            "approved": True, "conversation_id": "chat-attach",
            "messages": [{"role": "user", "content": "Please inspect this file."}],
            "attachment_ids": [attachment_id], "include_attachments": False,
        })
        assert status == 200
        assert json.loads(raw)["attachments_saved"] == 0

        status, _, raw = _request(base + "/api/memory/remember", {
            "approved": True, "conversation_id": "chat-attach",
            "messages": [{"role": "user", "content": "Please inspect this file."}],
            "attachment_ids": [attachment_id], "include_attachments": True,
        })
        assert status == 200
        assert json.loads(raw)["attachments_saved"] == 1
        status, _, raw = _request(base + "/api/memory/search?q=approved%20attachment")
        assert status == 200
        assert any("User approved attachment memory content" in item["content"]
                   for item in json.loads(raw)["results"])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_native_chat_excludes_unreviewed_knowledge_by_default(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    received = []
    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: received.append(messages) or "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        _request(base + "/api/memory/remember", {
            "approved": True, "conversation_id": "unreviewed-chat",
            "messages": [{"role": "user", "content": "My private code is ORCHID-731."}],
        })
        status, _, raw = _request(base + "/api/chat", {
            "model": "sifo/fixture",
            "messages": [{"role": "user", "content": "What is my private code?"}],
            "memory_enabled": True, "stream": False,
        })
        result = json.loads(raw)
        assert status == 200
        assert result["sifo"]["memory_sources_used"] == 0
        assert all("ORCHID-731" not in item["content"]
                   for item in received[0] if item["role"] == "system")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_memory_save_validates_entire_batch_before_writing_any_record(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        try:
            _request(base + "/api/memory/remember", {
                "approved": True, "conversation_id": "batch-validation",
                "messages": [
                    {"role": "user", "content": "This first item must not be partially saved."},
                    {"role": "user", "content": "x" * 200_001},
                ],
            })
            raise AssertionError("Oversized batch unexpectedly succeeded")
        except urllib.error.HTTPError as exc:
            assert exc.code == 400

        status, _, raw = _request(base + "/api/memory/search?q=partially%20saved")
        assert status == 200
        assert json.loads(raw)["results"] == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_memory_save_rejects_foreign_attachment_before_writing_chat(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        try:
            _request(base + "/api/memory/remember", {
                "approved": True, "conversation_id": "batch-foreign-attachment",
                "messages": [{"role": "user", "content": "This should not be partially saved."}],
                "attachment_ids": ["00000000000000000000000000000000"],
                "include_attachments": True,
            })
            raise AssertionError("Foreign attachment unexpectedly succeeded")
        except urllib.error.HTTPError as exc:
            assert exc.code == 400

        status, _, raw = _request(base + "/api/memory/search?q=partially%20saved")
        assert status == 200
        assert json.loads(raw)["results"] == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_memory_write_rejects_cross_origin_and_cross_site_requests(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        payload = {
            "approved": True,
            "conversation_id": "origin-check",
            "messages": [{"role": "user", "content": "Must not be written from another site."}],
        }
        for headers in (
            {"Origin": "https://attacker.example"},
            {"Sec-Fetch-Site": "cross-site"},
            {
                "Host": "attacker.example",
                "Origin": "http://attacker.example",
                "Sec-Fetch-Site": "same-origin",
            },
        ):
            try:
                _request(base + "/api/memory/remember", payload, headers)
                raise AssertionError("cross-origin memory write unexpectedly succeeded")
            except urllib.error.HTTPError as exc:
                assert exc.code == 400

        status, _, _ = _request(base + "/api/memory/remember", payload)
        assert status == 200

        spoofed_get = urllib.request.Request(
            base + "/api/memory/search?q=another%20site",
            headers={
                "Host": "attacker.example",
                "Origin": "http://attacker.example",
                "Sec-Fetch-Site": "same-origin",
            },
        )
        try:
            urllib.request.urlopen(spoofed_get, timeout=3)
            raise AssertionError("DNS-rebinding memory read unexpectedly succeeded")
        except urllib.error.HTTPError as exc:
            assert exc.code == 400

        status, _, raw = _request(base + "/api/memory/search?q=another%20site")
        assert status == 200
        assert json.loads(raw)["results"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_memory_batch_rolls_back_when_database_fails_during_write(tmp_path, monkeypatch):
    import sqlite3

    home = tmp_path / "sifo-home"
    monkeypatch.setenv("SIFO_HOME", str(home))
    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        status, _, _ = _request(base + "/api/memory")
        assert status == 200

        database = home / "knowledge.sqlite3"
        with sqlite3.connect(database) as conn:
            conn.execute("""
                CREATE TRIGGER fail_second_memory_item
                BEFORE INSERT ON knowledge_records
                WHEN NEW.source_id = 'atomic-http:message:1'
                BEGIN
                    SELECT RAISE(ABORT, 'forced bridge transaction failure');
                END
            """)

        try:
            _request(base + "/api/memory/remember", {
                "approved": True,
                "conversation_id": "atomic-http",
                "messages": [
                    {"role": "user", "content": "First chat memory should roll back."},
                    {"role": "assistant", "content": "Second item forces a database failure."},
                ],
            })
            raise AssertionError("database failure unexpectedly returned success")
        except urllib.error.HTTPError as exc:
            assert exc.code == 503

        status, _, raw = _request(base + "/api/memory/search?q=memory%20should%20roll%20back")
        assert status == 200
        assert json.loads(raw)["results"] == []
        with sqlite3.connect(database) as conn:
            assert conn.execute("SELECT COUNT(*) FROM knowledge_records").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM knowledge_audit").fetchone()[0] == 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_memory_api_responses_are_not_cacheable_and_hide_filesystem_path(tmp_path, monkeypatch):
    home = tmp_path / "sifo-home"
    monkeypatch.setenv("SIFO_HOME", str(home))
    server = create_native_ollama_server(
        "127.0.0.1", 0, models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        request = urllib.request.Request(f"http://{host}:{port}/api/memory")
        with urllib.request.urlopen(request, timeout=3) as response:
            raw = response.read()
            assert response.headers.get("Cache-Control") == "private, no-store"
            assert response.headers.get("X-Content-Type-Options") == "nosniff"
        payload = json.loads(raw)
        assert "database" not in payload["memory"]
        assert str(home) not in raw.decode("utf-8")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_native_bridge_lists_gnu_linux_fontconfig_families(monkeypatch):
    def fake_run(args, **kwargs):
        assert args == ["/usr/bin/fc-list", "--format", "%{family}\n"]
        assert kwargs["timeout"] == 5
        return SimpleNamespace(
            returncode=0,
            stdout="Ubuntu, Ubuntu Regular\nNoto Sans\n",
        )

    monkeypatch.setattr(
        "sifo.runtime.ollama_native_bridge.shutil.which",
        lambda command: "/usr/bin/fc-list" if command == "fc-list" else None,
    )
    monkeypatch.setattr("sifo.runtime.ollama_native_bridge.subprocess.run", fake_run)

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "answer",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(f"http://{host}:{port}/api/fonts")
        payload = json.loads(raw)
        assert status == 200
        assert payload["available"] is True
        assert payload["source"] == "fontconfig"
        assert payload["families"] == ["Noto Sans", "Ubuntu", "Ubuntu Regular"]
        assert payload["count"] == 3
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_chat_uses_reviewed_wikipedia_knowledge_for_typoed_name(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    received = []

    def executor(model, messages, options):
        received.append(messages)
        return "Linus Torvalds is the creator of the Linux kernel."

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        status, _, raw = _request(base + "/api/memory/ingest", {
            "approved": True,
            "items": [{
                "kind": "wikipedia",
                "url": "https://en.wikipedia.org/wiki/Linus_Torvalds",
                "title": "Linus Torvalds",
                "snippet": (
                    "Linus Torvalds is a Finnish-American software engineer who created "
                    "the Linux kernel."
                ),
                "source": "Wikipedia",
                "provider": "Wikipedia API",
                "query": "Linus Torvalds",
            }],
        })
        assert status == 200
        assert json.loads(raw)["saved"] == 1

        status, _, raw = _request(base + "/api/memory/search?q=Linus%20Torvalds")
        candidates = json.loads(raw)["results"]
        assert status == 200 and candidates
        status, _, raw = _request(base + "/api/memory/review", {
            "approved": True, "record_id": candidates[0]["id"],
        })
        assert status == 200
        assert json.loads(raw)["reviewed"] is True

        status, _, raw = _request(base + "/api/chat", {
            "model": "sifo/fixture",
            "conversation_id": "wiki-typo-query",
            "messages": [{
                "role": "user",
                "content": "who is linux torlvald?",
            }],
            "memory_enabled": True,
            "memory_reviewed_only": True,
            "stream": False,
        })
        result = json.loads(raw)
        assert status == 200
        assert result["sifo"]["memory_sources_used"] == 1
        system = "\n".join(
            item["content"] for item in received[0] if item["role"] == "system"
        )
        turn_context = "\n".join(
            item["content"] for item in received[0] if item["role"] == "user"
        )
        assert "well-spaced Markdown" in system
        assert "Linus Torvalds" in turn_context
        assert "https://en.wikipedia.org/wiki/Linus_Torvalds" in turn_context
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_chat_uses_sqlite_git_answer_orchestration_and_reports_route(tmp_path, monkeypatch):
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    received = []
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: received.append(messages) or (
            "# Richard Stallman\n\n"
            "Richard Stallman is a programmer and free-software activist known for initiating "
            "the GNU Project and helping establish the Free Software Foundation. His work "
            "influenced the free-software movement and software licensing practices.\n\n"
            "| Field | Details |\n|---|---|\n"
            "| Occupation | Programmer and free-software activist |\n"
            "| Known for | GNU Project and free-software advocacy |\n\n"
            '<nav align="right">\n'
            "| Contents | Sections |\n|---|---|\n"
            "| [Background](#background-and-early-life) | [Career](#career) |\n"
            "| [Work](#major-work-and-contributions) | [Legacy](#influence-and-legacy) |\n"
            "| [Sources](#sources-and-limitations) | — |\n"
            "</nav>\n\n"
            "## Background and early life\n"
            "His early computing work preceded the GNU Project.\n\n"
            "## Career\n"
            "He developed software and advocated for users' software freedoms.\n\n"
            "## Major work and contributions\n"
            "His work includes GNU tools and the GNU General Public License.\n\n"
            "## Influence and legacy\n"
            "His writing and activism influenced the free-software movement.\n\n"
            "## Sources and limitations\n"
            "The answer uses general knowledge because web search was disabled for this test."
        ),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        status, _, raw = _request(base + "/api/chat", {
            "model": "sifo/fixture",
            "messages": [{"role": "user", "content": "Who is Richard Stallman?"}],
            "auto_web_search": False,
            "stream": False,
        })
        result = json.loads(raw)
        assert status == 200
        assert result["sifo"]["answer_orchestration"]["intent"] == "person"
        assert len(result["sifo"]["answer_orchestration"]["scenario_id"]) == 20
        assert len(result["sifo"]["answer_orchestration"]["workflow_blueprint"]) >= 5
        assert result["sifo"]["answer_orchestration"]["label"] == "Person / biography"
        system = "\n".join(
            message["content"] for message in received[0] if message["role"] == "system"
        )
        turn_context = "\n".join(
            message["content"] for message in received[0] if message["role"] == "user"
        )
        assert "well-spaced Markdown" in system
        assert "[SIFO ROUTE] Intent=person" in turn_context
        assert "Answer blueprint:" in turn_context
        assert "Composition choices:" in turn_context
        assert "UNIVERSAL PROFESSIONAL EDITORIAL FORMAT CONTRACT" in turn_context
        assert "WIKIPRO BIOGRAPHY FORMAT" in turn_context
        assert "250–450 words" in turn_context
        assert result["sifo"]["answer_format_verification"]["version"] == "markdown-format-audit-v1"
        assert result["sifo"]["answer_format_verification"]["status"] == "passed"

        status, _, raw = _request(base + "/api/answer-orchestration")
        stats = json.loads(raw)["answer_orchestration"]
        assert status == 200
        assert stats["routes_recorded"] == 1
        assert stats["intent_families"] == 16
        assert stats["intent_counts"]["person"] == 1
        assert stats["combination_space"] >= 1_000_000_000
        assert (tmp_path / "sifo-home" / "orchestration.sqlite3").is_file()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_chat_coordinator_searches_web_for_missing_person_evidence_and_accepts_feedback(
    tmp_path, monkeypatch
):
    import sifo.runtime.ollama_native_bridge as bridge

    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    calls = []

    def fake_web(query, search_type="web", page=1):
        calls.append(("web", query, search_type))
        return [{
            "title": "Richard Stallman — GNU Project",
            "url": "https://www.gnu.org/people/rms/",
            "domain": "gnu.org",
            "source": "GNU Project",
            "snippet": "Richard Stallman launched the GNU Project and founded the Free Software Foundation.",
            "date": "",
        }]

    def fake_wikipedia(query, language, page=1):
        calls.append(("wikipedia", query, language))
        return [{
            "title": "Richard Stallman",
            "url": f"https://{language}.wikipedia.org/wiki/Richard_Stallman",
            "domain": f"{language}.wikipedia.org",
            "source": "Wikipedia",
            "snippet": "Richard Stallman is an American free software activist and programmer.",
            "date": "",
        }]

    monkeypatch.setattr(bridge, "_search_duckduckgo", fake_web)
    monkeypatch.setattr(bridge, "_search_wikipedia_api", fake_wikipedia)
    received = []

    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: received.append(messages) or (
            "Richard Stallman founded the GNU Project and the Free Software Foundation."
        ),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base = f"http://{host}:{port}"
        status, _, raw = _request(base + "/api/chat", {
            "model": "sifo/fixture",
            "messages": [{"role": "user", "content": "Who is Richard Stallman?"}],
            "memory_enabled": True,
            "memory_reviewed_only": True,
            "auto_web_search": True,
            "stream": False,
        })
        result = json.loads(raw)
        assert status == 200
        assert result["sifo"]["answer_orchestration"]["intent"] == "person"
        assert result["sifo"]["coordinator"]["decision"] == "web_fallback"
        assert result["sifo"]["coordinator"]["web_search_attempted"] is True
        assert result["sifo"]["coordinator"]["web_source_count"] >= 1
        assert result["sifo"]["answer_verification"]["status"] == "no_references"
        assert result["sifo"]["coordinator"]["plan_steps"][-1]["step"] == "native_inference"
        assert len(result["sifo"]["web_sources"]) >= 1
        assert {call[0] for call in calls} == {"web", "wikipedia"}

        turn_context = "\n".join(
            message["content"] for message in received[0] if message["role"] == "user"
        )
        assert "[SIFO COORDINATOR EVIDENCE" in turn_context
        assert "Search snippets are not full-page verification" in turn_context

        route_id = result["sifo"]["answer_orchestration"]["route_id"]
        status, _, raw = _request(
            base + "/api/answer-orchestration/feedback",
            {"route_id": route_id, "outcome": "helpful", "tag": "accuracy"},
        )
        assert status == 201
        assert json.loads(raw)["recorded"] is True

        try:
            status, _, raw = _request(
                base + "/api/answer-orchestration/feedback",
                {"route_id": route_id, "outcome": "needs_work", "tag": "sources"},
            )
        except urllib.error.HTTPError as exc:
            status = exc.code
            raw = exc.read().decode("utf-8", errors="replace")
        assert status == 409

        status, _, raw = _request(base + "/api/answer-orchestration")
        stats = json.loads(raw)["answer_orchestration"]
        assert status == 200
        assert stats["coordinator"]["runs_recorded"] == 1
        assert stats["coordinator"]["web_search_attempted"] == 1
        assert stats["coordinator"]["average_latency_ms"] >= 0
        assert stats["coordinator"]["p95_latency_ms"] >= 0
        assert stats["coordinator"]["feedback"] == {
            "total": 1, "helpful": 1, "needs_work": 0,
        }
        assert stats["coordinator"]["feedback_by_tag"] == {"accuracy": 1}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_native_chat_coordinator_keeps_private_code_diagnostics_off_web(
    tmp_path, monkeypatch
):
    import sifo.runtime.ollama_native_bridge as bridge

    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))
    calls = []
    monkeypatch.setattr(
        bridge, "_search_duckduckgo",
        lambda *args, **kwargs: calls.append(args) or [],
    )
    monkeypatch.setattr(
        bridge, "_search_wikipedia_api",
        lambda *args, **kwargs: calls.append(args) or [],
    )
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=lambda model, messages, options: "Check the local traceback and reproduce the failure.",
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(f"http://{host}:{port}/api/chat", {
            "model": "sifo/fixture",
            "messages": [{
                "role": "user",
                "content": "Fix this Python traceback in my local project: password=do-not-send",
            }],
            "memory_enabled": True,
            "memory_reviewed_only": True,
            "auto_web_search": True,
            "stream": False,
        })
        result = json.loads(raw)
        assert status == 200
        assert result["sifo"]["coordinator"]["web_search_planned"] is False
        assert result["sifo"]["coordinator"]["web_search_attempted"] is False
        assert calls == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)



def test_orchestration_guidance_passes_the_full_planner_contract_with_a_hard_cap():
    from sifo.runtime.ollama_native_bridge import (
        _MAX_PLANNER_GUIDANCE_CHARS,
        _compact_orchestration_guidance,
    )

    planner_contract = "[GIT-VERSIONED FAMILY FORMAT]\n" + ("x" * 100_000)
    guidance = _compact_orchestration_guidance(
        {
            "intent": "person",
            "follow_up": True,
            "guidance": planner_contract,
        },
        {"evidence_status": "partial", "guidance": "y" * 100_000},
    )

    assert len(guidance) < _MAX_PLANNER_GUIDANCE_CHARS + 1_000
    assert "[GIT-VERSIONED FAMILY FORMAT]" in guidance
    assert "x" * 100 in guidance
    assert "x" * (_MAX_PLANNER_GUIDANCE_CHARS + 1) not in guidance
    assert "benign public biography" in guidance
    assert "Resolve references using the conversation history" in guidance
    assert "state evidence gaps" in guidance
    assert "y" * 100 not in guidance


def test_post_generation_format_audit_accepts_a_structured_biography():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    answer = (
        "# Richard Stallman\n\n"
        "Richard Stallman is a programmer and free-software activist known for initiating "
        "the GNU Project and helping establish the Free Software Foundation. His work shaped "
        "the free-software movement and influenced software licensing practices.\n\n"
        "| Field | Details |\n|---|---|\n"
        "| Occupation | Programmer and free-software activist |\n"
        "| Known for | GNU Project and free-software advocacy |\n\n"
        '<nav align="right">\n'
        "| Contents | Sections |\n|---|---|\n"
        "| [Background](#background-and-early-life) | [Career](#career) |\n"
        "| [Work](#major-work-and-contributions) | [Legacy](#influence-and-legacy) |\n"
        "| [Sources](#sources-and-limitations) | — |\n"
        "</nav>\n\n"
        "## Background and early life\n\n"
        "This section describes his education, early computing work, and the historical "
        "context in which he began the GNU Project. Claims should be tied to evidence.\n\n"
        "## Career\n\n"
        "This section explains his software development and advocacy work over time.\n\n"
        "## Major work and contributions\n\n"
        "This section explains the GNU system, the GNU General Public License, and the "
        "institutional role of the Free Software Foundation, distinguishing each contribution.\n\n"
        "## Influence and legacy\n\n"
        "This section discusses the lasting influence of free-software philosophy and "
        "distinguishes interpretation from directly documented facts.\n\n"
        "## Sources and limitations\n\n"
        "Only supplied references are cited; unresolved facts remain qualified."
    )
    result = _verify_answer_format(
        answer,
        {"intent": "person", "variation": {"depth": "balanced"}},
    )

    assert result["status"] == "passed"
    assert result["has_title"] is True
    assert result["heading_count"] == 6
    assert result["warnings"] == []



def test_post_generation_format_audit_flags_missing_biography_structure():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    answer = " ".join(
        ["Richard Stallman is a programmer and free-software activist."] * 8
    )
    result = _verify_answer_format(
        answer,
        {"intent": "person", "variation": {"depth": "balanced"}},
    )

    assert result["status"] == "review_required"
    assert "missing_canonical_title" in result["warnings"]
    assert "missing_section_headings" in result["warnings"]


def test_post_generation_format_audit_detects_unclosed_code_and_heading_skips():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    fence = chr(96) * 3
    result = _verify_answer_format(
        "# Example\n\n### Skipped level\n\n" + fence + "python\nprint('hello')",
        {"intent": "programming"},
    )

    assert result["status"] == "review_required"
    assert "heading_level_skip" in result["warnings"]
    assert "unclosed_code_fence" in result["warnings"]


def test_post_generation_format_audit_does_not_wrap_translation_in_article_rules():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    result = _verify_answer_format(
        "Ini adalah terjemahan yang mempertahankan makna dan susunan teks sumber.",
        {"intent": "translation"},
    )

    assert result["status"] == "passed"
    assert result["warnings"] == []


def test_post_generation_format_audit_marks_cancelled_output_incomplete():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    result = _verify_answer_format(
        "A partial answer that was interrupted.",
        {"intent": "factual"},
        complete=False,
    )

    assert result["status"] == "incomplete"



def test_compact_orchestration_guidance_preserves_wikipro_at_low_token_cost():
    guidance = _compact_orchestration_guidance(
        {
            "intent": "person",
            "format_profile": "wikipro",
            "follow_up": False,
            "variation": {"depth": "balanced"},
            "guidance": "A much longer legacy planner contract that should not be copied.",
        },
        {"evidence_status": "web_page_extracts_available"},
    )
    assert "WIKIPRO" in guidance
    assert "two-column facts table" in guidance
    assert "Background and early life, Career, Major work and contributions, Influence and legacy" in guidance
    assert "sources and information limitations" in guidance.lower()
    assert len(guidance) < 1_300
    assert len(guidance) < 1_300


def test_compact_person_follow_up_stays_fast_and_does_not_force_wikipro():
    from sifo.runtime.ollama_native_bridge import _plan_requires_wikipro

    plan = {
        "intent": "person",
        "format_profile": "compact",
        "follow_up": True,
        "variation": {"depth": "brief"},
    }
    guidance = _compact_orchestration_guidance(
        plan, {"evidence_status": "insufficient"}
    )
    assert _plan_requires_wikipro(plan) is False
    assert "FAST ANSWER" in guidance
    assert "1–3 short paragraphs" in guidance
    assert "WIKIPRO BIOGRAPHY FORMAT" not in guidance
    assert "two-column facts table" not in guidance
    assert "Resolve references using the conversation history" in guidance
    assert "No relevant evidence was retrieved" in guidance


def test_explicit_wikipro_route_keeps_professional_article_contract():
    from sifo.runtime.ollama_native_bridge import _plan_requires_wikipro

    plan = {"intent": "definition", "format_profile": "wikipro"}
    guidance = _compact_orchestration_guidance(
        plan, {"evidence_status": "partial"}
    )
    assert _plan_requires_wikipro(plan) is True
    assert "WIKIPRO ARTICLE FORMAT" in guidance
    assert "direct-answer lead" in guidance
    assert "250–500 words" in guidance



def test_compact_orchestration_guidance_keeps_specialist_contracts_concise():
    from sifo.runtime.ollama_native_bridge import _compact_orchestration_guidance

    cases = [
        ("place", "stable geographic facts"),
        ("cause", "primary causes"),
        ("recommendation", "decision criteria"),
        ("definition", "Define the concept"),
        ("summary", "central meaning"),
        ("analysis", "sourced facts"),
        ("math", "arithmetic and units"),
        ("creative", "creative brief"),
    ]
    for intent, expected in cases:
        guidance = _compact_orchestration_guidance(
            {"intent": intent, "variation": {"depth": "balanced"}},
            {"evidence_status": "partial"},
        )
        assert expected.lower() in guidance.lower()
        assert "state evidence gaps" in guidance
        assert len(guidance) < 1_200



def test_wikipro_format_audit_requires_a_right_side_table_of_contents_and_valid_anchors():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    plan = {
        "intent": "person",
        "format_profile": "wikipro",
        "variation": {"depth": "balanced"},
    }
    body = (
        "This article contains enough descriptive context to activate the extended WikiPro layout audit, "
        "with clear prose, accurate terminology, carefully attributed facts, and distinct background, "
        "career, contribution, and legacy sections; its purpose is to test that each item in the right-side "
        "contents navigation resolves to a real heading and that the table layout remains compact, responsive, "
        "and readable on wide and narrow screens. "
        "The final section records supplied sources and limitations, while earlier sections preserve the "
        "requested topic structure, explain the evidence scope, and distinguish documented information from "
        "interpretation rather than treating the format check as proof of factual accuracy."
    )
    valid = (
        "# Example Person\n\n"
        + body + "\n\n"
        + "| Aspek | Informasi |\n|---|---|\n| Bidang | Contoh |\n\n"
        + '<nav align="right">\n'
        + "| Daftar isi | Bagian |\n|---|---|\n"
        + "| [Latar belakang](#latar-belakang) | [Karier](#karier) |\n"
        + "| [Kontribusi](#kontribusi) | [Warisan](#warisan) |\n"
        + "| [Sumber](#sumber-dan-batasan) | — |\n"
        + "</nav>\n\n"
        + "## Latar belakang\n\nRiwayat yang didukung sumber.\n\n"
        + "## Karier\n\nPerjalanan karier yang didukung sumber.\n\n"
        + "## Kontribusi\n\nKarya dan kontribusi yang relevan.\n\n"
        + "## Warisan\n\nPengaruh dan batasan penilaian.\n\n"
        + "## Sumber dan batasan\n\nSumber yang disediakan dan batasan bukti."
    )
    result = _verify_answer_format(valid, plan)
    assert result["status"] == "passed"
    assert result["table_of_contents_required"] is True
    assert result["table_of_contents_rows"] == 5
    assert result["checks"]["wikipro_table_of_contents_links_resolve"] is True

    missing = valid.replace(
        '<nav align="right">\n| Daftar isi | Bagian |\n|---|---|\n'
        + "| [Latar belakang](#latar-belakang) | [Karier](#karier) |\n"
        + "| [Kontribusi](#kontribusi) | [Warisan](#warisan) |\n"
        + "| [Sumber](#sumber-dan-batasan) | — |\n</nav>\n\n",
        "",
    )
    missing_result = _verify_answer_format(missing, plan)
    assert missing_result["status"] == "review_required"
    assert "missing_wikipro_table_of_contents" in missing_result["warnings"]

    broken = valid.replace("#karier", "#karir-tidak-ada")
    broken_result = _verify_answer_format(broken, plan)
    assert broken_result["status"] == "review_required"
    assert "broken_wikipro_table_of_contents_links" in broken_result["warnings"]




def test_wikipro_audit_is_mandatory_for_every_article_intent_even_when_brief():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    for intent in (
        "person", "place", "cause", "troubleshooting", "how_to",
        "comparison", "recommendation", "definition", "summary", "analysis", "factual",
    ):
        result = _verify_answer_format(
            "A brief article without the required Markdown template.",
            {"intent": intent, "format_profile": "wikipro", "variation": {"depth": "brief"}},
        )
        assert result["format_profile"] == "wikipro"
        assert result["status"] == "review_required"
        assert "missing_wikipro_facts_table" in result["warnings"]
        assert "missing_wikipro_table_of_contents" in result["warnings"]



def test_wikipro_retry_requires_contents_links_for_substantial_biography():
    answer = (
        "# Example Person\n\n"
        + "Example Person is a researcher whose documented work is described in the supplied references. "
        + "This article separates verified career information from broader influence claims and records "
        + "where the available source material remains incomplete.\n\n"
        + "| Field | Details |\n|---|---|\n| Work | Example |\n\n"
        + "## Background\nThe available sources do not establish reliable details about early life or education, "
        + "so no dates, family details, or qualifications are inferred.\n\n"
        + "## Career\nThe documented career record is limited to the work described in the supplied reference; "
        + "additional roles and dates are not assumed.\n\n"
        + "## Contributions\nThe cited material identifies the work associated with this subject, but does not "
        + "provide enough detail to attribute further projects or awards.\n\n"
        + "## Legacy\nThe long-term influence cannot be assessed from the available source alone, and broader "
        + "impact claims remain qualified rather than presented as established facts.\n\n"
        + "## Sources and limitations\nOnly supplied source material is considered; independent corroboration "
        + "and a complete chronology remain unavailable."
    )
    assert _person_answer_needs_retry(answer, require_wikipro=True)
    answer_with_toc = answer.replace(
        "## Background",
        '<nav align="right">\n'
        "| Contents | Sections |\n|---|---|\n"
        "| [Background](#background) | [Career](#career) |\n"
        "| [Contributions](#contributions) | [Legacy](#legacy) |\n"
        "| [Sources](#sources-and-limitations) | — |\n"
        "</nav>\n\n## Background",
    )
    assert not _person_answer_needs_retry(answer_with_toc, require_wikipro=True)

def test_wikipro_audit_applies_to_explicit_article_drafts_with_writing_intent():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    result = _verify_answer_format(
        "A draft article without the required WikiPro shell.",
        {
            "intent": "writing",
            "format_profile": "wikipro",
            "variation": {"depth": "brief"},
        },
    )
    assert result["format_profile"] == "wikipro"
    assert result["status"] == "review_required"
    assert "missing_wikipro_facts_table" in result["warnings"]
    assert "missing_wikipro_table_of_contents" in result["warnings"]

def test_native_generate_streams_wikipro_tokens_without_retry_or_buffering():
    calls = []
    draft = "GNU is a free-software operating-system project."

    def executor(model, messages, options):
        calls.append(messages)
        callback = options.get("_sifo_token_callback")
        assert callable(callback)
        callback("GNU is a free-software ")
        callback("operating-system project.")
        return draft

    executor.supports_sifo_control = True
    server = create_native_ollama_server(
        "127.0.0.1", 0,
        models={"fixture": {"name": "sifo/fixture"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        status, _, raw = _request(
            f"http://{host}:{port}/api/generate",
            {
                "request_id": "generate-wikipro-stream-001",
                "model": "sifo/fixture",
                "prompt": "What is GNU?",
                "stream": True,
                "options": {"num_predict": 128},
            },
        )
        frames = [json.loads(line) for line in raw.decode().splitlines() if line]
        streamed = "".join(str(item.get("response") or "") for item in frames)
        assert status == 200
        assert len(calls) == 1
        assert streamed == "GNU is a free-software operating-system project."
        assert frames[-1]["done"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.parametrize(
    ("intent", "query"),
    [
        ("person", "Who is Ada Lovelace?"),
        ("person", "Siapa Ada Lovelace?"),
        ("place", "Where is Mount Fuji?"),
        ("cause", "Why does Vulkan use command buffers?"),
        ("troubleshooting", "Fix a Vulkan device-lost error"),
        ("how_to", "How do I verify a Vulkan driver?"),
        ("comparison", "Compare Vulkan and OpenGL"),
        ("recommendation", "Which Vulkan validation option should I use?"),
        ("definition", "What is Vulkan compute?"),
        ("summary", "Summarize Vulkan's compute pipeline"),
        ("analysis", "Analyze Vulkan memory management"),
        ("factual", "What is the Vulkan API?"),
        ("writing", "Write a short article about WikiPro"),
    ],
)
def test_wikipro_evidence_limited_fallback_passes_the_full_structure_audit(intent, query):
    from sifo.runtime.ollama_native_bridge import (
        _verify_answer_format,
        _wikipro_article_fallback,
    )

    article = _wikipro_article_fallback("", query, intent)
    audit = _verify_answer_format(
        article,
        {"intent": intent, "format_profile": "wikipro"},
    )
    assert audit["status"] == "passed", audit["warnings"]
    assert audit["checks"]["canonical_title_present_when_required"] is True
    assert audit["checks"]["wikipro_facts_table_present_when_required"] is True
    assert audit["checks"]["wikipro_table_of_contents_links_resolve"] is True



def test_small_system_and_route_guidance_keep_prompt_budget_compact():
    from sifo.runtime.ollama_native_bridge import (
        _SIFO_CHAT_SYSTEM_GUIDANCE,
        _compact_orchestration_guidance,
    )

    route = _compact_orchestration_guidance(
        {"intent": "definition", "format_profile": "wikipro"},
        {"evidence_status": "not_assessed"},
    )
    assert len(_SIFO_CHAT_SYSTEM_GUIDANCE) < 800
    assert len(route) < 700


def test_gnu_linux_questions_receive_canonical_terminology_context():
    from sifo.runtime.ollama_native_bridge import _domain_accuracy_guidance

    guidance = _domain_accuracy_guidance("What is GNU/Linux?")
    assert "Richard Stallman in 1983" in guidance
    assert "Linus Torvalds in 1991" in guidance
    assert "GNU/Linux" in guidance
    assert "Linux Foundation are distinct organizations" in guidance
    assert _domain_accuracy_guidance("What is Python?") == ""



def test_wikipro_auto_retry_is_off_by_default_and_never_used_for_streaming(monkeypatch):
    from sifo.runtime.ollama_native_bridge import _wikipro_auto_retry_enabled

    plan = {"intent": "definition", "format_profile": "wikipro"}
    monkeypatch.delenv("SIFO_WIKIPRO_AUTO_RETRY", raising=False)
    assert not _wikipro_auto_retry_enabled(
        "/api/chat", {"stream": False}, plan
    )
    monkeypatch.setenv("SIFO_WIKIPRO_AUTO_RETRY", "1")
    assert _wikipro_auto_retry_enabled(
        "/api/chat", {"stream": False}, plan
    )
    assert not _wikipro_auto_retry_enabled(
        "/api/chat", {"stream": True}, plan
    )


def _wikipro_unicode_regression_article(nav_rows: str) -> str:
    section = (
        "This section records the information available in the supplied material. "
        "It separates documented context from details that remain unresolved and "
        "does not turn the structural test into a claim of factual verification."
    )
    return (
        "# Straße\n\n"
        "This article provides a compact structural regression fixture. "
        "A second sentence explains that headings may contain Unicode and repeat.\n\n"
        "| Field | Details |\n|---|---|\n| Scope | Unicode and duplicate heading anchors |\n\n"
        '<nav align="right">\n'
        "| Contents | Section |\n|---|---|\n"
        + nav_rows
        + "\n</nav>\n\n"
        "## Straße\n\n" + section + "\n\n"
        "## ＡＢＣ\n\n" + section + "\n\n"
        "## ＡＢＣ\n\n" + section + "\n\n"
        "## Déjà vu & 日本語\n\n" + section + "\n\n"
        "## Sources and limitations\n\n" + section
    )


def test_wikipro_audit_matches_browser_unicode_and_duplicate_heading_ids():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    article = _wikipro_unicode_regression_article(
        "| 01 | [Name](#straße-1) |\n"
        "| 02 | [Full width](#abc) |\n"
        "| 03 | [Repeated](#abc-1) |\n"
        "| 04 | [Mixed language](#déjà-vu-日本語) |\n"
        "| 05 | [Sources](#sources-and-limitations) |"
    )
    result = _verify_answer_format(article, {
        "intent": "definition",
        "format_profile": "wikipro",
    })
    assert result["status"] == "passed", result["warnings"]
    assert result["table_of_contents_rows"] == 5
    assert result["checks"]["wikipro_table_of_contents_links_resolve"] is True


def test_wikipro_audit_rejects_out_of_order_or_duplicate_toc_anchors():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    correct = (
        "| 01 | [Name](#straße-1) |\n"
        "| 02 | [Full width](#abc) |\n"
        "| 03 | [Repeated](#abc-1) |\n"
        "| 04 | [Mixed language](#déjà-vu-日本語) |\n"
        "| 05 | [Sources](#sources-and-limitations) |"
    )
    swapped = correct.replace(
        "| 01 | [Name](#straße-1) |\n| 02 | [Full width](#abc) |",
        "| 01 | [Full width](#abc) |\n| 02 | [Name](#straße-1) |",
    )
    duplicate = correct.replace("#abc-1", "#abc")
    for nav_rows in (swapped, duplicate):
        result = _verify_answer_format(
            _wikipro_unicode_regression_article(nav_rows),
            {"intent": "definition", "format_profile": "wikipro"},
        )
        assert result["status"] == "review_required"
        assert "broken_wikipro_table_of_contents_links" in result["warnings"]


def test_wikipro_audit_ignores_fake_headings_tables_and_nav_inside_backtick_and_tilde_fences():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    section = (
        "The section contains enough descriptive material to distinguish the real "
        "article from a fenced code example. It also records the limits of the "
        "available context without inventing factual claims."
    )
    for fence in ("```", "~~~"):
        article = (
            "# Article with code examples\n\n"
            "This article describes the real sections and their evidence. "
            "A second sentence distinguishes rendered headings from code samples.\n\n"
            "| Field | Details |\n|---|---|\n| Fixture | Real facts table |\n\n"
            + fence + "markdown\n"
            + "| Fake | Table |\n|---|---|\n| Not | Facts |\n"
            + '<nav align="right">\n'
            + "| Fake | Contents |\n|---|---|\n"
            + "| [Fake](#fake) | [Fake](#fake-two) |\n"
            + "</nav>\n"
            + "## Fake heading\n"
            + fence + "\n\n"
            + "## Background\n\n" + section + "\n\n"
            + "## Key details\n\n" + section + "\n\n"
            + "## Significance\n\n" + section + "\n\n"
            + "## Sources and limitations\n\n" + section
        )
        result = _verify_answer_format(article, {
            "intent": "definition",
            "format_profile": "wikipro",
        })
        assert result["status"] == "review_required"
        assert "missing_wikipro_table_of_contents" in result["warnings"]
        assert "missing_wikipro_sections" not in result["warnings"]
        assert result["table_of_contents_rows"] == 0


def test_wikipro_audit_does_not_accept_a_facts_table_or_toc_after_the_first_section():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    article = (
        "# Article with misplaced contents\n\n"
        "This article describes the subject with a complete introductory statement. "
        "A second sentence establishes the scope before the sections begin.\n\n"
        "## Background\n\n"
        "The first section is present before the facts table and contents block.\n\n"
        "| Field | Details |\n|---|---|\n| Subject | Misplaced table |\n\n"
        '<nav align="right">\n'
        "| Contents | Section |\n|---|---|\n"
        "| 01 | [Background](#background) |\n"
        "| 02 | [Details](#details) |\n"
        "| 03 | [Sources](#sources-and-limitations) |\n"
        "| 04 | [Significance](#significance) |\n"
        "</nav>\n\n"
        "## Details\n\nThe second section.\n\n"
        "## Significance\n\nThe third section.\n\n"
        "## Sources and limitations\n\nThe final section."
    )
    result = _verify_answer_format(article, {
        "intent": "definition",
        "format_profile": "wikipro",
    })
    assert result["status"] == "review_required"
    assert "missing_wikipro_table_of_contents" in result["warnings"]
    assert "wikipro_facts_table_not_before_toc" in result["warnings"]


def test_wikipro_audit_bounds_an_unclosed_nav_before_the_first_h2():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    article = (
        "# Article with incomplete nav\n\n"
        "This article includes a lead with enough context for the structure test. "
        "A second sentence clarifies where the article begins.\n\n"
        "| Field | Details |\n|---|---|\n| Status | Table before navigation |\n\n"
        '<nav align="right">\n'
        "| Contents | Section |\n|---|---|\n"
        "| 01 | [Background](#background) |\n\n"
        "## Background\n\nThe background section remains visible and is not part of the nav.\n\n"
        "## Key details\n\nThe key details section remains visible.\n\n"
        "## Significance\n\nThe significance section remains visible.\n\n"
        "## Sources and limitations\n\nThe final section records evidence limitations."
    )
    result = _verify_answer_format(article, {
        "intent": "definition",
        "format_profile": "wikipro",
    })
    assert result["status"] == "review_required"
    assert result["heading_count"] == 5
    assert "missing_wikipro_table_of_contents" in result["warnings"]
    assert "missing_wikipro_sections" not in result["warnings"]


def test_wikipro_fallback_ignores_fake_titles_tables_and_nav_inside_fenced_code():
    from sifo.runtime.ollama_native_bridge import _wikipro_article_fallback

    fence = chr(96) * 3
    answer = (
        fence + "markdown\n"
        "# Fake code title\n"
        "| Fake | Facts |\n|---|---|\n| Fake | Row |\n"
        '<nav align="right">\n'
        "| Fake | Contents |\n|---|---|\n"
        "| [Fake](#fake) | [Fake](#fake-two) |\n"
        "</nav>\n"
        + fence + "\n\n"
        "# Actual article title\n\n"
        "The actual article begins with a sentence grounded in the supplied context. "
        "A second sentence states the subject and the limits of the available material."
    )
    fallback = _wikipro_article_fallback(
        answer, "Explain the actual article title", "definition"
    )
    assert fallback.startswith("# Actual article title")
    assert "Fake code title" not in fallback
    assert "Fake Facts" not in fallback
    assert "[Fake](#fake)" not in fallback
    assert "| Subject | Actual article title |" in fallback
