import pytest

from sifo.storage.knowledge_acquisition import (
    ingest_search_sources,
    prepare_search_sources,
)
from sifo.storage.knowledge_memory import SQLiteKnowledgeMemory


def test_wikipedia_source_keeps_provenance_and_starts_unverified(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    saved = ingest_search_sources(
        memory,
        [{
            "kind": "wikipedia",
            "url": "https://en.wikipedia.org/wiki/SIFO#History",
            "title": "SIFO",
            "snippet": "An encyclopedia search summary.",
            "provider": "Wikipedia",
            "query": "SIFO history",
            "published_at": "2026-12-28",
        }],
        approved=True,
        conversation_id="chat-1",
    )
    record = saved[0]["record"]
    assert saved[0]["created"] is True
    assert record["source_type"] == "wikipedia"
    assert record["trust"] == "unverified"
    assert record["conversation_id"] == "chat-1"
    assert record["metadata"]["source_url"] == "https://en.wikipedia.org/wiki/SIFO"
    assert record["metadata"]["domain"] == "en.wikipedia.org"
    assert record["metadata"]["extraction_method"] == "search-result-title-and-snippet"
    assert record["metadata"]["captured_at"].endswith("+00:00")
    assert memory.search("encyclopedia search summary", include_unverified=False) == []


def test_video_ingestion_is_metadata_only_not_a_transcript():
    item = prepare_search_sources([{
        "kind": "video",
        "url": "https://www.youtube.com/watch?v=abcdefghijk",
        "title": "A demo video",
        "snippet": "A short provider description.",
        "platform": "YouTube",
        "duration": "4:20",
    }])[0]
    assert item["source_type"] == "video_search"
    assert item["metadata"]["extraction_method"] == "search-metadata-only-no-transcript"
    assert "no video frames, audio, or transcript" in item["content"]
    assert "A short provider description." in item["content"]


def test_audio_and_image_ingestion_do_not_claim_media_understanding():
    audio = prepare_search_sources(
        [{"kind": "audio", "url": "https://example.org/podcast", "title": "Podcast"}]
    )[0]
    image = prepare_search_sources(
        [{"kind": "image", "url": "https://example.org/photo", "title": "Photo"}]
    )[0]
    assert "no audio was downloaded or transcribed" in audio["content"]
    assert "pixels were not analysed" in image["content"]


def test_web_page_saves_only_user_requested_extracted_text():
    item = prepare_search_sources([{
        "kind": "web_page",
        "url": "https://example.org/article",
        "title": "Article",
        "content": "Extracted paragraph from a page the user opened.",
    }])[0]
    assert item["source_type"] == "web_page"
    assert item["metadata"]["extraction_method"] == "user-requested-web-reader-extract"
    assert "Extracted paragraph from a page the user opened." in item["content"]


def test_ingestion_requires_explicit_approval(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    with pytest.raises(PermissionError):
        ingest_search_sources(
            memory,
            [{"kind": "web", "url": "https://example.org", "title": "Example"}],
        )
    assert memory.stats()["records"] == 0


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "file:///etc/passwd", "//example.org/path",
    "https://user:password@example.org/private", "https://example.org:99999/path", "",
    "https://example.org/path with spaces",
])
def test_rejects_unsafe_or_malformed_source_urls(url):
    with pytest.raises(ValueError):
        prepare_search_sources([{"kind": "web", "url": url, "title": "Unsafe"}])


def test_source_url_identity_drops_fragment_and_deduplicates(tmp_path):
    memory = SQLiteKnowledgeMemory(tmp_path / "knowledge.sqlite3")
    sources = [
        {"kind": "web", "url": "https://example.org/article#part-a", "title": "Same title"},
        {"kind": "web", "url": "https://example.org/article#part-b", "title": "Same title"},
    ]
    prepared = prepare_search_sources(sources)
    assert prepared[0]["metadata"]["source_url"] == prepared[1]["metadata"]["source_url"]
    saved = ingest_search_sources(memory, sources, approved=True)
    assert sum(result["created"] is True for result in saved) == 1
    assert sum(result["created"] is False for result in saved) == 1
    assert memory.stats()["records"] == 1


def test_source_batch_and_kind_limits_are_enforced():
    with pytest.raises(ValueError, match="at most 50"):
        prepare_search_sources(
            [{"kind": "web", "url": "https://example.org", "title": "x"}] * 51
        )
    with pytest.raises(ValueError):
        prepare_search_sources(
            [{"kind": "unsupported-kind", "url": "https://example.org", "title": "x"}]
        )
    with pytest.raises(TypeError):
        prepare_search_sources(
            [{"kind": "web", "url": "https://example.org", "title": 123}]
        )
