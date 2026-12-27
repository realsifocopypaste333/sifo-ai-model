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
