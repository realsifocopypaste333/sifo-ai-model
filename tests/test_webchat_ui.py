from sifo.runtime.webchat import WEB_CHAT_HTML


def test_active_conversation_is_restored_after_reload():
    assert 'ACTIVE_CHAT_KEY="sifo-webchat-active-v1"' in WEB_CHAT_HTML
    assert 'localStorage.setItem(ACTIVE_CHAT_KEY,active||"")' in WEB_CHAT_HTML
    assert 'const savedActive=localStorage.getItem(ACTIVE_CHAT_KEY)' in WEB_CHAT_HTML
    assert 'active=selected?selected.id' in WEB_CHAT_HTML
    assert 'open.onclick=()=>{active=c.id;save();render();closeMobileSidebar()}' in WEB_CHAT_HTML
    # The real-browser acceptance tests also verify the answer remains visible after reload.






def test_new_chat_queues_messages_in_their_own_conversation_during_active_requests():
    assert 'id="new" type="button"' in WEB_CHAT_HTML
    start = WEB_CHAT_HTML.index("function fresh(){")
    end = WEB_CHAT_HTML.index("function hideChat(", start)
    handler = WEB_CHAT_HTML[start:end]
    assert "const previousRequestActive=busy" in handler
    assert "return c" in handler
    assert "Messages here are queued separately from the active conversation" in handler
    assert "function queueSend(value)" in WEB_CHAT_HTML
    assert "sendQueue=sendQueue.then(run,run)" in WEB_CHAT_HTML
    assert "async function send(value,c,filesToUpload)" in WEB_CHAT_HTML
    assert "activeRequestConversationId=c.id" in WEB_CHAT_HTML
    assert "activeRequestConversationId===active" in WEB_CHAT_HTML
    assert 'if(busy){notify("The previous response is still running' not in WEB_CHAT_HTML
    assert '$("new").onclick=fresh' in WEB_CHAT_HTML
    assert '$("form").onsubmit=e=>{e.preventDefault();queueSend($("prompt").value)}' in WEB_CHAT_HTML

def test_new_chat_empty_state_hides_and_clears_previous_message_dom():
    assert ".welcome[hidden],.messages[hidden]{display:none!important}" in WEB_CHAT_HTML
    render_start = WEB_CHAT_HTML.index("function render(){")
    render_end = WEB_CHAT_HTML.index("function fresh(){", render_start)
    empty_state = WEB_CHAT_HTML[render_start:render_end]
    assert 'w.hidden=false;m.hidden=true;m.replaceChildren()' in empty_state
    assert 'activityConversationId=null' in WEB_CHAT_HTML
    assert 'messages.dataset.conversationId=c.id' in WEB_CHAT_HTML


def test_chat_removal_only_hides_conversation_data():
    assert "function hideChat(chatId)" in WEB_CHAT_HTML
    assert "c.hidden=true" in WEB_CHAT_HTML
    assert "function restoreChat(chatId)" in WEB_CHAT_HTML
    assert "localStorage.setItem(CHAT_KEY,JSON.stringify(chats))" in WEB_CHAT_HTML
    assert "chats=chats.filter" not in WEB_CHAT_HTML


def test_chat_ui_exposes_personalization_and_backup():
    assert 'option value="light"' in WEB_CHAT_HTML
    assert 'option value="system"' in WEB_CHAT_HTML
    assert 'id="fontSize"' in WEB_CHAT_HTML
    assert 'id="font"' in WEB_CHAT_HTML
    assert "function exportChats()" in WEB_CHAT_HTML



def test_chat_ui_exposes_stop_control_and_live_inference_details():
    assert 'id="stop"' in WEB_CHAT_HTML
    assert 'id="aiStatus"' in WEB_CHAT_HTML
    assert 'id="metricElapsed"' in WEB_CHAT_HTML
    assert 'id="metricPrompt"' in WEB_CHAT_HTML
    assert 'id="metricGenerated"' in WEB_CHAT_HTML
    assert 'id="metricGeneratedChars"' in WEB_CHAT_HTML
    assert "function countVisibleCharacters(value)" in WEB_CHAT_HTML
    assert "granularity:\"grapheme\"" in WEB_CHAT_HTML
    assert "function updateMessageCharacterCount(textElement,countElement)" in WEB_CHAT_HTML
    assert "className=\"message-char-count\"" in WEB_CHAT_HTML
    assert "updateGeneratedCharacterMetric(visibleText)" in WEB_CHAT_HTML
    assert 'String(latest.innerText||latest.textContent||"")' in WEB_CHAT_HTML
    assert 'function finishActivity(completed,summary="")' in WEB_CHAT_HTML
    assert '"Response complete"' in WEB_CHAT_HTML
    assert "panel.hidden=pollNative||conversationId!==active" in WEB_CHAT_HTML
    assert '!activityConversationId||activityConversationId!==active||(!runtimeStatusAcknowledged&&busy&&busyLabel!=="SEARCH")' in WEB_CHAT_HTML
    assert '$("aiStatus").hidden=true;activityConversationId=null' in WEB_CHAT_HTML
    assert "RUNTIME_STATUS_ACK_TIMEOUT_MS=15000" in WEB_CHAT_HTML
    assert "runtimeStartupTimedOut=true;if(requestController)requestController.abort()" in WEB_CHAT_HTML
    assert "The local runtime did not acknowledge this request within " in WEB_CHAT_HTML
    assert "void autoSaveConversation(c)" in WEB_CHAT_HTML
    assert 'planning:["Preparing response","Selecting a response route and gathering relevant context"]' in WEB_CHAT_HTML
    assert "Math.max(backendElapsed,clientElapsed).toFixed(1)" in WEB_CHAT_HTML
    assert '"final count"' in WEB_CHAT_HTML
    assert '$("aiStatus").hidden=true;activityConversationId=null' in WEB_CHAT_HTML
    assert 'fetch("/api/cancel"' in WEB_CHAT_HTML
    assert 'fetch("/api/status?request_id="' in WEB_CHAT_HTML
    assert "function stopGeneration()" in WEB_CHAT_HTML
    assert 'searching:["Searching public sources","Querying independent public search providers"]' in WEB_CHAT_HTML
    assert 'startActivity({phase:"searching"' in WEB_CHAT_HTML
    assert "requestStartedAt=Date.now()" in WEB_CHAT_HTML
    assert "directTimedOut=true;sendController.abort()" in WEB_CHAT_HTML
    assert "Search timed out after " in WEB_CHAT_HTML
    assert "void autoSaveSearchResults(result)" in WEB_CHAT_HTML
    assert "@keyframes equalize" in WEB_CHAT_HTML
    assert "@keyframes spin" in WEB_CHAT_HTML




def test_streamed_chat_uses_incremental_dom_updates_and_throttled_metrics():
    assert 'let pendingLiveText="",livePaint=0,lastPaintedText="",lastMetricPaint=0' in WEB_CHAT_HTML
    assert "target.firstChild.appendData(delta)" in WEB_CHAT_HTML
    assert 'const currentDomText=target.textContent||""' in WEB_CHAT_HTML
    assert "if(currentDomText!==lastPaintedText)" in WEB_CHAT_HTML
    assert "if(currentDomText!==pendingLiveText)" in WEB_CHAT_HTML
    assert "now-lastMetricPaint>=250" in WEB_CHAT_HTML
    assert "paintLiveText(true)" in WEB_CHAT_HTML
    assert "panel.scrollTop=panel.scrollHeight" in WEB_CHAT_HTML
    start = WEB_CHAT_HTML.index("function updateMessageCharacterCount(")
    end = WEB_CHAT_HTML.index("function updateActivity(", start)
    counter = WEB_CHAT_HTML[start:end]
    assert ".innerText" not in counter
    assert "textElement.textContent" in counter


def test_chat_ui_is_english():
    assert '<html lang="en">' in WEB_CHAT_HTML
    assert "New chat" in WEB_CHAT_HTML
    assert "CONVERSATIONS" in WEB_CHAT_HTML
    assert "Settings" in WEB_CHAT_HTML
    assert "Menyiapkan" not in WEB_CHAT_HTML
    assert "Percakapan" not in WEB_CHAT_HTML



def test_web_chat_has_extended_themes_accent_palette_and_collapsible_sidebar():
    for theme in ("midnight", "dark", "graphite", "ocean", "forest", "sakura", "light", "system"):
        assert f'<option value="{theme}">' in WEB_CHAT_HTML
    for accent in ("lime", "blue", "violet", "orange", "sky", "rose", "teal", "cyan",
                   "pink", "red", "amber", "emerald", "indigo"):
        assert f'data-value="{accent}"' in WEB_CHAT_HTML
    assert 'id="menu"' in WEB_CHAT_HTML
    assert 'id="mobileOverlay"' in WEB_CHAT_HTML
    assert "sidebar-collapsed" in WEB_CHAT_HTML
    assert "function toggleSidebar()" in WEB_CHAT_HTML


def test_web_and_media_search_use_the_chat_composer_not_a_separate_workspace():
    assert 'id="webSearchBtn"' not in WEB_CHAT_HTML
    assert 'id="webSearchView"' not in WEB_CHAT_HTML
    assert 'id="webSearchForm"' not in WEB_CHAT_HTML
    assert "function detectDirectSearch(value)" in WEB_CHAT_HTML
    assert "async function performDirectSearch(direct,signal)" in WEB_CHAT_HTML
    assert 'fetch("/api/web-search?"' in WEB_CHAT_HTML
    assert 'fetch("/api/media-search?"' in WEB_CHAT_HTML
    assert 'role:"web_search"' in WEB_CHAT_HTML
    assert "function renderWebSearchMessage(item)" in WEB_CHAT_HTML
    assert "WEB SEARCH · INDEPENDENT · NOT SENT TO AI" in WEB_CHAT_HTML


def test_web_and_media_search_expose_prev_next_pagination():
    assert "async function navigateWebSearchPage(item,page,button)" in WEB_CHAT_HTML
    assert 'page:String(page)' in WEB_CHAT_HTML
    assert "function navigateMediaSearchPage(item,page,button)" in WEB_CHAT_HTML
    assert "search-pagination" in WEB_CHAT_HTML
    assert 'status.textContent="Page "+(kind==="image"?imagePage:mediaPage)' in WEB_CHAT_HTML
    assert "media.view_page=imagePage+1" in WEB_CHAT_HTML
    assert "media.view_page=imagePage-1" in WEB_CHAT_HTML


def test_media_search_renders_201_photo_gallery_and_verified_archive_download():
    assert 'role:"media_search"' in WEB_CHAT_HTML
    assert "function renderMediaSearchMessage(item)" in WEB_CHAT_HTML
    assert "201 downloaded, deduplicated image files" in WEB_CHAT_HTML
    assert "Download all " in WEB_CHAT_HTML
    assert 'safeLocalMediaPath(media.archive_url,"archive")' in WEB_CHAT_HTML
    assert "verified 7Z archive" in WEB_CHAT_HTML


def test_media_search_renders_lazy_official_players_for_multiple_platforms():
    assert "navigateMediaSearchPage(item,mediaPage+1,next)" in WEB_CHAT_HTML
    assert "navigateMediaSearchPage(item,mediaPage-1,previous)" in WEB_CHAT_HTML
    assert '"← Prev"' in WEB_CHAT_HTML
    assert '"Next →"' in WEB_CHAT_HTML
    assert "imagePageSize=24" in WEB_CHAT_HTML
    assert "function safeMediaEmbed(platform,value)" in WEB_CHAT_HTML
    for provider in ("YouTube", "Bilibili", "Odysee", "PeerTube", "Vimeo", "Dailymotion"):
        assert f'platform==="{provider}"' in WEB_CHAT_HTML
    assert "media-video-preview" in WEB_CHAT_HTML
    assert "media-play" in WEB_CHAT_HTML
    assert 'open.textContent="Open on "+platform+" ↗"' in WEB_CHAT_HTML
    assert "media-open" in WEB_CHAT_HTML
    assert 'if(x.role==="media_search"){x.conversationId=c.id;m.append(renderMediaSearchMessage(x));return}' in WEB_CHAT_HTML


def test_direct_search_user_requests_and_results_never_enter_the_native_ai_prompt():
    assert 'directSearch:true' in WEB_CHAT_HTML
    assert 'const requestMessages=c.messages.filter(m=>(m.role==="user"&&!m.directSearch)||m.role==="assistant").map' in WEB_CHAT_HTML
    assert "messages:requestMessages" in WEB_CHAT_HTML
    assert 'if(x.role==="web_search"){m.append(renderWebSearchMessage(x));return}' in WEB_CHAT_HTML


def test_video_search_has_a_2000_card_per_conversation_cap():
    assert "const VIDEO_SEARCH_MAX_PER_CHAT=2000" in WEB_CHAT_HTML
    assert "function countConversationVideos(conversation)" in WEB_CHAT_HTML
    assert 'direct?.kind==="video"&&countConversationVideos(c)>=VIDEO_SEARCH_MAX_PER_CHAT' in WEB_CHAT_HTML
    assert "seen_pages" in WEB_CHAT_HTML
    assert 'kind==="video"&&remainingVideos<=0' in WEB_CHAT_HTML



def test_web_search_can_add_readable_source_pages_to_chat():
    assert 'fetch("/api/web-page?"' in WEB_CHAT_HTML
    assert 'role:"web_page"' in WEB_CHAT_HTML
    assert "function renderWebPageMessage(item)" in WEB_CHAT_HTML
    assert "SOURCE PAGE · INDEPENDENT · NOT SENT TO AI" in WEB_CHAT_HTML
    assert 'if(x.role==="web_page"){m.append(renderWebPageMessage(x));return}' in WEB_CHAT_HTML
    assert 'const requestMessages=c.messages.filter(m=>(m.role==="user"&&!m.directSearch)||m.role==="assistant").map' in WEB_CHAT_HTML
    assert "messages:requestMessages" in WEB_CHAT_HTML
    renderer = WEB_CHAT_HTML.split("function renderWebSearchMessage(item){", 1)[1].split(
        "function detectDirectSearch", 1
    )[0]
    assert 'read.textContent="Show article in chat"' in renderer
    assert 'link.onclick=()=>readWebPage(parsed.href,read)' in renderer
    assert 'open.textContent="Open source page' not in renderer
    assert 'target="_blank"' not in renderer



def test_chat_ui_uses_streaming_fetch_and_decodes_ndjson_heartbeats():
    assert "async function readChatStream(response,onText)" in WEB_CHAT_HTML
    assert "stream:true,options:" in WEB_CHAT_HTML
    assert "The SIFO stream ended before its completion frame." in WEB_CHAT_HTML


def test_chat_ui_renders_partial_assistant_text_before_stream_completion():
    assert "onText(answer)" in WEB_CHAT_HTML
    assert "pendingLiveText=partial" in WEB_CHAT_HTML
    assert "requestAnimationFrame(paintLiveText)" in WEB_CHAT_HTML
    assert 'row.dataset.messageIndex=String(index)' in WEB_CHAT_HTML
    assert 'txt.classList.add("stream-live")' in WEB_CHAT_HTML
    assert "if(busy&&activeRequestConversationId===c.id&&!c.messages.some(x=>x.streaming))" in WEB_CHAT_HTML


def test_chat_ui_mounts_live_draft_before_network_wait_and_uses_stable_message_identity():
    request_messages = WEB_CHAT_HTML.index("const requestMessages=c.messages.filter")
    live_draft = WEB_CHAT_HTML.index(
        'liveDraft={role:"assistant",content:"",streaming:true,streamId:id()}', request_messages
    )
    network_request = WEB_CHAT_HTML.index('const r=await fetch("/api/chat"', live_draft)
    assert request_messages < live_draft < network_request
    assert "messages:requestMessages" in WEB_CHAT_HTML
    assert "row.dataset.messageId=String(x.streamId)" in WEB_CHAT_HTML
    assert "if(active!==c.id)return" in WEB_CHAT_HTML
    assert "data-message-id" in WEB_CHAT_HTML
    assert 'let row=$("messages").querySelector(\'[data-message-id="\'+liveDraft.streamId+\'"]\');let target=row&&row.querySelector(".text")' in WEB_CHAT_HTML
    assert 'if(!target){render();row=$("messages").querySelector(\'[data-message-id="\'+liveDraft.streamId+\'"]\');target=row&&row.querySelector(".text")}' in WEB_CHAT_HTML


def test_embedded_webchat_javascript_parses_when_node_is_available(tmp_path):
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        import pytest
        pytest.skip("Node.js is unavailable; Python UI checks still run.")
    script = WEB_CHAT_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
    path = tmp_path / "sifo-webchat.js"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [node, "--check", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_direct_search_classifier_routes_indonesian_and_english_commands(tmp_path):
    import json
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is unavailable; embedded JavaScript syntax is tested separately.")
    script = WEB_CHAT_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
    start = script.index("function detectDirectSearch(value){")
    end = script.index("function safeExternalUrl(value){", start)
    classifier = script[start:end]
    samples = [
        "Cari foto Sakura",
        "tolong carikan gambar Shila idol penguin",
        "look up photos of Sakura",
        "search for Sakura videos",
        "find anime videos on YouTube",
        "play music from Joe Hisaishi",
        "download images of Rafflesia from the web",
        "search for OLMo docs on the web",
        "look up online Vulkan compute",
        "cari berita SQLite",
        "apa itu foto Sakura?",
        "Can you explain videos?",
        "tolong jelaskan foto Sakura",
        "I love music",
        "aku suka lagu",
        "in ayumi hamasaki in wikipedia",
        "Ayumi Hamasaki on Wikipedia",
        "Wikipedia: Ayumi Hamasaki",
        "search Ayumi Hamasaki on Wikipedia",
    ]
    program = (
        classifier
        + chr(10) + "const samples = " + json.dumps(samples)
        + "; console.log(JSON.stringify(samples.map(detectDirectSearch)));"
    )
    path = tmp_path / "direct-search-classifier.js"
    path.write_text(program, encoding="utf-8")
    result = subprocess.run([node, str(path)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    parsed = json.loads(result.stdout)
    assert parsed[0] == {"kind": "image", "query": "Sakura"}
    assert parsed[1] == {"kind": "image", "query": "Shila idol penguin"}
    assert parsed[2] == {"kind": "image", "query": "Sakura"}
    assert parsed[3] == {"kind": "video", "query": "Sakura"}
    assert parsed[4] == {"kind": "video", "query": "anime"}
    assert parsed[5] == {"kind": "audio", "query": "Joe Hisaishi"}
    assert parsed[6] == {"kind": "image", "query": "Rafflesia"}
    assert parsed[7] == {"kind": "web", "query": "OLMo docs"}
    assert parsed[8] == {"kind": "web", "query": "Vulkan compute"}
    assert parsed[9] == {"kind": "news", "query": "SQLite"}
    assert all(parsed[index] is None for index in (10, 11, 12, 13, 14))
    assert parsed[15] == {"kind": "web", "query": "ayumi hamasaki", "source": "wikipedia"}
    assert parsed[16] == {"kind": "web", "query": "Ayumi Hamasaki", "source": "wikipedia"}
    assert parsed[17] == {"kind": "web", "query": "Ayumi Hamasaki", "source": "wikipedia"}
    assert parsed[18] == {"kind": "web", "query": "Ayumi Hamasaki", "source": "wikipedia"}


def test_ai_stop_waits_for_server_cancellation_ack_instead_of_aborting_chat_fetch():
    start = WEB_CHAT_HTML.index("async function stopGeneration(){")
    end = WEB_CHAT_HTML.index("function toggleSidebar()", start)
    stop_handler = WEB_CHAT_HTML[start:end]
    assert 'if(!busy||!activeRequestId||activeRequestConversationId!==active)return;' in stop_handler
    assert 'if(busyLabel==="SEARCH"){stopAccepted=true;if(requestController)requestController.abort();return}' in stop_handler
    assert 'data.accepted===true||data.cancelled===true' in stop_handler
    assert "requestController.abort()" not in stop_handler[stop_handler.index('fetch("/api/cancel"'):]
    assert "Generation may still be active." in stop_handler


def test_wikipedia_queries_are_direct_searches_and_excluded_from_ai_prompts():
    assert 'const wikiSuffix=' in WEB_CHAT_HTML
    assert 'if(direct){' in WEB_CHAT_HTML
    assert 'fetch("/api/web-search?"' in WEB_CHAT_HTML
    assert 'fetch("/api/chat"' in WEB_CHAT_HTML
    assert 'const requestMessages=c.messages.filter(m=>(m.role==="user"&&!m.directSearch)||m.role==="assistant").map' in WEB_CHAT_HTML
    assert "messages:requestMessages" in WEB_CHAT_HTML


def test_direct_search_classifier_routes_web_wikipedia_audio_images_video_and_games_without_ai(tmp_path):
    import json
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is unavailable; embedded JavaScript syntax is tested separately.")
    script = WEB_CHAT_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
    start = script.index("function detectDirectSearch(value){")
    end = script.index("function safeExternalUrl(value){", start)
    classifier = script[start:end]
    samples = [
        "find ayumi hamasaki on wikipedia",
        "find Ayumi Hamasaki from Wikipedia",
        "cari Ayumi Hamasaki di Wikipedia",
        "in ayumi hamasaki in wikipedia",
        "find songs by Ayumi Hamasaki",
        "search Ayumi Hamasaki music",
        "find images of Ayumi Hamasaki",
        "find videos of Ayumi Hamasaki",
        "find Ayumi Hamasaki",
        "find games about Ayumi Hamasaki",
        "search Ayumi Hamasaki Fandom wiki",
        "find Ayumi Hamasaki on Wikipedia and official sources",
        "search Ayumi Hamasaki on YouTube",
        "I love Ayumi Hamasaki music",
        "Explain music search",
        "Can you explain videos?",
        "tolong jelaskan foto Sakura",
    ]
    program = (
        classifier
        + chr(10) + "const samples = " + json.dumps(samples)
        + "; console.log(JSON.stringify(samples.map(detectDirectSearch)));"
    )
    path = tmp_path / "expanded-direct-search-classifier.js"
    path.write_text(program, encoding="utf-8")
    result = subprocess.run([node, str(path)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    parsed = json.loads(result.stdout)
    assert parsed[0] == {"kind": "web", "query": "ayumi hamasaki", "source": "wikipedia"}
    assert parsed[1] == {"kind": "web", "query": "Ayumi Hamasaki", "source": "wikipedia"}
    assert parsed[2] == {"kind": "web", "query": "Ayumi Hamasaki", "source": "wikipedia"}
    assert parsed[3] == {"kind": "web", "query": "ayumi hamasaki", "source": "wikipedia"}
    assert parsed[4] == {"kind": "audio", "query": "Ayumi Hamasaki"}
    assert parsed[5] == {"kind": "audio", "query": "Ayumi Hamasaki"}
    assert parsed[6] == {"kind": "image", "query": "Ayumi Hamasaki"}
    assert parsed[7] == {"kind": "video", "query": "Ayumi Hamasaki"}
    assert parsed[8] == {"kind": "web", "query": "Ayumi Hamasaki"}
    assert parsed[9] == {"kind": "web", "query": "games Ayumi Hamasaki"}
    assert parsed[10] == {"kind": "web", "query": "Ayumi Hamasaki (site:fandom.com OR site:wikia.com)"}
    assert parsed[11] == {
        "kind": "web",
        "query": 'Ayumi Hamasaki ("official website" OR "official source")',
        "source": "wikipedia",
    }
    assert parsed[12] == {"kind": "video", "query": "Ayumi Hamasaki"}
    assert all(parsed[index] is None for index in (13, 14, 15, 16))



def test_web_search_cards_show_which_independent_source_angle_found_each_result():
    assert 'if(result.research_angle){const angle=document.createElement("span")' in WEB_CHAT_HTML
    assert 'angle.textContent="Research angle: "+String(result.research_angle)' in WEB_CHAT_HTML



def test_wikipedia_direct_search_has_bilingual_source_panel_and_article_images():
    assert 'directSource="wikipedia"' in WEB_CHAT_HTML
    assert 'params.set("source",direct.source)' in WEB_CHAT_HTML
    assert 'search.source==="wikipedia"' in WEB_CHAT_HTML
    assert "Ditemukan langsung di Wikipedia" in WEB_CHAT_HTML
    assert "Tanpa AI untuk pencarian ini" in WEB_CHAT_HTML
    assert 'imageUrl.hostname==="upload.wikimedia.org"' in WEB_CHAT_HTML



def test_web_reader_loads_original_html_only_on_demand_and_sanitizes_dom():
    assert 'fetch("/api/web-reader?"+new URLSearchParams({url:url.href})' in WEB_CHAT_HTML
    assert 'function readOriginalWebPage(sourceUrl,button,container)' in WEB_CHAT_HTML
    assert 'function renderOriginalSourceMarkup(container,markup,sourceUrl)' in WEB_CHAT_HTML
    assert 'function sanitizeOriginalSourceNode(node,baseUrl)' in WEB_CHAT_HTML
    assert 'new DOMParser().parseFromString(String(markup??""),"text/html")' in WEB_CHAT_HTML
    assert '["SCRIPT","STYLE","NOSCRIPT","OBJECT","EMBED","APPLET","PORTAL","FOREIGNOBJECT","SVG","MATH","CANVAS","TEMPLATE","LINK","META","BASE"]' in WEB_CHAT_HTML
    assert 'node.getAttribute("src"),baseUrl,"resource"' in WEB_CHAT_HTML
    assert 'clone.href=href;clone.rel="noopener noreferrer"' in WEB_CHAT_HTML
    assert 'clone.target="_blank"' not in WEB_CHAT_HTML
    sanitizer = WEB_CHAT_HTML.split("function sanitizeOriginalSourceNode(node,baseUrl){", 1)[1].split(
        "function renderOriginalSourceMarkup", 1
    )[0]
    assert 'link.target="_blank"' not in sanitizer
    assert 'container.onclick=event=>' in WEB_CHAT_HTML
    assert 'readOriginalWebPage(href,null,container)' in WEB_CHAT_HTML
    assert 'container.replaceChildren(fragment)' in WEB_CHAT_HTML
    assert 'fullPage.textContent=page.reader_error?"Retry text extraction":"Read full page in chat"' in WEB_CHAT_HTML
    assert "async function mountLiveWebsiteInline(container,sourceUrl,readerError=" in WEB_CHAT_HTML
    assert 'fetch("/api/web-frame-check?"' in WEB_CHAT_HTML
    assert WEB_CHAT_HTML.index("function mountLiveWebsiteInline(") < WEB_CHAT_HTML.index("async function readOriginalWebPage(")
    assert 'frame.setAttribute("sandbox","allow-scripts allow-same-origin allow-forms")' in WEB_CHAT_HTML
    assert 'livePage.textContent=page.reader_error?"Try live website inside chat":"View live website in chat"' in WEB_CHAT_HTML
    assert "web-live-frame" in WEB_CHAT_HTML
    assert 'reader_error:String(error.message||error)' in WEB_CHAT_HTML
    assert 'original=document.createElement("p")' in WEB_CHAT_HTML
    assert 'conversation.messages.push({role:"web_page",page})' in WEB_CHAT_HTML
    assert 'role:"web_reader"' not in WEB_CHAT_HTML



def test_original_page_resource_urls_resolve_relatives_and_reject_local_hosts(tmp_path):
    import json
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is unavailable; embedded JavaScript syntax is tested separately.")
    script = WEB_CHAT_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
    start = script.index("function safeOriginalResourceUrl(value,baseUrl,kind=")
    end = script.index("function sanitizeOriginalInlineStyle(value)", start)
    helper = script[start:end]
    program = (
        helper
        + chr(10)
        + "const urls = "
        + json.dumps([
            ["../images/portrait.jpg", "https://example.org/articles/page", "image"],
            ["https://upload.wikimedia.org/portrait.jpg", "https://example.org/", "image"],
            ["http://127.0.0.1/latest", "https://example.org/", "image"],
            ["http://10.0.0.4/private", "https://example.org/", "image"],
            ["http://192.168.1.5/router", "https://example.org/", "image"],
            ["http://[::1]/local", "https://example.org/", "image"],
        ])
        + "; console.log(JSON.stringify(urls.map(([value, base, kind]) => safeOriginalResourceUrl(value, base, kind))));"
    )
    path = tmp_path / "original-source-url.js"
    path.write_text(program, encoding="utf-8")
    result = subprocess.run([node, str(path)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    parsed = json.loads(result.stdout)
    assert parsed[0] == "https://example.org/images/portrait.jpg"
    assert parsed[1] == "https://upload.wikimedia.org/portrait.jpg"
    assert parsed[2:] == ["", "", "", ""]


def test_chat_composer_supports_file_attachments_and_drag_drop():
    assert 'id="attachButton"' in WEB_CHAT_HTML
    assert 'id="fileInput"' in WEB_CHAT_HTML
    assert 'id="pendingFiles"' in WEB_CHAT_HTML
    assert 'multiple hidden accept=' in WEB_CHAT_HTML
    assert "function queueFiles(fileList)" in WEB_CHAT_HTML
    assert "addEventListener(\"drop\"" in WEB_CHAT_HTML
    assert 'fetch("/api/attachments"' in WEB_CHAT_HTML
    assert "uploadPendingFiles(c.id,filesToUpload)" in WEB_CHAT_HTML
    assert "attachment_ids:m.attachments.map(a=>a.id)" in WEB_CHAT_HTML


def test_chat_attachments_can_be_previewed_and_deleted():
    assert "function renderAttachmentCards(attachments,conversationId)" in WEB_CHAT_HTML
    assert 'file.category==="image"?"img":file.category' in WEB_CHAT_HTML
    assert '["image","audio","video"].includes(file.category)' in WEB_CHAT_HTML
    assert 'method:"DELETE"' in WEB_CHAT_HTML
    assert "Attachment and its stored content were deleted." in WEB_CHAT_HTML


def test_embedded_chat_javascript_has_valid_syntax(tmp_path):
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is unavailable; browser JavaScript syntax check skipped.")
    script = WEB_CHAT_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
    path = tmp_path / "sifo-webchat.js"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr



def test_webchat_exposes_explicit_knowledge_memory_controls_and_api_calls():
    assert 'id="memoryEnabled" type="checkbox" checked' in WEB_CHAT_HTML
    assert 'id="rememberChat"' in WEB_CHAT_HTML
    assert 'id="includeMemoryAttachments"' in WEB_CHAT_HTML
    assert 'id="memoryQuery"' in WEB_CHAT_HTML
    assert "async function rememberCurrentConversation()" in WEB_CHAT_HTML
    assert "approved:true,conversation_id:conversation.id" in WEB_CHAT_HTML
    assert 'include_attachments:$("includeMemoryAttachments").checked' in WEB_CHAT_HTML
    assert 'fetch("/api/memory/search?"' in WEB_CHAT_HTML
    assert 'fetch("/api/memory/forget"' in WEB_CHAT_HTML
    assert "memory_enabled:prefs.memoryEnabled===true" in WEB_CHAT_HTML



def test_webchat_supports_reviewed_only_memory_and_promoting_records():
    assert 'id="memoryReviewedOnly" type="checkbox" checked' in WEB_CHAT_HTML
    assert "memory_reviewed_only:prefs.memoryReviewedOnly!==false" in WEB_CHAT_HTML
    assert 'fetch("/api/memory/review"' in WEB_CHAT_HTML
    assert 'review.textContent="Mark reviewed"' in WEB_CHAT_HTML



def test_settings_show_answer_orchestration_catalogue_stats():
    assert 'id="answerOrchestrationStats"' in WEB_CHAT_HTML
    assert 'fetch("/api/answer-orchestration"' in WEB_CHAT_HTML
    assert "refreshAnswerOrchestrationStats()" in WEB_CHAT_HTML
    assert "theoretical combinations" in WEB_CHAT_HTML
    assert "info.workflow_blueprints" in WEB_CHAT_HTML
    assert "info.workflow_stages" in WEB_CHAT_HTML
    assert "info.scenarios_recorded" in WEB_CHAT_HTML
    assert "coordinator.average_latency_ms" in WEB_CHAT_HTML
    assert "coordinator.p95_latency_ms" in WEB_CHAT_HTML
    assert "Question families and variations flagged for human review" in WEB_CHAT_HTML
    assert "Variation combinations to evaluate" in WEB_CHAT_HTML



def test_learning_memory_and_research_preferences_are_forced_on():
    assert "generationProfileVersion:4" in WEB_CHAT_HTML
    for setting in ("memoryEnabled:true", "memoryReviewedOnly:true", "autoSaveChats:true", "autoSaveSearchSources:true", "autoWebSearch:true"):
        assert setting in WEB_CHAT_HTML
    assert "const FORCED_LEARNING_PREFS={memoryEnabled:true,memoryReviewedOnly:true,autoSaveChats:true,autoSaveSearchSources:true,autoWebSearch:true,generationProfileVersion:4}" in WEB_CHAT_HTML
    assert "function enforceLearningPrefs(){Object.assign(prefs,FORCED_LEARNING_PREFS)}" in WEB_CHAT_HTML
    assert '["memoryEnabled","memoryReviewedOnly","autoSaveChats","autoSaveSearchSources","autoWebSearch"].forEach(key=>{const control=$(key);control.checked=true;control.disabled=true})' in WEB_CHAT_HTML
    assert "memory_enabled:true,memory_reviewed_only:true,auto_web_search:true,auto_save_search_sources:true" in WEB_CHAT_HTML
    assert "prefs.autoSaveChats===true" in WEB_CHAT_HTML
    assert "prefs.autoSaveSearchSources!==true" in WEB_CHAT_HTML


def test_answer_coordinator_web_search_toggle_is_sent_to_native_chat():
    assert 'id="autoWebSearch" type="checkbox" checked' in WEB_CHAT_HTML
    assert "auto_web_search:prefs.autoWebSearch!==false" in WEB_CHAT_HTML
    assert 'prefs.autoWebSearch=$("autoWebSearch").checked' in WEB_CHAT_HTML
    assert "SIFO may search public sources when evidence is insufficient." in WEB_CHAT_HTML


def test_settings_show_question_families_flagged_for_human_review():
    assert 'id="answerOrchestrationReview"' in WEB_CHAT_HTML
    assert "coordinator.review_queue" in WEB_CHAT_HTML
    assert "coordinator.variation_review_queue" in WEB_CHAT_HTML
    assert "Question families and variations flagged for human review" in WEB_CHAT_HTML
    assert "Variation combinations to evaluate" in WEB_CHAT_HTML
    assert "Number(item.needs_work||0)+" in WEB_CHAT_HTML
    assert "Number(item.rated||0)+" in WEB_CHAT_HTML
    assert 'reasonLine.textContent="Feedback reasons · "+tagSummary' in WEB_CHAT_HTML


def test_answer_coordinator_sources_feedback_and_decision_are_rendered():
    assert "x.coordinator&&x.coordinator.decision" in WEB_CHAT_HTML
    assert "x.coordinator.plan_steps" in WEB_CHAT_HTML
    assert "Coordinator · " in WEB_CHAT_HTML
    assert 'strategy.textContent="Answer strategy · "+String(x.answerOrchestration.label)' in WEB_CHAT_HTML
    assert 'x.answerOrchestration.scenario_id' in WEB_CHAT_HTML
    assert 'x.coordinator.scenario_id' in WEB_CHAT_HTML
    assert "x.webSources" in WEB_CHAT_HTML
    assert 'fetch("/api/answer-orchestration/feedback"' in WEB_CHAT_HTML
    assert "body:JSON.stringify({route_id:x.answerOrchestration.route_id,outcome,tag})" in WEB_CHAT_HTML
    assert '["accuracy","Accuracy"]' in WEB_CHAT_HTML
    assert "answer-feedback-reason" in WEB_CHAT_HTML
    assert 'x.answerFeedback=outcome' in WEB_CHAT_HTML
    assert "feedbackStats.needs_work" in WEB_CHAT_HTML


def test_chat_discloses_answer_strategy_and_saved_knowledge_sources():
    assert "answer-strategy-note" in WEB_CHAT_HTML
    assert 'strategy.textContent="Answer strategy · "+String(x.answerOrchestration.label)' in WEB_CHAT_HTML
    assert 'liveDraft.answerOrchestration=data.sifo?.answer_orchestration||null' in WEB_CHAT_HTML
    assert 'liveDraft.answerVerification=data.sifo?.answer_verification||null' in WEB_CHAT_HTML
    assert "Citation integrity check" in WEB_CHAT_HTML
    assert "factual truth is not certified" in WEB_CHAT_HTML
    assert "memory-source-note" in WEB_CHAT_HTML
    assert 'lead.textContent="Saved knowledge used ("+x.memorySources.length+"): "' in WEB_CHAT_HTML
    assert 'link.href=safeUrl' in WEB_CHAT_HTML
    assert 'link.rel="noopener noreferrer"' in WEB_CHAT_HTML
    assert "liveDraft.memorySources=Array.isArray(data.sifo?.memory_sources)?data.sifo.memory_sources:[]" in WEB_CHAT_HTML


def test_streaming_chat_preserves_terminal_sifo_metadata():
    assert "sifo:terminal.sifo||{}" in WEB_CHAT_HTML
    assert "cancelled:Boolean(terminal.cancelled)" in WEB_CHAT_HTML


def test_font_settings_use_installed_gnu_linux_families_and_allow_larger_text():
    assert 'id="fontStatus"' in WEB_CHAT_HTML
    assert 'option value="system">System default (GNU/Linux)' in WEB_CHAT_HTML
    assert 'option value="serif">Generic serif' in WEB_CHAT_HTML
    assert 'option value="mono">Generic monospace' in WEB_CHAT_HTML
    assert 'fetch("/api/fonts"' in WEB_CHAT_HTML
    assert "async function loadSystemFonts()" in WEB_CHAT_HTML
    assert 'max="48"' in WEB_CHAT_HTML
    assert 'root.style.setProperty("--font",selectedFontStack(prefs.font))' in WEB_CHAT_HTML
    assert 'root.style.setProperty("--ui-font-scale"' in WEB_CHAT_HTML
    assert "loadSystemFonts()" in WEB_CHAT_HTML
    assert "font-size:calc(" in WEB_CHAT_HTML



def test_web_chat_includes_many_named_color_themes():
    themes = {
        "dracula", "nord", "catppuccin-mocha", "catppuccin-latte",
        "tokyo-night", "gruvbox-dark", "gruvbox-light",
        "solarized-dark", "solarized-light", "one-dark", "monokai",
        "github-dark", "github-light", "rose-pine", "everforest",
        "kanagawa", "ayu-dark", "high-contrast",
    }
    for theme in themes:
        assert f'<option value="{theme}">' in WEB_CHAT_HTML
        assert f':root[data-theme="{theme}"]' in WEB_CHAT_HTML
    assert '<optgroup label="Popular editor themes">' in WEB_CHAT_HTML
    assert '<optgroup label="Pastel & nature">' in WEB_CHAT_HTML
    assert 'prefs.theme=$("theme").value' in WEB_CHAT_HTML
    assert 'savePrefs()' in WEB_CHAT_HTML


def test_chat_stream_can_reset_a_buffered_draft_before_biography_retry():
    assert "item.sifo&&item.sifo.reset_response===true" in WEB_CHAT_HTML
    assert 'answer="";if(typeof onText==="function")onText(answer)' in WEB_CHAT_HTML


def test_wikipro_right_aligned_toc_wrapper_is_rendered_as_safe_responsive_navigation():
    assert "const navOpenPattern=/^ {0,3}<nav" in WEB_CHAT_HTML
    assert "const closeNavIndex=(startIndex)=>" in WEB_CHAT_HTML
    assert "const navBlocks=[]" in WEB_CHAT_HTML
    assert 'class="wikipro-toc" aria-label="Table of contents"' in WEB_CHAT_HTML
    assert ".wikipro-toc{float:right" in WEB_CHAT_HTML
    assert "@media(max-width:640px){.wikipro-toc{float:none" in WEB_CHAT_HTML


def test_wikipro_contents_links_resolve_to_real_unicode_heading_ids():
    assert r'text.replace(/\[([^\]]+)\]\(#([\p{L}\p{N}_-]+)\)/gu' in WEB_CHAT_HTML
    assert 'const headingIds=new Set()' in WEB_CHAT_HTML
    assert 'title.normalize("NFKC").toLowerCase()' in WEB_CHAT_HTML
    assert 'const base=title.normalize("NFKC").toLowerCase()' in WEB_CHAT_HTML
    assert 'const anchor=level===2?' in WEB_CHAT_HTML
    assert 'txt.innerHTML=md(x.content,x.answerOrchestration)' in WEB_CHAT_HTML


def test_chat_ui_uses_explicit_sampler_defaults_and_request_context():
    assert 'id="temp" type="number" min="0" max="2" step=".1" value="0"' in WEB_CHAT_HTML
    assert 'id="repeatPenalty" type="number" min="1" max="2" step=".01" value="1.15"' in WEB_CHAT_HTML
    assert 'id="contextTokens" type="number" min="1" max="32768" step="128" value="4096"' in WEB_CHAT_HTML
    assert 'id="tokens" type="number" min="1" max="1024" step="16" value="512"' in WEB_CHAT_HTML
    assert 'temperature:0,repeatPenalty:1.15,contextTokens:4096' in WEB_CHAT_HTML
    assert 'repeat_penalty:Math.max(1,Math.min(2' in WEB_CHAT_HTML
    assert 'num_ctx:Math.max(1,Math.min(32768' in WEB_CHAT_HTML
    assert 'temperature:Math.max(0,Math.min(2,Number.isFinite(Number($("temp").value))?Number($("temp").value):0))' in WEB_CHAT_HTML
    assert 'Number($("temp").value)||.7' not in WEB_CHAT_HTML
    assert 'Number($("repeatPenalty").value)||' not in WEB_CHAT_HTML
    assert 'generationProfileVersion!==3' in WEB_CHAT_HTML



def test_forced_learning_controls_are_locked_and_privacy_copy_is_explicit():
    for setting in ("memoryEnabled", "memoryReviewedOnly", "autoSaveChats", "autoSaveSearchSources", "autoWebSearch"):
        assert f'id="{setting}" type="checkbox" checked disabled' in WEB_CHAT_HTML
    assert "Automatic chat and search metadata capture is enforced ON" in WEB_CHAT_HTML
    assert "New records are unverified and cannot enter model context" in WEB_CHAT_HTML
