from sifo.runtime.webchat import WEB_CHAT_HTML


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
    assert 'fetch("/api/cancel"' in WEB_CHAT_HTML
    assert 'fetch("/api/status?request_id="' in WEB_CHAT_HTML
    assert "function stopGeneration()" in WEB_CHAT_HTML
    assert "@keyframes equalize" in WEB_CHAT_HTML
    assert "@keyframes spin" in WEB_CHAT_HTML



def test_chat_ui_is_english():
    assert '<html lang="en">' in WEB_CHAT_HTML
    assert "New chat" in WEB_CHAT_HTML
    assert "CONVERSATIONS" in WEB_CHAT_HTML
    assert "Settings" in WEB_CHAT_HTML
    assert "Menyiapkan" not in WEB_CHAT_HTML
    assert "Percakapan" not in WEB_CHAT_HTML
