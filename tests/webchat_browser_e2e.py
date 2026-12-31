"""Deterministic Chromium E2E for Web Chat's real frontend streaming lifecycle.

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
        if self.path.startswith("/api/web-search?"):
            started = getattr(self.server, "search_started", None)
            release = getattr(self.server, "search_release", None)
            if started is not None:
                started.set()
            if release is not None:
                release.wait(timeout=10)
            self._json(200, {
                "source": "duckduckgo",
                "provider": "Browser E2E search",
                "results": [{
                    "title": "SIFO native web chat",
                    "url": "https://example.org/sifo",
                    "snippet": "Search result retained in the original conversation.",
                    "source": "Example",
                    "domain": "example.org",
                }],
                "page": 1,
                "has_more": False,
            })
            return
        self._json(200, {"known": False, "ready": True})

    def do_POST(self):
        if self.path != "/api/chat":
            self._json(404, {"error": "not found"})
            return
        size = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(size) or b"{}")
        requests = getattr(self.server, "chat_requests", None)
        if requests is not None:
            requests.append(request)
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


def test_chromium_new_chat_after_direct_search_keeps_search_in_original_conversation():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    server = _WebChatE2EServer(("127.0.0.1", 0), _WebChatE2EHandler)
    server.chat_requests = []
    server.search_started = threading.Event()
    server.search_release = threading.Event()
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
                        autoSaveSearchSources: false,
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

                page.locator("#prompt").fill("search web for SIFO New Chat regression")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                assert server.search_started.wait(timeout=10), "direct web search did not reach the test server"
                expect(page.locator("#stop")).to_be_visible(timeout=10000)

                # New Chat must remain usable while the previous search is still
                # running. It must also clear unsent composer state, without
                # cancelling or moving the previous search.
                page.locator("#prompt").fill("unsent draft from the previous chat")
                page.locator("#fileInput").set_input_files({
                    "name": "unsent-note.txt",
                    "mimeType": "text/plain",
                    "buffer": b"must not leak into the new chat",
                })
                expect(page.locator("#pendingFiles")).to_be_visible()
                page.locator("#new").click()
                expect(page.locator("#welcome")).to_be_visible(timeout=10000)
                expect(page.locator("#prompt")).to_have_value("")
                expect(page.locator("#pendingFiles")).to_be_hidden()
                during_search = page.evaluate(
                    """() => ({
                        active: localStorage.getItem("sifo-webchat-active-v1"),
                        chats: JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")
                    })"""
                )
                first_new_id = during_search["active"]
                assert first_new_id
                assert len(during_search["chats"]) == 2
                original = next(chat for chat in during_search["chats"] if chat["id"] != first_new_id)
                assert any(message.get("directSearch") for message in original["messages"])

                server.search_release.set()
                expect(page.locator("#send")).to_be_visible(timeout=10000)
                page.wait_for_function(
                    """() => {
                        const chats = JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]");
                        return chats.some(chat => chat.messages.some(message => message.role === "web_search"));
                    }""",
                    timeout=10000,
                )
                after_search = page.evaluate(
                    """() => ({
                        active: localStorage.getItem("sifo-webchat-active-v1"),
                        chats: JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")
                    })"""
                )
                assert after_search["active"] == first_new_id
                original = next(chat for chat in after_search["chats"] if chat["id"] != first_new_id)
                assert any(message.get("role") == "web_search" for message in original["messages"])
                assert any(message.get("role") == "user" and message.get("directSearch") for message in original["messages"])

                # Also exercise the reported sequence literally: after search has
                # completed, click New Chat again and send a real chat request.
                page.locator("#new").click()
                expect(page.locator("#welcome")).to_be_visible(timeout=10000)
                new_state = page.evaluate(
                    """() => ({
                        active: localStorage.getItem("sifo-webchat-active-v1"),
                        chats: JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")
                    })"""
                )
                new_chat_id = new_state["active"]
                assert new_chat_id and new_chat_id != first_new_id
                new_chat = next(chat for chat in new_state["chats"] if chat["id"] == new_chat_id)
                assert new_chat["messages"] == []

                page.locator("#prompt").fill("Explain SIFO in one concise sentence.")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                assistant = page.locator("#messages .msg.assistant .text").last
                expect(assistant).to_be_visible(timeout=10000)
                expect(assistant).to_have_text(
                    "GNU/Linux is a free and open-source operating system.",
                    timeout=10000,
                )
                page.wait_for_function(
                    """() => {
                        const active = localStorage.getItem("sifo-webchat-active-v1");
                        const chats = JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]");
                        const chat = chats.find(item => item.id === active);
                        return Boolean(chat && chat.messages.some(message =>
                            message.role === "assistant"
                            && message.streaming !== true
                            && message.content === "GNU/Linux is a free and open-source operating system."
                        ));
                    }""",
                    timeout=10000,
                )

                assert len(server.chat_requests) == 1
                chat_request = server.chat_requests[0]
                assert chat_request.get("conversation_id") == new_chat_id
                assert chat_request.get("messages") == [{
                    "role": "user",
                    "content": "Explain SIFO in one concise sentence.",
                }]

                final_state = page.evaluate(
                    """() => ({
                        active: localStorage.getItem("sifo-webchat-active-v1"),
                        chats: JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")
                    })"""
                )
                assert final_state["active"] == new_chat_id
                original = next(chat for chat in final_state["chats"] if chat["id"] not in {new_chat_id, first_new_id})
                assert any(message.get("role") == "web_search" for message in original["messages"])
                new_chat = next(chat for chat in final_state["chats"] if chat["id"] == new_chat_id)
                assert any(message.get("role") == "assistant" for message in new_chat["messages"])
                assert not any(message.get("role") == "web_search" for message in new_chat["messages"])
            finally:
                browser.close()
    finally:
        server.search_release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
