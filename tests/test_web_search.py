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
