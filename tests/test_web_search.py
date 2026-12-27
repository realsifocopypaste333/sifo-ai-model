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


def test_image_search_downloads_201_unique_images_and_publishes_verified_archive(monkeypatch, tmp_path):
    import sifo.runtime.ollama_native_bridge as bridge

    class FakeDDGS:
        def images(self, query, *, max_results):
            assert max_results == 400
            return [
                {
                    "title": f"Red panda photo {index}",
                    "image": f"https://images.example.org/red-panda-{index}.jpg",
                    "url": f"https://photos.example.org/red-panda-{index}",
                    "source": "Example Photos",
                }
                for index in range(bridge.MEDIA_SEARCH_TARGET_IMAGES)
            ]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    monkeypatch.setattr(bridge, "_MEDIA_SEARCH_ROOT", tmp_path / "media-search")
    monkeypatch.setattr(
        bridge,
        "_safe_media_result_url",
        lambda value, https_only=True: value if str(value).startswith("https://") else "",
    )

    def fake_download(url):
        sequence = int(url.rsplit("-", 1)[1].split(".", 1)[0])
        return b"GIF89a" + sequence.to_bytes(4, "big"), ".gif", "image/gif"

    monkeypatch.setattr(bridge, "_download_public_image", fake_download)

    def fake_archive(folder, filenames):
        archive = folder / "photos.7z"
        archive.write_bytes(b"verified test archive")
        assert len(filenames) == bridge.MEDIA_SEARCH_TARGET_IMAGES
        return archive

    monkeypatch.setattr(bridge, "_create_verified_7z", fake_archive)
    payload = bridge._search_media_results("red panda", "image")

    assert payload["type"] == "image"
    assert payload["image_count"] == bridge.MEDIA_SEARCH_TARGET_IMAGES
    assert len(payload["results"]) == bridge.MEDIA_SEARCH_TARGET_IMAGES
    assert payload["results"][0]["image_url"].startswith("/api/media-search/")
    assert payload["results"][0]["filename"] == "photo-00001.gif"
    assert payload["archive_url"].endswith("/archive")
    asset_id = payload["asset_id"]
    assert (tmp_path / "media-search" / asset_id / "photos.7z").is_file()
    assert (tmp_path / "media-search" / asset_id / "sources.txt").is_file()


def test_image_search_does_not_publish_a_partial_gallery(monkeypatch, tmp_path):
    import pytest
    import sifo.runtime.ollama_native_bridge as bridge

    class FakeDDGS:
        def images(self, query, *, max_results):
            return [{
                "title": "Only one image",
                "image": "https://images.example.org/only-one.gif",
                "url": "https://photos.example.org/source",
            }]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    monkeypatch.setattr(bridge, "_MEDIA_SEARCH_ROOT", tmp_path / "media-search")
    monkeypatch.setattr(bridge, "_safe_media_result_url", lambda value, https_only=True: value)
    monkeypatch.setattr(
        bridge, "_download_public_image",
        lambda url: (b"GIF89a-one", ".gif", "image/gif"),
    )
    with pytest.raises(RuntimeError, match="unique, valid images"):
        bridge._search_media_results("red panda", "image")
    assert not list((tmp_path / "media-search").glob("*/photos.7z"))


def test_youtube_video_search_uses_official_video_ids_and_paginates(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    class FakeYoutubeDL:
        def __init__(self, options):
            self.options = options

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def extract_info(self, query, *, download):
            assert query == "ytsearch51:anime music"
            assert download is False
            return {
                "entries": [
                    {"id": f"vid{index:08d}", "title": f"Video {index}"}
                    for index in range(51)
                ]
            }

    monkeypatch.setitem(sys.modules, "yt_dlp", SimpleNamespace(YoutubeDL=FakeYoutubeDL))
    payload = bridge._search_media_results("anime music", "video", page=1)

    assert payload["provider"].startswith("YouTube · yt-dlp")
    assert len(payload["results"]) == 50
    assert payload["has_more"] is True
    assert payload["results"][0]["url"] == "https://www.youtube.com/watch?v=vid00000000"
    assert payload["results"][0]["embed_url"] == (
        "https://www.youtube-nocookie.com/embed/vid00000000?rel=0"
    )


def test_youtube_id_parser_rejects_non_youtube_hosts():
    from sifo.runtime.ollama_native_bridge import _youtube_video_id

    assert _youtube_video_id("https://youtu.be/abcde123456") == "abcde123456"
    assert _youtube_video_id("https://www.youtube.com/watch?v=abcde123456") == "abcde123456"
    assert _youtube_video_id("https://www.youtube.com/embed/abcde123456") == "abcde123456"
    assert _youtube_video_id("https://youtube.com.evil.example/watch?v=abcde123456") == ""
    assert _youtube_video_id("https://example.org/watch?v=abcde123456") == ""
