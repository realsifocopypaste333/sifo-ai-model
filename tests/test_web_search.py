from __future__ import annotations

import sys
from types import SimpleNamespace

from sifo.runtime.ollama_native_bridge import _search_duckduckgo


def test_web_search_uses_auto_then_multi_backend_fallback(monkeypatch):
    calls = []

    class FakeDDGS:
        def __init__(self, timeout=8):
            assert timeout == 8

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
        def __init__(self, timeout=8):
            assert timeout == 8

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
        def __init__(self, timeout=8):
            assert timeout == 8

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
        def __init__(self, timeout=8):
            assert timeout == 8

        def images(self, query, *, max_results):
            return [{
                "title": "Only one image",
                "image": "https://images.example.org/only-one.gif",
                "url": "https://photos.example.org/source",
            }]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    monkeypatch.setattr(bridge, "_MEDIA_SEARCH_ROOT", tmp_path / "media-search")
    monkeypatch.setattr(
        bridge,
        "_safe_media_result_url",
        lambda value, https_only=True: (
            value if isinstance(value, str)
            and value.startswith("https://")
            and not any(host in value for host in ("localhost", ".local/", ".internal/"))
            else ""
        ),
    )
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


def test_audio_search_combines_supported_platforms(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    youtube = {
        "title": "Anime soundtrack",
        "href": "https://www.youtube.com/watch?v=abcde123456",
        "description": "Anime music",
    }
    odysee = {
        "title": "Public audio track",
        "href": "https://odysee.com/@artist:0123456789abcdef/track:abcdef0123456789abcdef0123456789",
        "description": "Anime music",
    }
    peertube = {
        "title": "PeerTube recording",
        "href": "https://peertube.example.org/videos/watch/12345678-1234-1234-1234-123456789abc",
        "description": "Anime music",
    }
    bilibili = {
        "title": "Bilibili audio video",
        "href": "https://www.bilibili.com/video/BV1ab411c7xy",
        "description": "Anime music",
    }
    vimeo = {
        "title": "Vimeo soundtrack",
        "href": "https://vimeo.com/12345678",
        "description": "Anime music",
    }
    dailymotion = {
        "title": "Dailymotion music",
        "href": "https://www.dailymotion.com/video/x8example",
        "description": "Anime music",
    }

    monkeypatch.setattr(
        bridge,
        "_safe_media_result_url",
        lambda value, https_only=True: (
            value if isinstance(value, str)
            and value.startswith("https://")
            and ".local" not in value
            and ".internal" not in value
            and "localhost" not in value
            else ""
        ),
    )
    monkeypatch.setattr(bridge, "_search_youtube_candidates", lambda query, limit: [youtube])
    monkeypatch.setattr(bridge, "_search_odysee_candidates", lambda query, media_kind, limit: [odysee])
    monkeypatch.setattr(bridge, "_search_peertube_candidates", lambda query, limit: [peertube])
    monkeypatch.setattr(bridge, "_search_bilibili_candidates", lambda query, limit: [bilibili])

    class FakeDDGS:
        def __init__(self, timeout=8):
            assert timeout == 8

        def text(self, query, *, max_results):
            if "bilibili" in query:
                return [bilibili]
            if "vimeo" in query:
                return [vimeo]
            if "dailymotion" in query:
                return [dailymotion]
            return []

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    results = bridge._search_audio_candidates("anime music")

    assert {item["source"] for item in results} == {
        "YouTube", "Odysee", "Bilibili", "PeerTube", "Vimeo", "Dailymotion",
    }
    assert all(item["embed_url"].startswith("https://") for item in results)


def test_web_search_requests_the_selected_result_page(monkeypatch):
    calls = []

    class FakeDDGS:
        def __init__(self, timeout=8):
            assert timeout == 8

        def text(self, query, *, max_results, backend, page):
            calls.append((query, max_results, backend, page))
            if backend == "auto":
                return []
            return [{
                "title": f"Result page {page}",
                "href": f"https://example.org/page-{page}",
                "body": "Paged search result.",
            }]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    results = _search_duckduckgo("SIFO native", "web", page=3)

    assert calls == [
        ("SIFO native", 12, "auto", 3),
        ("SIFO native", 12, "bing,brave,google", 3),
    ]
    assert results[0]["title"] == "Result page 3"


def test_audio_media_search_returns_previous_and_next_candidate_windows(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    requested_limits = []

    def fake_audio_candidates(query, limit=12):
        requested_limits.append(limit)
        return [
            {
                "title": f"Track {index}",
                "url": f"https://www.youtube.com/watch?v=abcde{index:06d}",
                "embed_url": f"https://www.youtube-nocookie.com/embed/abcde{index:06d}",
                "source": "YouTube",
                "platform": "YouTube",
                "snippet": "Music result",
            }
            for index in range(25)
        ]

    monkeypatch.setattr(bridge, "_search_audio_candidates", fake_audio_candidates)
    second = bridge._search_media_results("anime music", "audio", page=2)
    first = bridge._search_media_results("anime music", "audio", page=1)

    assert requested_limits == [25, 13]
    assert second["page"] == 2
    assert second["has_more"] is True
    assert [item["title"] for item in second["results"]] == [
        f"Track {index}" for index in range(12, 24)
    ]
    assert first["page"] == 1
    assert first["has_more"] is True
    assert [item["title"] for item in first["results"]] == [
        f"Track {index}" for index in range(12)
    ]


def test_media_embed_allowlist_accepts_provider_players_and_rejects_fake_hosts(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    def validate_public_url(value, https_only=True):
        from urllib.parse import urlsplit
        host = urlsplit(str(value)).hostname or ""
        if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal")):
            raise ValueError("private host")
        return value if str(value).startswith("https://") else ""

    monkeypatch.setattr(bridge, "_validate_public_web_url", validate_public_url)
    assert bridge._safe_media_embed("https://www.youtube.com/watch?v=abcde123456")[0] == "YouTube"
    assert bridge._safe_media_embed("https://www.bilibili.com/video/BV1ab411c7xy")[0] == "Bilibili"
    assert bridge._safe_media_embed(
        "https://odysee.com/@artist:0123456789abcdef/track:abcdef0123456789abcdef0123456789"
    )[0] == "Odysee"
    assert bridge._safe_media_embed(
        "https://peertube.example.org/videos/watch/12345678-1234-1234-1234-123456789abc"
    )[0] == "PeerTube"
    assert bridge._safe_media_embed("https://vimeo.com/12345678")[0] == "Vimeo"
    assert bridge._safe_media_embed("https://www.dailymotion.com/video/x8example")[0] == "Dailymotion"
    assert bridge._safe_media_embed("https://youtube.com.evil.example/watch?v=abcde123456") is None
    assert bridge._safe_media_embed("https://private.local/videos/watch/12345678-1234-1234-1234-123456789abc") is None


def test_bilibili_wbi_signing_uses_sanitized_sorted_params_and_sha256_length():
    from sifo.runtime.ollama_native_bridge import _bilibili_wbi_signed_params

    key = "0123456789abcdef" * 4
    signed = _bilibili_wbi_signed_params(
        {"search_type": "video", "keyword": "anime!'()", "page": 1},
        key,
        key,
        now=1_700_000_000,
    )
    assert signed["keyword"] == "anime"
    assert signed["wts"] == 1_700_000_000
    assert len(signed["w_rid"]) == 32
    assert all(character in "0123456789abcdef" for character in signed["w_rid"])


def test_native_seven_zip_archive_is_created_with_verified_members(tmp_path):
    import py7zr
    from sifo.runtime.ollama_native_bridge import _create_verified_7z

    folder = tmp_path / "media"
    images = folder / "images"
    images.mkdir(parents=True)
    (images / "photo-00001.gif").write_bytes(b"GIF89aSIFO-original-test")
    (folder / "sources.txt").write_text("photo-00001.gif\tTest\thttps://example.org/photo\n")

    archive = _create_verified_7z(folder, ["photo-00001.gif"])

    assert archive.name == "photos.7z"
    assert archive.stat().st_size > 0
    with py7zr.SevenZipFile(archive, mode="r") as reader:
        assert set(reader.getnames()) == {"images/photo-00001.gif", "sources.txt"}
        assert reader.test() is not False


def test_media_candidate_uses_common_ddgs_body_field_for_relevance(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    monkeypatch.setattr(
        bridge, "_safe_media_result_url",
        lambda value, https_only=True: value if str(value).startswith("https://") else "",
    )
    result = bridge._media_candidate_result({
        "title": "Live concert recording",
        "href": "https://vimeo.com/12345678",
        "body": "A live anime music performance.",
    })
    assert result is not None
    assert result["source"] == "Vimeo"
    assert result["snippet"] == "A live anime music performance."


def test_media_candidate_accepts_ddgs_content_url_field(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    monkeypatch.setattr(
        bridge, "_safe_media_result_url",
        lambda value, https_only=True: value if str(value).startswith("https://") else "",
    )
    result = bridge._media_candidate_result({
        "title": "Anime music video",
        "content": "https://www.youtube.com/watch?v=abcde123456",
        "body": "Official soundtrack video.",
    }, youtube_only=True)
    assert result is not None
    assert result["url"] == "https://www.youtube.com/watch?v=abcde123456"
    assert result["source"] == "YouTube"
    assert result["snippet"] == "Official soundtrack video."


def test_wikipedia_api_search_normalizes_results_from_the_official_mediawiki_endpoint(monkeypatch):
    import json
    from urllib.parse import parse_qs, urlsplit
    import sifo.runtime.ollama_native_bridge as bridge

    payload = {
        "query": {
            "pages": [{
                "pageid": 123,
                "title": "Ayumi Hamasaki",
                "fullurl": "https://en.wikipedia.org/wiki/Ayumi_Hamasaki",
                "extract": "Japanese singer and songwriter.",
                "revisions": [{"timestamp": "2026-12-27T00:00:00Z"}],
            }]
        }
    }
    calls = []

    class FakeResponse:
        def read(self, limit):
            assert limit == 2_000_001
            return json.dumps(payload).encode("utf-8")

        def close(self):
            pass

    class FakeOpener:
        def open(self, request, timeout):
            calls.append((request.full_url, timeout, request.get_header("User-agent")))
            return FakeResponse()

    monkeypatch.setattr(bridge, "_validate_public_web_url", lambda value: value)
    monkeypatch.setattr(bridge, "build_opener", lambda *args: FakeOpener())
    results = bridge._search_wikipedia_api("Ayumi Hamasaki site:en.wikipedia.org", "en")

    assert len(results) == 1
    assert results[0]["title"] == "Ayumi Hamasaki"
    assert results[0]["url"] == "https://en.wikipedia.org/wiki/Ayumi_Hamasaki"
    assert results[0]["source"] == "English Wikipedia"
    assert results[0]["snippet"] == "Japanese singer and songwriter."
    query = parse_qs(urlsplit(calls[0][0]).query)
    assert query["action"] == ["query"]
    assert query["generator"] == ["search"]
    assert query["gsrsearch"] == ["Ayumi Hamasaki"]
    assert query["gsrnamespace"] == ["0"]
    assert calls[0][1] == 12
    assert "SIFO-Native-WebResearch" in calls[0][2]


def test_wikipedia_query_filter_extracts_subject_from_multi_source_search():
    from sifo.runtime.ollama_native_bridge import _wikipedia_search_request

    assert _wikipedia_search_request(
        "Ayumi Hamasaki (site:en.wikipedia.org OR (site:fandom.com OR site:wikia.com))"
    ) == ("en", "Ayumi Hamasaki")
    assert _wikipedia_search_request(
        'Ayumi Hamasaki (site:en.wikipedia.org OR ("official website" OR "official source"))'
    ) == ("en", "Ayumi Hamasaki")
    assert _wikipedia_search_request("Ayumi Hamasaki site:id.wikipedia.org") == ("id", "Ayumi Hamasaki")


def test_wikipedia_api_search_rejects_unknown_language():
    import pytest
    from sifo.runtime.ollama_native_bridge import _search_wikipedia_api

    with pytest.raises(ValueError, match="language"):
        _search_wikipedia_api("Ayumi", "fr")



def test_direct_web_research_fans_out_to_five_source_angles_without_ai(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    calls = []

    def fake_search(query, search_type):
        calls.append((query, search_type))
        return [{
            "title": query,
            "url": "https://example.org/" + query.replace(" ", "-").replace(":", ""),
            "domain": "example.org",
            "source": "Example",
            "snippet": "Ayumi Hamasaki source result",
            "date": "",
        }]

    monkeypatch.setattr(bridge, "_search_duckduckgo", fake_search)
    result = bridge._search_direct_web_research("Ayumi Hamasaki")

    assert len(calls) == 5
    assert all(search_type == "web" for _, search_type in calls)
    queries = {query for query, _ in calls}
    assert "Ayumi Hamasaki" in queries
    assert any("site:en.wikipedia.org" in query for query in queries)
    assert any("site:fandom.com" in query for query in queries)
    assert any("site:grokipedia.com" in query for query in queries)
    assert any("official website" in query for query in queries)
    assert len(result["results"]) == 5
    assert {item["research_angle"] for item in result["results"]} == {
        "Exact subject", "English Wikipedia", "Fandom / Wikia",
        "Grokipedia", "Official sources",
    }
    assert result["provider"].startswith("DuckDuckGo · five-angle research")


def test_multi_source_wikipedia_fandom_grokipedia_request_is_not_reduced_to_one_site():
    from sifo.runtime.ollama_native_bridge import _detect_direct_search_request

    routed = _detect_direct_search_request(
        "Search Ayumi Hamasaki on Wikipedia, Fandom/Wikia, Grokipedia, and official sources"
    )
    assert routed is not None
    assert routed["kind"] == "web"
    assert "site:" not in routed["query"]
    assert "Ayumi Hamasaki" in routed["query"]



def test_wikipedia_and_official_sources_request_uses_multi_angle_research():
    from sifo.runtime.ollama_native_bridge import _detect_direct_search_request

    routed = _detect_direct_search_request(
        "Search Ayumi Hamasaki on Wikipedia and official sources"
    )
    assert routed is not None
    assert routed["kind"] == "web"
    assert "site:" not in routed["query"]



def test_combined_multi_source_filter_runs_all_research_angles(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    captured = []

    def fake_research(subject):
        captured.append(subject)
        return {"query": subject, "type": "web", "provider": "five-angle", "results": []}

    monkeypatch.setattr(bridge, "_search_direct_web_research", fake_research)
    monkeypatch.setattr(
        bridge, "_search_wikipedia_api",
        lambda *args: (_ for _ in ()).throw(AssertionError("must not collapse to Wikipedia only")),
    )
    result = bridge._execute_direct_search(
        'Ayumi Hamasaki (site:en.wikipedia.org OR (site:fandom.com OR site:wikia.com) '
        'OR site:grokipedia.com OR ("official website" OR "official source"))',
        "web",
    )

    assert result["provider"] == "five-angle"
    assert captured == ["Ayumi Hamasaki"]



def test_wikipedia_search_returns_only_trusted_article_thumbnails(monkeypatch):
    import json
    import sifo.runtime.ollama_native_bridge as bridge

    class FakeResponse:
        def read(self, limit):
            assert limit == 2_000_001
            return json.dumps({
                "query": {"pages": [
                    {
                        "title": "Ayumi Hamasaki",
                        "fullurl": "https://en.wikipedia.org/wiki/Ayumi_Hamasaki",
                        "extract": "Japanese singer and songwriter.",
                        "thumbnail": {
                            "source": "https://upload.wikimedia.org/wikipedia/en/a/a4/Ayumi.jpg"
                        },
                        "revisions": [{"timestamp": "2026-12-20T00:00:00Z"}],
                    },
                    {
                        "title": "Untrusted image",
                        "fullurl": "https://en.wikipedia.org/wiki/Other",
                        "extract": "Another article.",
                        "thumbnail": {"source": "https://evil.example/image.jpg"},
                    },
                ]}
            }).encode("utf-8")

        def close(self):
            pass

    class FakeOpener:
        def open(self, request, timeout):
            assert "pageimages" in request.full_url
            assert "pithumbsize=640" in request.full_url
            return FakeResponse()

    monkeypatch.setattr(bridge, "_validate_public_web_url", lambda value: value)
    monkeypatch.setattr(bridge, "build_opener", lambda *args: FakeOpener())
    results = bridge._search_wikipedia_api("Ayumi Hamasaki", "en")

    assert results[0]["source"] == "English Wikipedia"
    assert results[0]["image_url"] == "https://upload.wikimedia.org/wikipedia/en/a/a4/Ayumi.jpg"
    assert "image_url" not in results[1]



def test_public_page_reader_returns_raw_html_only_when_explicitly_requested(monkeypatch):
    import sifo.runtime.ollama_native_bridge as bridge

    source_html = (
        "<!doctype html><html><head><title>Public article</title></head>"
        "<body><main><h1>Readable headline</h1><p>Safe article text.</p>"
        "<script>window.shouldNeverRun=true</script></main></body></html>"
    ).encode("utf-8")

    class FakeHeaders:
        def get_content_type(self):
            return "text/html"

        def get_content_charset(self):
            return "utf-8"

    class FakeResponse:
        headers = FakeHeaders()

        def read(self, limit):
            assert limit == 2_000_001
            return source_html

        def close(self):
            pass

    class FakeOpener:
        def open(self, request, timeout):
            assert request.full_url == "https://example.org/article"
            assert timeout == 12
            return FakeResponse()

    monkeypatch.setattr(bridge, "_validate_public_web_url", lambda value: value)
    monkeypatch.setattr(bridge, "build_opener", lambda *args: FakeOpener())

    preview = bridge._fetch_public_web_page("https://example.org/article")
    assert "html" not in preview
    assert preview["title"] == "Public article"
    assert "Safe article text." in preview["content"]
    assert "shouldNeverRun" not in preview["content"]

    original = bridge._fetch_public_web_page(
        "https://example.org/article", include_html=True
    )
    assert original["content_type"] == "text/html"
    assert original["html"] == source_html.decode("utf-8")

def test_web_search_materializes_provider_results_inside_bounded_timeout(monkeypatch):
    import pytest
    import sifo.runtime.ollama_native_bridge as bridge

    timeouts = []

    class FakeDDGS:
        def __init__(self, timeout):
            timeouts.append(timeout)

        def text(self, query, *, max_results, backend):
            def stalled_results():
                raise TimeoutError("provider stalled")
                yield {}
            return stalled_results()

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    with pytest.raises(RuntimeError, match="could not complete"):
        bridge._search_duckduckgo("slow search", "web")

    assert timeouts == [bridge.DIRECT_SEARCH_PROVIDER_TIMEOUT_SECONDS] * 2
    assert bridge.DIRECT_SEARCH_PROVIDER_TIMEOUT_SECONDS == 8
