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


class _WikiProFixtureHandler(_WebChatE2EHandler):
    """Serve deterministic Markdown fixtures through the real browser chat UI."""

    response_markdowns: list[str] = []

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
        if not type(self).response_markdowns:
            self._json(500, {"error": "no WikiPro fixture response configured"})
            return
        markdown = type(self).response_markdowns.pop(0)
        self._json(200, {
            "message": {"role": "assistant", "content": markdown},
            "done": True,
            "sifo": {
                "answer_orchestration": {
                    "intent": "definition",
                    "label": "WikiPro deterministic fixture",
                }
            },
        })


def _wikipro_test_page(page):
    page.add_init_script(
        """localStorage.setItem("sifo-webchat-prefs-v1", JSON.stringify({
            autoWebSearch: false,
            memoryEnabled: false,
            memoryReviewedOnly: true,
            autoSaveChats: false,
            tokens: 128,
            temperature: 0,
            repeatPenalty: 1.15,
            contextTokens: 3072,
            generationProfileVersion: 2,
            topP: 0.95
        }));"""
    )


def _submit_fixture_prompt(page, prompt):
    from playwright.sync_api import expect

    page.locator("#prompt").fill(prompt)
    page.locator("#form").evaluate("(form) => form.requestSubmit()")
    answer = page.locator("#messages .msg.assistant .text").last
    expect(answer).to_be_visible(timeout=10000)
    expect(answer).not_to_have_class("text stream-live", timeout=10000)
    return answer


def test_chromium_builds_unicode_wikipro_toc_without_mutating_conversation_context():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    article = """# 東京とCafé

This article provides a concise introduction to a Unicode subject. A second sentence describes the scope of the reference article.

| Field | Details |
|---|---|
| Scope | Unicode heading and anchor regression |

## はじめに

The opening section.

## はじめに

The repeated heading remains a separate section.

## Déjà vu & 日本語

The mixed-language heading.

## Straße

The sharp-s heading must use browser lowercase rules.

## ＡＢＣ

The full-width heading must normalize to ASCII.

## Sources and limitations

The final section records source limits and unresolved details.

```markdown
# Fake title
## Fake heading
| Fake | Table |
|---|---|
| Not | Facts |
<nav align="right">
| Fake | Contents |
|---|---|
| [Fake](#fake) | [Fake](#fake-two) |
</nav>
```
"""
    _WikiProFixtureHandler.response_markdowns = [article]
    server = _WebChatE2EServer(("127.0.0.1", 0), _WikiProFixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    page_errors = []

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                _wikipro_test_page(page)
                page.goto(base_url + "/", wait_until="domcontentloaded")
                answer = _submit_fixture_prompt(page, "Render the Unicode WikiPro fixture.")
                nav = answer.locator("nav.wikipro-toc")
                expect(nav).to_be_visible()
                expect(answer.locator("h2")).to_have_count(6)
                expect(nav.locator("a[href^='#']")).to_have_count(6)
                assert answer.locator("nav.wikipro-toc").count() == 1
                assert nav.evaluate("(element) => getComputedStyle(element).float") == "right"

                hrefs = nav.locator("a[href^='#']").evaluate_all(
                    "links => links.map(link => link.getAttribute('href'))"
                )
                assert hrefs == [
                    "#はじめに",
                    "#はじめに-1",
                    "#déjà-vu-日本語",
                    "#straße",
                    "#abc",
                    "#sources-and-limitations",
                ], hrefs
                resolved = answer.evaluate("""root => {
                    const links = [...root.querySelectorAll("nav.wikipro-toc a[href^='#']")];
                    const headings = [...root.querySelectorAll("h2")];
                    return links.length === headings.length && links.every((link, index) => {
                        const id = decodeURIComponent(link.getAttribute("href").slice(1));
                        return id === headings[index].id
                            && root.querySelector("#" + CSS.escape(id)) === headings[index];
                    });
                }""")
                assert resolved, "every generated WikiPro link must resolve in section order"

                page.set_viewport_size({"width": 390, "height": 844})
                assert nav.evaluate("(element) => getComputedStyle(element).float") == "none"
                assert answer.evaluate(
                    "(element) => element.scrollWidth <= element.clientWidth + 1"
                ), "mobile WikiPro layout must not overflow horizontally"

                stored = page.evaluate(
                    """() => JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")"""
                )
                saved = [
                    message.get("content")
                    for chat in stored
                    for message in chat.get("messages", [])
                    if message.get("role") == "assistant"
                ]
                assert saved == [article], (
                    "the display-only TOC fallback must not rewrite saved or future AI context"
                )
                assert not page_errors, page_errors
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_chromium_preserves_valid_wikipro_nav_repairs_broken_nav_and_skips_generic_answers():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    def article(nav: str | None, *, title: str, include_facts: bool = True) -> str:
        facts = (
            "| Field | Details |\n|---|---|\n| Scope | Navigation validation |\n\n"
            if include_facts else ""
        )
        nav_text = (nav + "\n\n") if nav is not None else ""
        return (
            f"# {title}\n\n"
            "This fixture describes a stable article structure. "
            "A second sentence explains its limited verification purpose.\n\n"
            + facts + nav_text
            + "## Background\n\nBackground detail.\n\n"
            + "## Key details\n\nKey detail.\n\n"
            + "## Significance\n\nSignificance detail.\n\n"
            + "## Sources and limitations\n\nSource boundaries and remaining uncertainty."
        )

    valid_nav = (
        '<nav align="right">\n'
        "| Contents | Section |\n|---|---|\n"
        "| 01 | [Background](#background) |\n"
        "| 02 | [Key details](#key-details) |\n"
        "| 03 | [Significance](#significance) |\n"
        "| 04 | [Sources](#sources-and-limitations) |\n"
        "</nav>"
    )
    broken_nav = (
        '<nav align="right">\n'
        "- [Background](#background)\n"
        "- [Key details](#wrong-anchor)\n"
        "- [Significance](#significance)\n"
        "- [Sources](#sources-and-limitations)\n"
        "</nav>"
    )
    unclosed_nav = (
        '<nav align="right">\n'
        "| Contents | Section |\n|---|---|\n"
        "| 01 | [Background](#background) |\n"
    )
    wrapped_nav = (
        "# Navigation that swallowed a section\n\n"
        "This fixture has a complete lead before the facts table. "
        "A second sentence describes the navigation boundary regression.\n\n"
        "| Field | Details |\n|---|---|\n| Scope | Section-preserving repair |\n\n"
        "## Background\n\nBackground detail remains visible.\n\n"
        '<nav align="right">\n'
        "| Contents | Section |\n|---|---|\n"
        "| 01 | [Key details](#key-details) |\n"
        "## Key details\n\nKey detail must remain visible.\n\n"
        "</nav>\n\n"
        "## Significance\n\nSignificance detail remains visible.\n\n"
        "## Sources and limitations\n\nSource boundaries remain visible."
    )
    generic_answer = (
        "# Ordinary long answer\n\n"
        "This is an ordinary long-form response, not a WikiPro article. "
        "A second sentence gives the reader context without adding a facts table.\n\n"
        "## Background\n\nBackground.\n\n"
        "## Details\n\nDetails.\n\n"
        "## Examples\n\nExamples.\n\n"
        "## Sources and limitations\n\nA source discussion without the WikiPro facts-table contract."
    )
    _WikiProFixtureHandler.response_markdowns = [
        article(valid_nav, title="Explicit navigation article"),
        article(broken_nav, title="Broken navigation article"),
        article(unclosed_nav, title="Unclosed navigation article"),
        wrapped_nav,
        article(None, title="Ordinary long answer", include_facts=False),
        generic_answer,
    ]
    server = _WebChatE2EServer(("127.0.0.1", 0), _WikiProFixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    page_errors = []

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                _wikipro_test_page(page)
                page.goto(base_url + "/", wait_until="domcontentloaded")

                explicit = _submit_fixture_prompt(page, "Explicit fixture article.")
                explicit_nav = explicit.locator("nav.wikipro-toc")
                expect(explicit_nav).to_be_visible()
                expect(explicit_nav.locator("a[href^='#']")).to_have_count(4)
                expect(explicit_nav).to_contain_text("Contents")
                assert explicit.locator("nav.wikipro-toc").count() == 1

                repaired = _submit_fixture_prompt(page, "Broken fixture article.")
                repaired_nav = repaired.locator("nav.wikipro-toc")
                expect(repaired_nav).to_be_visible()
                expect(repaired_nav.locator("table")).to_have_count(1)
                expect(repaired_nav.locator("a[href^='#']")).to_have_count(4)
                repaired_hrefs = repaired_nav.locator("a[href^='#']").evaluate_all(
                    "links => links.map(link => link.getAttribute('href'))"
                )
                assert repaired_hrefs == [
                    "#background",
                    "#key-details",
                    "#significance",
                    "#sources-and-limitations",
                ], repaired_hrefs

                unclosed = _submit_fixture_prompt(page, "Unclosed fixture article.")
                expect(unclosed.locator("nav.wikipro-toc")).to_be_visible()
                expect(unclosed.locator("nav.wikipro-toc a[href^='#']")).to_have_count(4)
                expect(unclosed.locator("h2")).to_have_count(4)
                assert unclosed.locator("nav.wikipro-toc").count() == 1

                wrapped = _submit_fixture_prompt(page, "Wrapped fixture article.")
                expect(wrapped.locator("nav.wikipro-toc")).to_be_visible()
                expect(wrapped.locator("h2")).to_have_count(4)
                expect(wrapped).to_contain_text("Key detail must remain visible")
                expect(wrapped.locator("nav.wikipro-toc a[href^='#']")).to_have_count(4)

                ordinary = _submit_fixture_prompt(page, "Ordinary fixture answer.")
                expect(ordinary.locator("h2")).to_have_count(4)
                expect(ordinary.locator("nav.wikipro-toc")).to_have_count(0)

                generic = _submit_fixture_prompt(page, "Generic fixture answer.")
                expect(generic.locator("h2")).to_have_count(4)
                expect(generic.locator("nav.wikipro-toc")).to_have_count(0)
                assert not page_errors, page_errors
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
