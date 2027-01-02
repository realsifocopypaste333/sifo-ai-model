"""Real Chromium -> Wikipedia -> reviewed SIFO memory -> native answer acceptance.

This test is intentionally run only by the software-Vulkan OLMo 3 workflow.
It measures real browser input and server/model timings; it does not qualify
physical Radeon hardware.
"""

import json
import os
import statistics
import time
from pathlib import Path


def _input_metrics(page, selector: str, value: str, delay_ms: int) -> dict[str, float | int]:
    locator = page.locator(selector)
    page.evaluate("() => { window.__sifoInputTimes = []; }")
    started = time.perf_counter()
    locator.click()
    locator.fill("")
    locator.press_sequentially(value, delay=delay_ms)
    elapsed = time.perf_counter() - started
    timestamps = page.evaluate("() => window.__sifoInputTimes.slice()")
    intervals = [
        max(0.0, float(right) - float(left))
        for left, right in zip(timestamps, timestamps[1:])
    ]
    assert len(timestamps) == len(value), (
        f"Expected one Chromium input event per character: "
        f"{len(timestamps)} events for {len(value)} characters"
    )
    return {
        "characters": len(value),
        "requested_inter_key_delay_ms": delay_ms,
        "input_events": len(timestamps),
        "typing_seconds": round(elapsed, 4),
        "average_observed_inter_key_ms": round(statistics.mean(intervals), 3) if intervals else 0.0,
        "min_observed_inter_key_ms": round(min(intervals), 3) if intervals else 0.0,
        "max_observed_inter_key_ms": round(max(intervals), 3) if intervals else 0.0,
    }


def test_chromium_wikipedia_article_is_saved_reviewed_and_used_by_native_model():
    base_url = os.environ.get("SIFO_WEBCHAT_E2E_URL", "").rstrip("/")
    if not base_url:
        raise RuntimeError("SIFO_WEBCHAT_E2E_URL must point to the running software-Vulkan Web Chat")

    from playwright.sync_api import expect
    import playwright.sync_api as playwright_api

    metrics: dict[str, object] = {
        "scenario": "Find Ayumi Hamasaki on Wikipedia, save article, review memory, ask native model",
        "browser": "Playwright Chromium",
        "backend_requirement": "Mesa software Vulkan; no physical Radeon qualification",
        "typing_delay_ms": int(os.environ.get("SIFO_E2E_KEY_DELAY_MS", "40")),
    }
    workflow_started = time.perf_counter()
    delay_ms = int(metrics["typing_delay_ms"])

    with playwright_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.add_init_script(
                """(() => {
                    window.__sifoInputTimes = [];
                    document.addEventListener("input", event => {
                        if (event.target && event.target.id === "prompt") {
                            window.__sifoInputTimes.push(performance.now());
                        }
                    }, true);
                    localStorage.setItem("sifo-webchat-prefs-v1", JSON.stringify({
                        autoWebSearch: true,
                        memoryEnabled: true,
                        memoryReviewedOnly: true,
                        autoSaveChats: true,
                        autoSaveSearchSources: true,
                        tokens: 128,
                        temperature: 0,
                        repeatPenalty: 1.15,
                        contextTokens: 3072,
                        generationProfileVersion: 3,
                        topP: 0.95
                    }));
                })();"""
            )
            page.goto(base_url + "/", wait_until="domcontentloaded")
            status = page.evaluate("async () => await (await fetch('/api/status')).json()")
            assert status.get("ready") is True, status
            for setting in ("memoryEnabled", "memoryReviewedOnly", "autoSaveChats", "autoSaveSearchSources", "autoWebSearch"):
                control = page.locator("#" + setting)
                expect(control).to_be_checked()
                expect(control).to_be_disabled()
            assert "Vulkan" in str(status.get("backend", "")), (
                "This acceptance must run on the software-Vulkan backend", status
            )
            metrics["backend"] = status.get("backend")
            metrics["device"] = status.get("device")
            metrics["model"] = status.get("model")

            # Search through the real Web Chat direct-search command.
            search_prompt = "Find Ayumi Hamasaki on Wikipedia"
            search_typing = _input_metrics(page, "#prompt", search_prompt, delay_ms)
            metrics["search_typing"] = search_typing
            search_started = time.perf_counter()
            page.locator("#prompt").press("Enter")

            result_cards = page.locator(".web-chat-results .web-chat-result")
            expect(result_cards.first).to_be_visible(timeout=180000)
            page.wait_for_function(
                """() => {
                    const conversations = JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]");
                    return conversations.some(conversation =>
                        (conversation.messages || []).some(message =>
                            message.role === "web_search" &&
                            message.search &&
                            message.search.results &&
                            message.search.results.some(result =>
                                /Ayumi Hamasaki/i.test(String(result.title || "")) &&
                                /(^|\\.)wikipedia\\.org$/i.test(new URL(result.url).hostname)
                            )
                        )
                    );
                }""",
                timeout=30000,
            )
            search_seconds = time.perf_counter() - search_started
            metrics["wikipedia_search_seconds"] = round(search_seconds, 4)

            search_snapshot = page.evaluate(
                """() => {
                    const conversations = JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]");
                    for (const conversation of conversations) {
                        for (const message of conversation.messages || []) {
                            if (message.role !== "web_search" || !message.search) continue;
                            const result = (message.search.results || []).find(item =>
                                /Ayumi Hamasaki/i.test(String(item.title || "")) &&
                                /(^|\\.)wikipedia\\.org$/i.test(new URL(item.url).hostname)
                            );
                            if (result) return {title: result.title, url: result.url, source: message.search.source};
                        }
                    }
                    return null;
                }"""
            )
            assert search_snapshot, "The real Wikipedia API did not return an Ayumi Hamasaki article"
            metrics["wikipedia_result"] = search_snapshot

            article_card = page.locator(".web-chat-results .web-chat-result").filter(
                has_text=str(search_snapshot["title"])
            ).first
            article_started = time.perf_counter()
            article_card.get_by_role("button", name="Show article in chat").click()
            article_text = page.locator(".web-page-content").last
            expect(article_text).to_be_visible(timeout=180000)
            page.wait_for_function(
                """() => {
                    const nodes = document.querySelectorAll(".web-page-content");
                    const node = nodes[nodes.length - 1];
                    return Boolean(node && (node.innerText || "").trim().length >= 500);
                }""",
                timeout=180000,
            )
            extracted_text = article_text.inner_text().strip()
            assert len(extracted_text) >= 500, (
                f"Wikipedia article extraction returned too little text ({len(extracted_text)} chars)"
            )
            metrics["article_read_seconds"] = round(time.perf_counter() - article_started, 4)
            metrics["article_extracted_characters"] = len(extracted_text)

            # Explicitly save the extracted article text, not just the result card metadata.
            save_button = page.locator(".web-page-content").last.locator(
                "xpath=following-sibling::button[contains(@class,'knowledge-save')]"
            )
            if save_button.count() == 0:
                save_button = page.locator(".web-chat-msg").last.locator("button.knowledge-save").last
            expect(save_button).to_be_visible(timeout=10000)
            assert "Save extracted text" in save_button.inner_text(), (
                "Expected the full extracted article save control, not search-result metadata save"
            )
            save_started = time.perf_counter()
            save_button.click()
            expect(save_button).to_have_text("Saved to review queue", timeout=60000)
            metrics["save_article_seconds"] = round(time.perf_counter() - save_started, 4)

            # Confirm the persisted record is the article text and is still unreviewed.
            memory_before_review = page.evaluate(
                """async () => {
                    const response = await fetch('/api/memory/search?' +
                        new URLSearchParams({q: 'Ayumi Hamasaki', limit: '8'}), {cache: 'no-store'});
                    if (!response.ok) throw new Error('Memory search failed: ' + response.status);
                    return await response.json();
                }"""
            )
            matching_records = [
                item for item in memory_before_review.get("results", [])
                if "Ayumi Hamasaki" in str(item.get("title", ""))
                and item.get("source_type") == "web_page"
            ]
            assert matching_records, (
                "The extracted Wikipedia article was not persisted as a web_page memory record",
                memory_before_review,
            )
            memory_record = matching_records[0]
            assert memory_record.get("trust") == "unverified", memory_record
            assert len(str(memory_record.get("content", ""))) >= 500, (
                "Knowledge Memory stored metadata only; full article text was expected"
            )
            metrics["memory_record_id"] = memory_record["id"]
            metrics["memory_saved_characters"] = len(str(memory_record["content"]))

            # Human-review step through the actual Settings UI.
            page.on("dialog", lambda dialog: dialog.accept())
            review_started = time.perf_counter()
            page.locator("#settingsBtn").click()
            memory_query = page.locator("#memoryQuery")
            expect(memory_query).to_be_visible(timeout=10000)
            memory_query.fill("Ayumi Hamasaki")
            page.locator("#memorySearchButton").click()
            review_button = page.locator("#memoryResults").get_by_role(
                "button", name="Mark reviewed"
            ).first
            expect(review_button).to_be_visible(timeout=30000)
            review_button.click()
            expect(page.locator("#memoryResults")).to_contain_text(
                "reviewed", timeout=30000
            )
            memory_after_review = page.evaluate(
                """async () => {
                    const response = await fetch('/api/memory/search?' +
                        new URLSearchParams({q: 'Ayumi Hamasaki', limit: '8'}), {cache: 'no-store'});
                    if (!response.ok) throw new Error('Memory search failed: ' + response.status);
                    return await response.json();
                }"""
            )
            reviewed_records = [
                item for item in memory_after_review.get("results", [])
                if item.get("id") == memory_record["id"]
            ]
            assert reviewed_records and reviewed_records[0].get("trust") == "reviewed", (
                "The article record was not promoted to reviewed after explicit approval",
                memory_after_review,
            )
            metrics["review_seconds"] = round(time.perf_counter() - review_started, 4)
            page.locator("#closeSettings").click()

            # Ask the model with memory retrieval enabled and external web search disabled.
            question = "Who is Ayumi Hamasaki?"
            question_typing = _input_metrics(page, "#prompt", question, delay_ms)
            metrics["question_typing"] = question_typing
            generation_started = time.perf_counter()
            page.locator("#prompt").press("Enter")
            assistant = page.locator("#messages .msg.assistant").last
            expect(assistant).to_be_visible(timeout=30000)
            answer_node = assistant.locator(".text")

            page.wait_for_function(
                """() => {
                    const nodes = document.querySelectorAll("#messages .msg.assistant .text");
                    const node = nodes[nodes.length - 1];
                    return Boolean(node && (node.textContent || "").trim().length >= 4);
                }""",
                timeout=1800000,
            )
            first_visible_seconds = time.perf_counter() - generation_started
            metrics["first_visible_fragment_seconds"] = round(first_visible_seconds, 4)

            page.wait_for_function(
                """() => {
                    const nodes = document.querySelectorAll("#messages .msg.assistant .text");
                    const node = nodes[nodes.length - 1];
                    return Boolean(node && !node.classList.contains("stream-live") &&
                        (node.textContent || "").trim().length >= 20);
                }""",
                timeout=1800000,
            )
            answer_text = answer_node.inner_text().strip()
            generation_seconds = time.perf_counter() - generation_started
            assert len(answer_text) >= 20, f"Native model answer is too short: {answer_text!r}"
            assert not answer_text.startswith(("Request failed:", "Search failed:")), answer_text

            stored = page.evaluate(
                """() => JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")"""
            )
            assistant_messages = [
                message
                for conversation in stored
                for message in conversation.get("messages", [])
                if message.get("role") == "assistant"
            ]
            assert assistant_messages, "The native answer was not persisted in browser chat history"
            final_message = assistant_messages[-1]
            assert final_message.get("content", "").strip() == answer_text
            assert final_message.get("streaming") is not True

            memory_sources = final_message.get("memorySources") or []
            assert any(
                source.get("id") == memory_record["id"]
                and source.get("trust") == "reviewed"
                for source in memory_sources
            ), (
                "The answer did not report retrieval of the reviewed Ayumi Hamasaki Wikipedia memory",
                memory_sources,
            )
            metrics["native_answer_characters"] = len(answer_text)
            metrics["native_generation_seconds"] = round(generation_seconds, 4)
            metrics["memory_sources_used"] = memory_sources

            # Verify the completed answer and memory provenance survive a reload.
            page.reload(wait_until="domcontentloaded")
            persisted = page.locator("#messages .msg.assistant .text").last
            expect(persisted).to_be_visible(timeout=30000)
            expect(persisted).to_have_text(answer_text, timeout=10000)
            reloaded = page.evaluate(
                """() => JSON.parse(localStorage.getItem("sifo-webchat-v1") || "[]")"""
            )
            reloaded_assistants = [
                message
                for conversation in reloaded
                for message in conversation.get("messages", [])
                if message.get("role") == "assistant"
            ]
            assert reloaded_assistants[-1].get("memorySources"), (
                "Memory provenance disappeared after reloading the completed answer"
            )

            metrics["total_workflow_seconds"] = round(time.perf_counter() - workflow_started, 4)
            metrics["status"] = "passed"
            report_dir = Path(os.environ.get("RUNNER_TEMP", "."))
            report_path = report_dir / "sifo-ayumi-wikipedia-memory-timing.json"
            report_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
            print("SIFO_AYUMI_WIKIPEDIA_MEMORY_TIMING " + json.dumps(metrics, ensure_ascii=False))
            print(f"Timing report written to {report_path}")
        finally:
            browser.close()
