from __future__ import annotations

import sys
from types import SimpleNamespace

from sifo.runtime.ollama_native_bridge import _search_duckduckgo


def test_web_search_uses_auto_then_multi_backend_fallback(monkeypatch):
    calls = []

    class FakeDDGS:
        def text(self, query, *, max_results, backend):
            calls.append((query, max_results, backend))
            if backend == "auto":
                return []
            return [
                {
                    "title": "SIFO native search",
                    "href": "https://example.org/docs",
                    "body": "A relevant result.",
                    "date": "2026-12-01",
                },
                {
                    "title": "Unsafe scheme",
                    "href": "javascript:alert(1)",
                    "body": "Must be discarded.",
                },
                {
                    "title": "Credentials in URL",
                    "href": "https://user:pass@example.org/private",
                    "body": "Must be discarded.",
                },
            ]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    results = _search_duckduckgo("SIFO native", "web")

    assert calls == [
        ("SIFO native", 12, "auto"),
        ("SIFO native", 12, "bing,brave,google"),
    ]
    assert results == [
        {
            "title": "SIFO native search",
            "url": "https://example.org/docs",
            "domain": "example.org",
            "source": "",
            "snippet": "A relevant result.",
            "date": "2026-12-01",
        }
    ]


def test_news_search_uses_news_provider_and_accepts_news_url_shape(monkeypatch):
    calls = []

    class FakeDDGS:
        def news(self, query, *, max_results, backend):
            calls.append((query, max_results, backend))
            return [{
                "title": "SIFO news item",
                "url": "https://news.example.org/story",
                "source": "Example News",
                "body": "A dated news result.",
                "date": "2026-12-20",
            }]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    results = _search_duckduckgo("SIFO news", "news")

    assert calls == [("SIFO news", 12, "auto")]
    assert results[0]["url"] == "https://news.example.org/story"
    assert results[0]["domain"] == "news.example.org"
    assert results[0]["source"] == "Example News"
    assert results[0]["date"] == "2026-12-20"



def test_public_page_url_validation_blocks_private_and_local_addresses():
    import pytest
    from sifo.runtime.ollama_native_bridge import _validate_public_web_url

    for url in (
        "http://127.0.0.1/",
        "http://localhost/",
        "http://10.0.0.2/",
        "http://192.168.1.10/",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "https://user:password@example.org/",
    ):
        with pytest.raises(ValueError):
            _validate_public_web_url(url)


def test_public_page_url_validation_resolves_only_public_addresses(monkeypatch):
    import socket
    from sifo.runtime.ollama_native_bridge import _validate_public_web_url

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))],
    )
    assert _validate_public_web_url("https://example.org/path") == "https://example.org/path"

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, type: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.4", port))],
    )
    import pytest
    with pytest.raises(ValueError, match="Private"):
        _validate_public_web_url("https://internal.example.org/path")


def test_readable_page_parser_excludes_script_and_style_content():
    from sifo.runtime.ollama_native_bridge import _ReadablePageParser

    parser = _ReadablePageParser()
    parser.feed("""
        <html><head><title>Example source</title><style>.secret{}</style></head>
        <body><main><h1>Public heading</h1><p>Readable paragraph.</p>
        <script>window.secret='not displayed'</script></main></body></html>
    """)
    parser.close()
    title, content = parser.result()

    assert title == "Example source"
    assert "Public heading" in content
    assert "Readable paragraph." in content
    assert "not displayed" not in content
    assert ".secret" not in content
