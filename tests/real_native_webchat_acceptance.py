"""Real-model OLMo 3 Vulkan Web Chat + WikiPro TOC acceptance test.

This test uses the native SIFO server and a real local model checkpoint. It
verifies the generated Table of Contents in Chromium, not a mocked response.
"""

import re
import time


def _visible_markdown_lines(markdown: str) -> list[str]:
    """Mirror the Web Chat renderer when reading headings and nav from Markdown."""
    visible_lines: list[str] = []
    in_code_fence = False
    fence = "`" * 3
    for line in str(markdown or "").splitlines():
        if line.startswith(fence):
            in_code_fence = not in_code_fence
            visible_lines.append("")
            continue
        visible_lines.append("" if in_code_fence else line)
    return visible_lines


def test_chromium_displays_real_native_inference_answer():
    import os

    base_url = os.environ.get("SIFO_WEBCHAT_E2E_URL", "").rstrip("/")
    if not base_url:
        raise RuntimeError(
            "SIFO_WEBCHAT_E2E_URL must point to the real native Vulkan Web Chat server"
        )

    import playwright.sync_api as playwright_api
    from playwright.sync_api import expect

    with playwright_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page_errors = []
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.add_init_script(
                """localStorage.setItem("sifo-webchat-prefs-v1", JSON.stringify({
                    autoWebSearch: false,
                    memoryEnabled: false,
                    memoryReviewedOnly: true,
                    autoSaveChats: false,
                    tokens: 384,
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
            assert "Vulkan" in str(status.get("backend", "")), status

            prompt = (
                "Write a concise WikiPro article in Markdown about GNU/Linux. "
                "Follow exactly this structure: start with the H1 heading "
                "'# GNU/Linux', then one brief introductory paragraph. Then "
                "include these five H2 headings in this exact order: "
                "'## Origins and history', "
                "'## Kernel and operating system components', "
                "'## Distributions and package management', "
                "'## Free and open-source software', and "
                "'## Desktop and server uses', and finally '## Sources and limitations'. Give each section one or two "
                "concise factual sentences. Include a compact facts table and "
                "a two-column right-aligned table of contents with one working link "
                "for every H2 section. Do not use code fences or add unrelated headings. "
                "Start directly with the H1 heading."
            )
            page.locator("#prompt").fill(prompt)
            started_at = time.monotonic()
            page.locator("#form").evaluate("(form) => form.requestSubmit()")
            assistant = page.locator("#messages .msg.assistant").last
            expect(assistant).to_be_visible(timeout=30000)
            live_text = assistant.locator(".text")

            page.wait_for_function(
                """() => {
                    const nodes = document.querySelectorAll("#messages .msg.assistant .text");
                    const element = nodes[nodes.length - 1];
                    if (!element) return false;
                    const text = (element.innerText || "").trim();
                    return text.length >= 4 && !text.includes("● ● ●");
                }""",
                timeout=1800000,
            )
            first_visible_seconds = time.monotonic() - started_at
            first_fragment_length = len(live_text.inner_text().strip())
            assert first_fragment_length >= 4, (
                "real model did not emit an initial visible fragment"
            )
            page.wait_for_function(
                """(initialLength) => {
                    const nodes = document.querySelectorAll("#messages .msg.assistant .text");
                    const element = nodes[nodes.length - 1];
                    if (!element || !element.classList.contains("stream-live")) return false;
                    return (element.innerText || "").trim().length > initialLength;
                }""",
                arg=first_fragment_length,
                timeout=1800000,
            )
            expect(live_text).not_to_have_class(
                "text stream-live", timeout=1800000
            )

            total_seconds = time.monotonic() - started_at
            stored = page.evaluate(
                """() => JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")"""
            )
            assistant_messages = [
                message
                for conversation in stored
                for message in conversation.get("messages", [])
                if message.get("role") == "assistant"
            ]
            assert assistant_messages, "real Vulkan assistant answer was not persisted"
            raw_answer = assistant_messages[-1].get("content", "").strip()
            assert len(raw_answer) >= 100, (
                f"real Vulkan WikiPro answer is too short: {raw_answer!r}"
            )
            visible_lines = _visible_markdown_lines(raw_answer)
            assert any(
                re.match(r"^#\s+GNU/Linux\s*$", line)
                for line in visible_lines
            ), "model did not emit the requested Markdown H1"
            h2_titles = [
                match.group(1)
                for line in visible_lines
                if (match := re.match(r"^##\s+(.+?)\s*$", line))
            ]
            expected_h2_titles = [
                "Origins and history",
                "Kernel and operating system components",
                "Distributions and package management",
                "Free and open-source software",
                "Desktop and server uses",
                "Sources and limitations",
            ]
            assert h2_titles == expected_h2_titles, (
                "real model must emit every required WikiPro section in order; "
                f"expected={expected_h2_titles!r}, actual={h2_titles!r}"
            )
            has_explicit_nav = any(
                re.fullmatch(r"""<nav\s+align=(["'])right\1\s*>""", line, re.IGNORECASE)
                for line in visible_lines
            )

            nav = live_text.locator("nav.wikipro-toc")
            expect(nav).to_be_visible(timeout=15000)
            rendered_tables = live_text.locator(".markdown-table-wrap table")
            expect(rendered_tables).to_have_count(2)
            facts_table = rendered_tables.first
            expect(facts_table.locator("thead th")).to_have_count(2)
            assert live_text.evaluate(
                """root => {
                    const facts = root.querySelector(".markdown-table-wrap table");
                    const toc = root.querySelector("nav.wikipro-toc");
                    return Boolean(facts && toc
                        && (facts.compareDocumentPosition(toc)
                            & Node.DOCUMENT_POSITION_FOLLOWING));
                }"""
            ), "the facts table must appear before the generated or explicit TOC"
            expect(nav.locator("a[href^='#']")).to_have_count(len(h2_titles))
            assert live_text.locator("nav.wikipro-toc").count() == 1
            assert nav.evaluate(
                "(element) => getComputedStyle(element).float"
            ) == "right"

            links_resolve = live_text.evaluate(
                """root => {
                    const navs = root.querySelectorAll("nav.wikipro-toc");
                    const links = [...root.querySelectorAll("nav.wikipro-toc a[href^='#']")];
                    const headings = [...root.querySelectorAll("h2")];
                    const linkedIds = links.map(link =>
                        decodeURIComponent(link.getAttribute("href").slice(1))
                    );
                    const headingIds = headings.map(heading => heading.id);
                    return navs.length === 1
                        && links.length === headings.length
                        && links.length >= 3
                        && JSON.stringify(linkedIds) === JSON.stringify(headingIds)
                        && links.every(link => {
                            const id = decodeURIComponent(link.getAttribute("href").slice(1));
                            const target = root.querySelector("#" + CSS.escape(id));
                            return target && target.tagName === "H2";
                        });
                }"""
            )
            assert links_resolve, (
                "every real-model TOC link must resolve to its rendered H2"
            )

            # Verify a real navigation click and ensure the article content remains.
            first_link = nav.locator("a[href^='#']").first
            first_href = first_link.get_attribute("href")
            first_link.click()
            assert live_text.locator("h2" + first_href).count() == 1

            # The same answer must reflow into a non-floating TOC on a phone viewport.
            page.set_viewport_size({"width": 390, "height": 844})
            assert nav.evaluate(
                "(element) => getComputedStyle(element).float"
            ) == "none"
            expect(nav).to_be_visible()
            assert live_text.evaluate(
                "(element) => element.scrollWidth <= element.clientWidth + 1"
            ), "mobile article content overflows horizontally"

            # The renderer must regenerate the TOC from the persisted raw answer.
            page.reload(wait_until="domcontentloaded")
            persisted_answer = page.locator(
                "#messages .msg.assistant .text"
            ).last
            expect(persisted_answer).to_be_visible(timeout=30000)
            persisted_nav = persisted_answer.locator("nav.wikipro-toc")
            expect(persisted_nav).to_be_visible(timeout=15000)
            expect(persisted_nav.locator("a[href^='#']")).to_have_count(
                len(h2_titles)
            )
            assert persisted_answer.locator("nav.wikipro-toc").count() == 1
            persisted = page.evaluate(
                """() => JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")"""
            )
            persisted_messages = [
                message
                for conversation in persisted
                for message in conversation.get("messages", [])
                if message.get("role") == "assistant"
            ]
            assert persisted_messages[-1].get("content", "").strip() == raw_answer
            assert not page_errors, (
                "Chromium reported JavaScript errors: " + "; ".join(page_errors)
            )
            print(
                "Real Vulkan WikiPro TOC acceptance: "
                f"{len(h2_titles)} linked sections, "
                f"source={'explicit' if has_explicit_nav else 'renderer fallback'}, "
                f"first_visible_token={first_visible_seconds:.3f}s, "
                f"total_answer={total_seconds:.3f}s"
            )
        finally:
            browser.close()
