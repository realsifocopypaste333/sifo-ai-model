from sifo.cli import ollama_status


def test_ollama_status_is_graceful_when_unavailable():
    result = ollama_status("http://127.0.0.1:1")
    assert result["available"] is False
    assert result["url"] == "http://127.0.0.1:1"
