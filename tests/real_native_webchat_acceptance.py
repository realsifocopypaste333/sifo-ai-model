"""Opt-in real-native OLMo 3 Web Chat acceptance test (run by real-vulkan-chat CI)."""

import time



def test_chromium_displays_real_native_inference_answer():
    import os

    base_url = os.environ.get("SIFO_WEBCHAT_E2E_URL", "").rstrip("/")
    if not base_url:
        raise RuntimeError("SIFO_WEBCHAT_E2E_URL must point to the real native Vulkan Web Chat server")

    from playwright.sync_api import expect
    import playwright.sync_api as playwright_api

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
                timeout=1800000,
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
                timeout=1800000,
            )
            expect(live_text).not_to_have_class("text stream-live", timeout=1800000)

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
            # Exercise the actual service lifecycle in this same Chromium session.
            # The existing real-vulkan-chat job owns this process; restart it here
            # rather than adding a workflow job or substituting a mock backend.
            import json
            import os
            import signal
            import subprocess
            import sys
            from pathlib import Path
            from urllib.request import urlopen

            runner_temp = Path(os.environ["RUNNER_TEMP"])
            pid_file = runner_temp / "sifo-native-webchat.pid"
            server_log = runner_temp / "sifo-native-webchat.log"
            database = Path(os.environ["SIFO_HOME"]) / "models" / "olmo3-native.sqlite3"

            def read_status():
                with urlopen(base_url + "/api/status", timeout=2) as response:
                    return json.load(response)

            def stop_native_server():
                pid = int(pid_file.read_text(encoding="utf-8").strip())
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    try:
                        read_status()
                    except Exception:
                        return
                    time.sleep(0.1)
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    try:
                        read_status()
                    except Exception:
                        return
                    time.sleep(0.1)
                raise AssertionError("The real native Web Chat server did not stop.")

            def start_native_server():
                command = [
                    sys.executable, "-u", "-m", "sifo.cli", "ollama-native-serve",
                    "--db", str(database),
                    "--host", "127.0.0.1",
                    "--port", "11435",
                    "--tensor-cache-mib", "8",
                    "--context-tokens", "3072",
                    "--backend", "vulkan",
                ]
                with server_log.open("a", encoding="utf-8") as log_handle:
                    process = subprocess.Popen(
                        command,
                        cwd=str(Path(__file__).resolve().parents[1]),
                        env=os.environ.copy(),
                        stdin=subprocess.DEVNULL,
                        stdout=log_handle,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
                pid_file.write_text(str(process.pid), encoding="utf-8")
                deadline = time.monotonic() + 600
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        tail = server_log.read_text(encoding="utf-8", errors="replace")[-8000:]
                        raise AssertionError(
                            f"Native Web Chat server exited during restart.\n{tail}"
                        )
                    try:
                        status = read_status()
                        if status.get("ready") is True and "Vulkan" in str(status.get("backend", "")):
                            return process
                    except Exception:
                        pass
                    time.sleep(1)
                tail = server_log.read_text(encoding="utf-8", errors="replace")[-8000:]
                raise AssertionError(
                    f"Native Web Chat server did not become Vulkan-ready after restart.\n{tail}"
                )

            # Cache only the actual HTML response so Chromium can open/reload the
            # real UI while the native service is stopped. API requests remain real
            # network requests and must fail until the service returns.
            with urlopen(base_url + "/", timeout=5) as response:
                offline_html = response.read().decode("utf-8")

            stop_native_server()
            page.route(
                base_url + "/",
                lambda route: route.fulfill(
                    status=200,
                    content_type="text/html; charset=utf-8",
                    headers={"Cache-Control": "no-store"},
                    body=offline_html,
                ),
            )
            for _ in range(2):
                page.reload(wait_until="domcontentloaded")
                expect(page.locator("#prompt")).to_be_visible(timeout=10000)
                expect(page.locator("#aiStatus")).to_be_hidden()
                expect(page.locator("#stop")).to_be_hidden()

            # Start the real Vulkan server after the page is already open. Verify
            # that the same page can reach the service before navigating again.
            start_native_server()
            recovered_status = page.evaluate(
                "async () => await (await fetch('/api/status', {cache:'no-store'})).json()"
            )
            assert recovered_status.get("ready") is True, recovered_status
            assert "Vulkan" in str(recovered_status.get("backend", "")), recovered_status
            page.unroute(base_url + "/")
            page.reload(wait_until="domcontentloaded")
            expect(page.locator("#aiStatus")).to_be_hidden()

            # Use a deliberately generous token budget, then stop the actual
            # server while native generation is streaming through Chromium.
            page.evaluate(
                """() => {
                    const key = "sifo-webchat-prefs-v1";
                    const prefs = JSON.parse(localStorage.getItem(key) || "{}");
                    prefs.tokens = 512;
                    localStorage.setItem(key, JSON.stringify(prefs));
                }"""
            )
            page.reload(wait_until="domcontentloaded")
            page.locator("#prompt").fill(
                "Write a detailed multi-section explanation of how GNU/Linux manages "
                "processes, memory, scheduling, filesystems, networking, security, "
                "and package management. Use concrete examples and continue with "
                "substantial detail rather than ending after a brief summary."
            )
            page.locator("#form").evaluate("(form) => form.requestSubmit()")
            page.wait_for_function(
                """() => {
                    const nodes = document.querySelectorAll("#messages .msg.assistant .text");
                    const element = nodes[nodes.length - 1];
                    return Boolean(element && element.classList.contains("stream-live")
                        && (element.innerText || "").trim().length >= 4);
                }""",
                timeout=1800000,
            )
            expect(page.locator("#stop")).to_be_visible(timeout=5000)
            stop_native_server()
            expect(page.locator("#messages")).to_contain_text(
                "Request failed:", timeout=30000
            )
            expect(page.locator("#aiStatus")).to_be_hidden()
            expect(page.locator("#stop")).to_be_hidden()

            # Repeated reloads during the outage must not resurrect a stale
            # generation panel or prevent the browser from recovering.
            page.route(
                base_url + "/",
                lambda route: route.fulfill(
                    status=200,
                    content_type="text/html; charset=utf-8",
                    headers={"Cache-Control": "no-store"},
                    body=offline_html,
                ),
            )
            for _ in range(2):
                page.reload(wait_until="domcontentloaded")
                expect(page.locator("#prompt")).to_be_visible(timeout=10000)
                expect(page.locator("#aiStatus")).to_be_hidden()
                expect(page.locator("#stop")).to_be_hidden()

            start_native_server()
            recovered_status = page.evaluate(
                "async () => await (await fetch('/api/status', {cache:'no-store'})).json()"
            )
            assert recovered_status.get("ready") is True, recovered_status
            page.unroute(base_url + "/")
            page.reload(wait_until="domcontentloaded")
            expect(page.locator("#aiStatus")).to_be_hidden()

            # Prove a new real model response succeeds and persists after the
            # second restart, not merely that the HTTP health endpoint recovered.
            page.locator("#new").click()
            page.locator("#prompt").fill(
                "What is GNU/Linux? Answer in one concise factual sentence."
            )
            page.locator("#form").evaluate("(form) => form.requestSubmit()")
            page.wait_for_function(
                """() => {
                    const nodes = document.querySelectorAll("#messages .msg.assistant .text");
                    const element = nodes[nodes.length - 1];
                    return Boolean(element && !element.classList.contains("stream-live")
                        && (element.innerText || "").trim().length >= 20);
                }""",
                timeout=1800000,
            )
            expect(page.locator("#aiStatus")).to_be_hidden()
            expect(page.locator("#stop")).to_be_hidden()
            recovered_answer = page.locator("#messages .msg.assistant .text").last.inner_text().strip()
            page.reload(wait_until="domcontentloaded")
            expect(page.locator("#messages .msg.assistant .text").last).to_have_text(
                recovered_answer, timeout=30000
            )
        finally:
            browser.close()
