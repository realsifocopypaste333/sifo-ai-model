"""Real Chromium coverage for the SIFO Web Chat streaming experience."""

import threading
import time

import pytest

from sifo.runtime.ollama_native_bridge import create_native_ollama_server


def test_chromium_displays_real_native_inference_answer(monkeypatch):
    import os

    base_url = os.environ.get("SIFO_WEBCHAT_E2E_URL", "").rstrip("/")
    if not base_url:
        pytest.skip("SIFO_WEBCHAT_E2E_URL is only set by the real Vulkan acceptance workflow")

    playwright_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import expect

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
                    tokens: 64,
                    temperature: 0,
                    repeatPenalty: 1.15,
                    contextTokens: 3072,
                    generationProfileVersion: 2,
                    topP: 0.95
                }));"""
            )
            page.goto(base_url + "/", wait_until="domcontentloaded")
            status = page.evaluate("async () => await (await fetch('/api/status')).json()")
            assert status.get("ready") is True, status
            assert "Vulkan" in str(status.get("backend", "")), status

            page.locator("#prompt").fill(
                "What is GNU/Linux? Answer in one concise factual sentence."
            )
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
                timeout=300000,
            )
            first_visible_seconds = time.monotonic() - started_at
            first_fragment_length = len(live_text.inner_text().strip())
            assert first_fragment_length >= 4, "real model did not emit an initial visible fragment"
            page.wait_for_function(
                """(initialLength) => {
                    const nodes = document.querySelectorAll("#messages .msg.assistant .text");
                    const element = nodes[nodes.length - 1];
                    if (!element || !element.classList.contains("stream-live")) return false;
                    return (element.innerText || "").trim().length > initialLength;
                }""",
                arg=first_fragment_length,
                timeout=300000,
            )
            expect(live_text).not_to_have_class("text stream-live", timeout=300000)

            answer_text = live_text.inner_text().strip()
            total_seconds = time.monotonic() - started_at
            assert len(answer_text) >= 20, (
                f"real Vulkan chat returned too little visible text: {answer_text!r}"
            )
            assert not answer_text.startswith("Request failed:"), answer_text
            assert not answer_text.startswith("SIFO returned an invalid response"), answer_text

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
            assert assistant_messages[-1].get("content", "").strip() == answer_text
            assert assistant_messages[-1].get("streaming") is not True

            page.reload(wait_until="domcontentloaded")
            persisted_answer = page.locator("#messages .msg.assistant .text").last
            expect(persisted_answer).to_be_visible(timeout=30000)
            expect(persisted_answer).to_have_text(answer_text, timeout=10000)
            print(
                "Real Vulkan Web Chat timing: "
                f"first_visible_token={first_visible_seconds:.3f}s, "
                f"total_answer={total_seconds:.3f}s"
            )
        finally:
            browser.close()
