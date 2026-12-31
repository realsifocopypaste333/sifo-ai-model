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

    response_fragments = (
        "GNU/Linux ",
        "is a free and open-source operating system.",
    )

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
                "message": {"role": "assistant", "content": fragment},
                "done": False,
            }).encode("utf-8") + b"\n"
            for fragment in self.response_fragments
        ]
        frames.append(json.dumps({"done": True, "sifo": {}}).encode("utf-8") + b"\n")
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

class _WikiProE2EHandler(_WebChatE2EHandler):
    # Deliberately omit <nav>: the browser should build the TOC from these
    # existing headings without changing or fabricating article content.
    response_fragments = (
        """# Hikaru Utada

Hikaru Utada is a Japanese singer-songwriter and record producer. Their work has influenced contemporary Japanese popular music and reached audiences internationally.

| Field | Details |
|---|---|
| Born | 19 January 1983 |
| Profession | Singer-songwriter and producer |
| Active since | 1998 |

## Background and early life

Utada grew up in a family with connections to the music industry and developed an early interest in songwriting and recording.

## Career

Their major-label debut arrived in 1998 with the single Automatic/time will tell.

## Major work and contributions

Their debut album First Love became a landmark release in Japanese popular music.

## Influence and legacy

Utada's work helped connect J-pop with contemporary R&B and international pop production.

## Sources and limitations

This browser fixture verifies presentation only; it is not a factual source for a biography.""",
    )


def test_chromium_generates_right_aligned_wikipro_toc_when_article_omits_nav():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    server = _WebChatE2EServer(("127.0.0.1", 0), _WikiProE2EHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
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
                page.goto(base_url + "/", wait_until="domcontentloaded")
                page.locator("#prompt").fill("Who is Hikaru Utada?")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")

                answer = page.locator("#messages .msg.assistant .text").last
                expect(answer).to_contain_text("Hikaru Utada", timeout=10000)
                nav = answer.locator("nav.wikipro-toc")
                expect(nav).to_be_visible(timeout=10000)
                expect(nav.locator("a[href^='#']")).to_have_count(5)
                assert page.locator("#messages .msg.assistant .text nav").count() == 1
                assert nav.evaluate("(element) => getComputedStyle(element).float") == "right"

                links_resolve = answer.evaluate("""root => {
                    const links = [...root.querySelectorAll("nav.wikipro-toc a[href^='#']")];
                    return links.length === 5 && links.every(link => {
                        const id = decodeURIComponent(link.getAttribute("href").slice(1));
                        const target = root.querySelector("#" + CSS.escape(id));
                        return target && target.tagName === "H2";
                    });
                }""")
                assert links_resolve, "each generated contents link must resolve to an H2"

                nav.locator("a[href='#career']").click()
                expect(answer.locator("#career")).to_be_visible()

                page.set_viewport_size({"width": 390, "height": 844})
                assert nav.evaluate("(element) => getComputedStyle(element).float") == "none"
                expect(answer).to_contain_text("Sources and limitations")
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)



class _WikiProRegressionE2EHandler(_WebChatE2EHandler):
    """Response fixture is switched between browser regression scenarios."""


def test_chromium_wikipro_toc_handles_unicode_duplicates_and_code_fences():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    server = _WebChatE2EServer(
        ("127.0.0.1", 0), _WikiProRegressionE2EHandler
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"

    article = """# 東京とCafé

A short introduction to this Unicode article.

## はじめに

The first section.

## はじめに

The second section repeats the heading.

## Déjà vu & 日本語

A mixed Latin and Japanese heading.

## Straße

A heading with a sharp s that must not case-fold to two letters.

## ＡＢＣ

A full-width heading that must normalize to ASCII.

```markdown
# Hidden code title
## Hidden code heading
<nav align="right">
This is code, not a real table of contents.
</nav>
```
"""
    _WikiProRegressionE2EHandler.response_fragments = (article,)

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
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
                page.goto(base_url + "/", wait_until="domcontentloaded")
                page.locator("#prompt").fill("Show the Unicode article.")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")

                answer = page.locator("#messages .msg.assistant .text").last
                expect(answer).to_contain_text("東京とCafé", timeout=10000)
                expect(answer).not_to_have_class("text stream-live", timeout=10000)
                expect(answer.locator("h2")).to_have_count(5)
                nav = answer.locator("nav.wikipro-toc")
                expect(nav).to_be_visible()
                expect(nav.locator("a[href^='#']")).to_have_count(5)
                assert answer.locator("nav.wikipro-toc").count() == 1

                hrefs = nav.locator("a[href^='#']").evaluate_all(
                    "links => links.map(link => link.getAttribute('href'))"
                )
                assert hrefs == [
                    "#はじめに",
                    "#はじめに-1",
                    "#déjà-vu-日本語",
                    "#straße",
                    "#abc",
                ], hrefs
                resolves = answer.evaluate(
                    """root => [...root.querySelectorAll("nav.wikipro-toc a[href^='#']")]
                        .every(link => {
                            const target = root.querySelector(
                                "#" + CSS.escape(decodeURIComponent(
                                    link.getAttribute("href").slice(1)
                                ))
                            );
                            return target && target.tagName === "H2";
                        })"""
                )
                assert resolves, "Unicode and duplicate TOC links must resolve"
                assert answer.locator("h2").all_text_contents() == [
                    "はじめに",
                    "はじめに",
                    "Déjà vu & 日本語",
                    "Straße",
                    "ＡＢＣ",
                ]
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_chromium_wikipro_toc_preserves_explicit_nav_and_skips_short_chats():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    server = _WebChatE2EServer(
        ("127.0.0.1", 0), _WikiProRegressionE2EHandler
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"

    explicit_article = """# Explicit contents article

<nav align="right">

| Contents | Section |
|---|---|
| 01 | [Manual overview](#overview) |
| 02 | [Manual details](#details) |
| 03 | [Manual sources](#sources) |

</nav>

## Overview

The first section.

## Details

The second section.

## Sources

The third section.
"""
    short_chat = """# Short answer

## First section

One.

## Second section

Two.
"""

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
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
                page.goto(base_url + "/", wait_until="domcontentloaded")

                _WikiProRegressionE2EHandler.response_fragments = (
                    explicit_article,
                )
                page.locator("#prompt").fill("Show the explicitly linked article.")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                explicit_answer = page.locator(
                    "#messages .msg.assistant .text"
                ).last
                expect(explicit_answer).to_contain_text(
                    "Explicit contents article", timeout=10000
                )
                expect(explicit_answer).not_to_have_class(
                    "text stream-live", timeout=10000
                )
                expect(explicit_answer.locator("nav.wikipro-toc")).to_have_count(1)
                expect(
                    explicit_answer.locator("nav.wikipro-toc a[href^='#']")
                ).to_have_count(3)
                expect(
                    explicit_answer.locator("nav.wikipro-toc")
                ).to_contain_text("Manual overview")
                assert explicit_answer.locator("h2").count() == 3

                malformed_article = """# Incomplete contents article

<nav align="right">

| Contents | Section |
|---|---|
| 01 | [Only the overview](#overview) |

</nav>

## Overview

The opening section.

## Details

The detailed section.

## Sources and limitations

The final section.
"""
                _WikiProRegressionE2EHandler.response_fragments = (
                    malformed_article,
                )
                page.locator("#prompt").fill("Repair the incomplete contents article.")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                repaired_answer = page.locator(
                    "#messages .msg.assistant .text"
                ).last
                expect(repaired_answer).to_contain_text(
                    "Incomplete contents article", timeout=10000
                )
                expect(repaired_answer).not_to_have_class(
                    "text stream-live", timeout=10000
                )
                repaired_nav = repaired_answer.locator("nav.wikipro-toc")
                expect(repaired_nav).to_be_visible()
                expect(repaired_nav.locator("a[href^='#']")).to_have_count(3)
                assert repaired_answer.locator("nav.wikipro-toc").count() == 1
                repaired_hrefs = repaired_nav.locator(
                    "a[href^='#']"
                ).evaluate_all(
                    "links => links.map(link => link.getAttribute('href'))"
                )
                assert repaired_hrefs == [
                    "#overview",
                    "#details",
                    "#sources-and-limitations",
                ], repaired_hrefs

                _WikiProRegressionE2EHandler.response_fragments = (
                    short_chat,
                )
                page.locator("#prompt").fill("Give me a short answer.")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                short_answer = page.locator(
                    "#messages .msg.assistant .text"
                ).last
                expect(short_answer).to_contain_text(
                    "Short answer", timeout=10000
                )
                expect(short_answer).not_to_have_class(
                    "text stream-live", timeout=10000
                )
                expect(short_answer.locator("h2")).to_have_count(2)
                expect(short_answer.locator("nav.wikipro-toc")).to_have_count(0)
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)



def test_chromium_wikipro_toc_repairs_list_navigation_and_ignores_fenced_fake_nav_close():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    server = _WebChatE2EServer(
        ("127.0.0.1", 0), _WikiProRegressionE2EHandler
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"

    list_toc_article = """# List-only contents article

The lead describes the article and its scope. A second sentence explains that all three sections are already present below.

<nav align="right">
- [Background](#background)
- [Career](#career)
- [Sources](#sources-and-limitations)
</nav>

## Background

This section describes the documented background.

## Career

This section describes the documented career.

## Sources and limitations

This section records source boundaries and limitations.
"""

    fence = chr(96) * 3
    fenced_nav_article = (
        "# Explicit table with a fenced closing-tag example\n\n"
        "The lead describes the article and its scope. A second sentence explains the navigation example.\n\n"
        '<nav align="right">\n'
        + fence + "html\n"
        + "</nav>\n"
        + '<a href="#not-a-real-section">This is fenced example text.</a>\n'
        + fence + "\n\n"
        + "| Contents | Section |\n"
        + "|---|---|\n"
        + "| 01 | [Background](#background) |\n"
        + "| 02 | [Career](#career) |\n"
        + "| 03 | [Sources](#sources-and-limitations) |\n"
        + "</nav>\n\n"
        + "## Background\n\nThe background section.\n\n"
        + "## Career\n\nThe career section.\n\n"
        + "## Sources and limitations\n\nThe sources section."
    )

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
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
                page.goto(base_url + "/", wait_until="domcontentloaded")

                _WikiProRegressionE2EHandler.response_fragments = (list_toc_article,)
                page.locator("#prompt").fill("Repair a list-style contents block.")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                list_answer = page.locator("#messages .msg.assistant .text").last
                expect(list_answer).to_contain_text("List-only contents article", timeout=10000)
                expect(list_answer).not_to_have_class("text stream-live", timeout=10000)
                list_nav = list_answer.locator("nav.wikipro-toc")
                expect(list_nav).to_be_visible()
                expect(list_nav.locator("table")).to_have_count(1)
                expect(list_nav.locator("a[href^='#']")).to_have_count(3)
                hrefs = list_nav.locator("a[href^='#']").evaluate_all(
                    "links => links.map(link => link.getAttribute('href'))"
                )
                assert hrefs == [
                    "#background",
                    "#career",
                    "#sources-and-limitations",
                ], hrefs

                _WikiProRegressionE2EHandler.response_fragments = (fenced_nav_article,)
                page.locator("#prompt").fill("Render a table with a fenced nav example.")
                page.locator("#form").evaluate("(form) => form.requestSubmit()")
                fenced_answer = page.locator("#messages .msg.assistant .text").last
                expect(fenced_answer).to_contain_text(
                    "Explicit table with a fenced closing-tag example", timeout=10000
                )
                expect(fenced_answer).not_to_have_class("text stream-live", timeout=10000)
                fenced_nav = fenced_answer.locator("nav.wikipro-toc")
                expect(fenced_nav).to_be_visible()
                expect(fenced_nav.locator("a[href^='#']")).to_have_count(3)
                expect(fenced_nav.locator("pre code")).to_contain_text("</nav>")
                assert fenced_nav.locator("a[href='#not-a-real-section']").count() == 0
                assert fenced_answer.locator("nav.wikipro-toc").count() == 1
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)



class _NewChatE2EHandler(_WebChatE2EHandler):
    request_started = threading.Event()
    release_response = threading.Event()
    response_sent = threading.Event()
    received_payload = None
    response_fragments = (
        "The original conversation ",
        "finished after New Chat was opened.",
    )

    def do_POST(self):
        if self.path != "/api/chat":
            self._json(404, {"error": "not found"})
            return
        size = int(self.headers.get("Content-Length", "0"))
        type(self).received_payload = json.loads(self.rfile.read(size) or b"{}")
        type(self).request_started.set()
        try:
            if not type(self).release_response.wait(timeout=15):
                self._json(504, {"error": "test response was not released"})
                return
            frames = [
                json.dumps({
                    "message": {"role": "assistant", "content": fragment},
                    "done": False,
                }).encode("utf-8") + b"\n"
                for fragment in type(self).response_fragments
            ]
            frames.append(
                json.dumps({"done": True, "sifo": {}}).encode("utf-8") + b"\n"
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(sum(map(len, frames))))
            self.end_headers()
            for frame in frames:
                self.wfile.write(frame)
                self.wfile.flush()
                time.sleep(0.1)
        finally:
            type(self).response_sent.set()


def test_chromium_new_chat_during_streaming_keeps_both_conversations_isolated():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    _NewChatE2EHandler.request_started = threading.Event()
    _NewChatE2EHandler.release_response = threading.Event()
    _NewChatE2EHandler.response_sent = threading.Event()
    _NewChatE2EHandler.received_payload = None

    server = _WebChatE2EServer(("127.0.0.1", 0), _NewChatE2EHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    page_errors = []

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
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
                original_prompt = "What is the original conversation?"
                page.locator("#prompt").fill(original_prompt)
                page.locator("#form").evaluate("(form) => form.requestSubmit()")

                assert _NewChatE2EHandler.request_started.wait(timeout=5)
                page.wait_for_function(
                    """() => {
                        const chats = JSON.parse(
                            localStorage.getItem("sifo-webchat-v1") || "[]"
                        );
                        return chats.some(chat => chat.messages.some(
                            message => message.role === "assistant"
                                && message.streaming === true
                        ));
                    }""",
                    timeout=5000,
                )
                original_state = page.evaluate(
                    """() => ({
                        active: localStorage.getItem("sifo-webchat-active-v1"),
                        chats: JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")
                    })"""
                )
                original_id = original_state["active"]
                original_chat = next(
                    chat for chat in original_state["chats"]
                    if chat["id"] == original_id
                )
                assert any(
                    message.get("role") == "user"
                    and message.get("content") == original_prompt
                    for message in original_chat["messages"]
                )
                assert any(
                    message.get("role") == "assistant"
                    and message.get("streaming") is True
                    for message in original_chat["messages"]
                )

                page.locator("#new").click()
                new_state = page.evaluate(
                    """() => ({
                        active: localStorage.getItem("sifo-webchat-active-v1"),
                        chats: JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")
                    })"""
                )
                new_id = new_state["active"]
                assert new_id and new_id != original_id
                new_chat = next(
                    chat for chat in new_state["chats"] if chat["id"] == new_id
                )
                assert new_chat["messages"] == []
                expect(page.locator("#topTitle")).to_have_text("New conversation")
                expect(page.locator("#welcome")).to_be_visible()
                expect(page.locator("#messages")).to_be_hidden()
                expect(page.locator("#messages .msg")).to_have_count(0)
                assert page.locator("#stop").is_visible()

                received = _NewChatE2EHandler.received_payload
                assert received["conversation_id"] == original_id
                assert received["messages"][-1]["content"] == original_prompt

                _NewChatE2EHandler.release_response.set()
                assert _NewChatE2EHandler.response_sent.wait(timeout=10)
                page.wait_for_function(
                    """(newId) => {
                        const chats = JSON.parse(
                            localStorage.getItem("sifo-webchat-v1") || "[]"
                        );
                        const original = chats.find(chat =>
                            chat.id !== newId && chat.messages.some(
                                message => message.role === "user"
                                    && message.content === "What is the original conversation?"
                            )
                        );
                        const assistant = original && original.messages.find(
                            message => message.role === "assistant"
                                && message.content === "The original conversation finished after New Chat was opened."
                                && message.streaming !== true
                        );
                        const empty = chats.find(chat => chat.id === newId);
                        return Boolean(
                            assistant && empty && empty.messages.length === 0
                            && localStorage.getItem("sifo-webchat-active-v1") === newId
                            && document.querySelector("#stop").hidden
                        );
                    }""",
                    arg=new_id,
                    timeout=10000,
                )
                assert not page_errors, page_errors

                page.reload(wait_until="domcontentloaded")
                expect(page.locator("#topTitle")).to_have_text("New conversation")
                expect(page.locator("#welcome")).to_be_visible()
                expect(page.locator("#messages")).to_be_hidden()
                expect(page.locator("#history .chat-open")).to_have_count(2)
                page.locator("#history .chat-open").nth(1).click()
                expect(page.locator("#messages .msg.user .text")).to_contain_text(
                    original_prompt
                )
                expect(page.locator("#messages .msg.assistant .text")).to_have_text(
                    "The original conversation finished after New Chat was opened."
                )
                assert not page_errors, page_errors
            finally:
                browser.close()
    finally:
        _NewChatE2EHandler.release_response.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)



def test_chromium_new_chat_clears_unsent_prompt_and_pending_attachments():
    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    server = _WebChatE2EServer(("127.0.0.1", 0), _WebChatE2EHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    page_errors = []

    try:
        with playwright_api.sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page()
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

                page.locator("#new").click()
                first_id = page.evaluate(
                    "() => localStorage.getItem('sifo-webchat-active-v1')"
                )
                page.locator("#prompt").fill("Draft that must not leak into the next chat.")
                page.locator("#fileInput").set_input_files({
                    "name": "pending-note.txt",
                    "mimeType": "text/plain",
                    "buffer": b"Unsent attachment belongs to the previous draft.",
                })
                expect(page.locator("#pendingFiles")).to_be_visible()
                expect(page.locator("#pendingFiles .file-chip")).to_have_count(1)

                page.locator("#new").click()
                second_id = page.evaluate(
                    "() => localStorage.getItem('sifo-webchat-active-v1')"
                )
                assert second_id and second_id != first_id
                expect(page.locator("#prompt")).to_have_value("")
                expect(page.locator("#pendingFiles")).to_be_hidden()
                expect(page.locator("#pendingFiles .file-chip")).to_have_count(0)
                expect(page.locator("#attachHint")).to_contain_text(
                    "PDF, documents, images, audio and video"
                )

                stored = page.evaluate(
                    """() => ({
                        active: localStorage.getItem("sifo-webchat-active-v1"),
                        chats: JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")
                    })"""
                )
                assert stored["active"] == second_id
                assert len(stored["chats"]) == 2
                assert all(chat["messages"] == [] for chat in stored["chats"])
                assert not page_errors, page_errors

                page.reload(wait_until="domcontentloaded")
                expect(page.locator("#topTitle")).to_have_text("New conversation")
                expect(page.locator("#prompt")).to_have_value("")
                expect(page.locator("#pendingFiles")).to_be_hidden()
                assert not page_errors, page_errors
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
