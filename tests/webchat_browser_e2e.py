"""Deterministic Chromium and Firefox E2E for Web Chat's native streaming lifecycle.

The real-model acceptance test lives in real_native_webchat_acceptance.py and is
run only after the native OLMo 3 Vulkan server is started by its dedicated CI job.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


from sifo.runtime.webchat import WEB_CHAT_HTML


class _WebChatE2EServer(ThreadingHTTPServer):
    daemon_threads = True


class _WebChatE2EHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        return

    def _json(self, status, value):
        body = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            body = WEB_CHAT_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/api/status"):
            self._json(200, {"ready": True, "backend": "Browser E2E transport"})
            return
        self._json(200, {"known": False, "ready": True})

    def do_POST(self):
        if self.path != "/api/chat":
            self._json(404, {"error": "not found"})
            return
        size = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(size) or b"{}")
        messages = request.get("messages", [])
        if not messages or messages[-1].get("role") != "user":
            self._json(400, {"error": "expected a user message"})
            return

        frames = [
            json.dumps({
                "message": {"role": "assistant", "content": "GNU/Linux "},
                "done": False,
            }).encode("utf-8") + b"\n",
            json.dumps({
                "message": {
                    "role": "assistant",
                    "content": "is a free and open-source operating system.",
                },
                "done": False,
            }).encode("utf-8") + b"\n",
            json.dumps({"done": True, "sifo": {}}).encode("utf-8") + b"\n",
        ]
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(sum(map(len, frames))))
        self.end_headers()
        for index, frame in enumerate(frames):
            self.wfile.write(frame)
            self.wfile.flush()
            if index < 2:
                # Keep each content frame observable in a separate browser paint
                # before the terminal frame lets send() finalize and re-render.
                time.sleep(0.4)


def test_chromium_streams_incrementally_and_persists_the_completed_answer():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    server = _WebChatE2EServer(("127.0.0.1", 0), _WebChatE2EHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
                page.add_init_script(
                    """localStorage.setItem("sifo-webchat-prefs-v1", JSON.stringify({
                        autoWebSearch: false,
                        memoryEnabled: false,
                        memoryReviewedOnly: true,
                        autoSaveChats: false,
                        tokens: 16,
                        temperature: 0,
                        repeatPenalty: 1.15,
                        contextTokens: 3072,
                        generationProfileVersion: 2,
                        topP: 0.95
                    }));"""
                )
                page.goto(base_url + "/", wait_until="domcontentloaded")
                status = page.evaluate(
                    "async () => await (await fetch('/api/status')).json()"
                )
                assert status.get("ready") is True, status

                page.locator("#prompt").fill(
                    "What is GNU/Linux? Answer in one concise factual sentence."
                )
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                assistant = page.locator("#messages .msg.assistant").last
                expect(assistant).to_be_visible(timeout=10000)
                live_text = assistant.locator(".text")

                page.wait_for_function(
                    """() => {
                        const nodes = document.querySelectorAll(
                            "#messages .msg.assistant .text"
                        );
                        const element = nodes[nodes.length - 1];
                        return Boolean(element && element.textContent === "GNU/Linux "
                            && element.classList.contains("stream-live"));
                    }""",
                    timeout=10000,
                )
                first_fragment = live_text.inner_text()
                assert first_fragment.strip() == "GNU/Linux"
                page.wait_for_function("""() => {
                    const bubble = document.querySelector("#messages .msg.assistant .text");
                    const counter = document.querySelector("#messages .msg.assistant .message-char-count");
                    const metric = document.querySelector("#metricGeneratedChars");
                    if (!bubble || !counter || !metric) return false;
                    const count = Array.from(new Intl.Segmenter(undefined, {granularity:"grapheme"}).segment(bubble.innerText)).length;
                    return counter.textContent === "Karakter: " + count && metric.textContent === String(count);
                }""", timeout=10000)

                page.wait_for_function(
                    """(initialText) => {
                        const nodes = document.querySelectorAll(
                            "#messages .msg.assistant .text"
                        );
                        const element = nodes[nodes.length - 1];
                        return Boolean(element && element.classList.contains("stream-live")
                            && element.innerText.length > initialText.length);
                    }""",
                    arg=first_fragment,
                    timeout=10000,
                )
                page.wait_for_function(
                    """() => {
                        const nodes = document.querySelectorAll(
                            "#messages .msg.assistant .text"
                        );
                        const element = nodes[nodes.length - 1];
                        return Boolean(element && !element.classList.contains("stream-live")
                            && element.innerText.includes("open-source operating system."));
                    }""",
                    timeout=10000,
                )

                answer_text = live_text.inner_text().strip()
                assert answer_text == (
                    "GNU/Linux is a free and open-source operating system."
                )
                page.wait_for_function("""() => {
                    const bubble = document.querySelector("#messages .msg.assistant .text");
                    const counter = document.querySelector("#messages .msg.assistant .message-char-count");
                    const metric = document.querySelector("#metricGeneratedChars");
                    if (!bubble || !counter || !metric) return false;
                    const count = Array.from(new Intl.Segmenter(undefined, {granularity:"grapheme"}).segment(bubble.innerText)).length;
                    return counter.textContent === "Karakter: " + count && metric.textContent === String(count);
                }""", timeout=10000)
                stored = page.evaluate(
                    """() => JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")"""
                )
                assistant_messages = [
                    message
                    for conversation in stored
                    for message in conversation.get("messages", [])
                    if message.get("role") == "assistant"
                ]
                assert assistant_messages, "assistant response was not persisted"
                assert assistant_messages[-1].get("content", "").strip() == answer_text
                assert assistant_messages[-1].get("streaming") is not True

                page.reload(wait_until="domcontentloaded")
                persisted = page.locator("#messages .msg.assistant .text").last
                expect(persisted).to_be_visible(timeout=10000)
                expect(persisted).to_have_text(answer_text, timeout=10000)
                reloaded_count = page.locator("#messages .msg.assistant .message-char-count")
                expect(reloaded_count).to_have_text("Karakter: " + str(len(answer_text)), timeout=10000)
                expect(page.locator("#metricGeneratedChars")).to_have_text(str(len(answer_text)), timeout=10000)
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)



def test_firefox_reads_native_bridge_chunked_chat_stream_to_completion(monkeypatch, tmp_path):
    """Exercise the production chunked NDJSON bridge with Firefox's Fetch reader."""
    import playwright.sync_api as playwright_api
    from sifo.runtime import ollama_native_bridge as bridge

    answer = "GNU/Linux is a free and open-source operating system."
    monkeypatch.setenv("SIFO_HOME", str(tmp_path / "sifo-home"))

    class DisabledCoordinator:
        def coordinate(self, *_args, **_kwargs):
            raise RuntimeError("Coordinator is intentionally bypassed in this transport test.")

        def route(self, *_args, **_kwargs):
            raise RuntimeError("Routing is intentionally bypassed in this transport test.")

    monkeypatch.setattr(bridge, "_get_answer_coordinator", lambda: DisabledCoordinator())
    monkeypatch.setattr(bridge, "_get_answer_orchestrator", lambda: DisabledCoordinator())
    monkeypatch.setattr(bridge, "_load_conversation_turn_contexts", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(bridge, "_store_conversation_turn_contexts", lambda *_args, **_kwargs: None)

    def executor(_model_id, _messages, options):
        callback = options.get("_sifo_token_callback")
        assert callable(callback), "the native bridge must provide its streaming callback"
        callback("GNU/Linux ")
        time.sleep(0.25)
        callback("is a free and open-source operating system.")
        return answer

    executor.supports_sifo_control = True
    server = bridge.create_native_ollama_server(
        "127.0.0.1",
        0,
        models={"fixture": {"name": "sifo/olmo3:stage4"}},
        executor=executor,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    page_errors = []

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.firefox.launch()
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.add_init_script(
                    """localStorage.setItem("sifo-webchat-prefs-v1", JSON.stringify({
                        autoWebSearch: false,
                        memoryEnabled: false,
                        memoryReviewedOnly: true,
                        autoSaveChats: false,
                        tokens: 64,
                        temperature: 0,
                        repeatPenalty: 1.15,
                        contextTokens: 3072,
                        generationProfileVersion: 2,
                        topP: 0.95
                    }));"""
                )
                page.goto(base_url + "/", wait_until="domcontentloaded")
                status = page.evaluate(
                    "async () => await (await fetch('/api/status')).json()"
                )
                assert status.get("ready") is True, status

                page.locator("#prompt").fill("What is GNU/Linux?")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                page.wait_for_function(
                    """() => {
                        const nodes = document.querySelectorAll("#messages .msg.assistant .text");
                        const element = nodes[nodes.length - 1];
                        return Boolean(element
                            && element.classList.contains("stream-live")
                            && element.textContent === "GNU/Linux ");
                    }""",
                    timeout=10000,
                )
                page.wait_for_function(
                    """(expected) => {
                        const nodes = [...document.querySelectorAll("#messages .msg.assistant .text")];
                        return nodes.some(element =>
                            !element.classList.contains("stream-live")
                            && element.textContent.trim() === expected
                        );
                    }""",
                    arg=answer,
                    timeout=15000,
                )

                assistant_texts = page.locator(
                    "#messages .msg.assistant .text"
                ).all_inner_texts()
                assert answer in assistant_texts, assistant_texts
                assert not any("Request failed:" in text for text in assistant_texts), assistant_texts
                assert not any("Error in input stream" in text for text in assistant_texts), assistant_texts

                stored = page.evaluate(
                    """() => JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")"""
                )
                assistant_messages = [
                    message
                    for conversation in stored
                    for message in conversation.get("messages", [])
                    if message.get("role") == "assistant"
                ]
                assert len(assistant_messages) == 1, assistant_messages
                assert assistant_messages[0].get("content") == answer
                assert assistant_messages[0].get("streaming") is not True
                assert not page_errors, page_errors
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
