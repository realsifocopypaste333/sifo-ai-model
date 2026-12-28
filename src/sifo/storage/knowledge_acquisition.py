"""Consent-gated ingestion of public source metadata into SIFO memory.

This module normalises data already returned by SIFO's search/read UI. It does
not fetch URLs, download media, execute page content, or claim to transcribe or
understand video, audio, or image pixels.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Mapping
from urllib.parse import urlsplit, urlunsplit

_MAX_BATCH = 50
_MAX_URL = 2_048
_MAX_TITLE = 400
_MAX_SNIPPET = 20_000
_MAX_PAGE_TEXT = 25_000
_ALLOWED_KINDS = {
    "web": "web_search",
    "news": "news_search",
    "wikipedia": "wikipedia",
    "web_page": "web_page",
    "video": "video_search",
    "image": "image_search",
    "audio": "audio_search",
}


def _bounded_text(value: Any, field: str, maximum: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string")
    value = value.replace("\x00", "")
    value = re.sub(r"[\t\r\f\v ]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value).strip()
    return value[:maximum]


def _normalise_source_url(value: Any) -> tuple[str, str]:
    raw = _bounded_text(value, "url", _MAX_URL)
    if not raw:
        raise ValueError("Every saved source must include its original URL")
    try:
        parsed = urlsplit(raw)
        scheme = parsed.scheme.casefold()
        hostname = parsed.hostname or ""
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("A source URL is malformed") from exc
    if scheme not in {"http", "https"} or not parsed.netloc or not hostname:
        raise ValueError("Only absolute HTTP or HTTPS source URLs can be saved")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Source URLs containing credentials are not allowed")
    if any(char.isspace() or ord(char) < 32 for char in raw):
        raise ValueError("Source URLs must not contain whitespace or control characters")
    # Fragments are browser navigation state, not part of source identity.
    canonical = urlunsplit((scheme, parsed.netloc.lower(), parsed.path or "/", parsed.query, ""))
    return canonical, hostname.casefold()


def prepare_search_sources(
    sources: Any, *, conversation_id: str | None = None,
) -> list[dict[str, Any]]:
    """Convert a user-selected batch of search/page records into unverified items."""
    if not isinstance(sources, list) or not sources:
        raise ValueError("Select at least one source to save")
    if len(sources) > _MAX_BATCH:
        raise ValueError(f"A source batch may contain at most {_MAX_BATCH} items")
    if conversation_id is not None:
        conversation_id = _bounded_text(conversation_id, "conversation_id", 128)
        if not conversation_id:
            raise ValueError("conversation_id must not be empty")

    captured_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    prepared: list[dict[str, Any]] = []
    for index, item in enumerate(sources):
        if not isinstance(item, Mapping):
            raise TypeError(f"Source item {index + 1} must be an object")
        kind = _bounded_text(item.get("kind"), "kind", 40).casefold()
        source_type = _ALLOWED_KINDS.get(kind)
        if source_type is None:
            raise ValueError(f"Unsupported source kind: {kind or '(empty)'}")

        source_url, domain = _normalise_source_url(item.get("url"))
        title = _bounded_text(item.get("title"), "title", _MAX_TITLE) or domain
        snippet = _bounded_text(item.get("snippet"), "snippet", _MAX_SNIPPET)
        page_text = (
            _bounded_text(item.get("content"), "content", _MAX_PAGE_TEXT)
            if kind == "web_page" else ""
        )
        provider = _bounded_text(item.get("provider"), "provider", 100)
        query = _bounded_text(item.get("query"), "query", 400)
        published_at = _bounded_text(item.get("published_at"), "published_at", 100)
        source_label = _bounded_text(item.get("source"), "source", 100)
        platform = _bounded_text(item.get("platform"), "platform", 80)
        duration = _bounded_text(item.get("duration"), "duration", 60)

        if kind == "web_page":
            extraction_method = "user-requested-web-reader-extract"
            description = page_text or snippet
        elif kind == "video":
            extraction_method = "search-metadata-only-no-transcript"
            description = snippet
        elif kind == "audio":
            extraction_method = "search-metadata-only-no-transcription"
            description = snippet
        elif kind == "image":
            extraction_method = "search-metadata-only-no-image-understanding"
            description = snippet
        else:
            extraction_method = "search-result-title-and-snippet"
            description = snippet

        if kind == "video":
            lines = ["Video search metadata only; no video frames, audio, or transcript were captured."]
        elif kind == "audio":
            lines = ["Audio search metadata only; no audio was downloaded or transcribed."]
        elif kind == "image":
            lines = ["Image search metadata only; image pixels were not analysed."]
        else:
            lines = []

        lines.extend((f"Title: {title}", f"Source URL: {source_url}"))
        if published_at:
            lines.append(f"Published: {published_at}")
        if source_label:
            lines.append(f"Source: {source_label}")
        if platform:
            lines.append(f"Platform: {platform}")
        if duration:
            lines.append(f"Duration: {duration}")
        if description:
            label = "Extracted page text:\n" if kind == "web_page" else "Search description:\n"
            lines.append(label + description)

        content = "\n".join(lines).strip()
        url_digest = hashlib.sha256(source_url.encode("utf-8")).hexdigest()
        metadata = {
            "source_url": source_url,
            "domain": domain,
            "provider": provider,
            "query": query,
            "published_at": published_at,
            "captured_at": captured_at,
            "extraction_method": extraction_method,
            "source_label": source_label,
            "platform": platform,
            "duration": duration,
        }
        prepared.append({
            "content": content,
            "source_type": source_type,
            "source_id": f"{source_type}:{url_digest}",
            "conversation_id": conversation_id,
            "title": title,
            "metadata": metadata,
            "trust": "unverified",
        })
    return prepared


def ingest_search_sources(
    memory: Any,
    sources: Any,
    *,
    approved: bool = False,
    conversation_id: str | None = None,
    actor: str = "local-search-user",
) -> list[dict[str, object]]:
    """Persist selected source records only after explicit opt-in."""
    if approved is not True:
        raise PermissionError("Saving search sources requires explicit user approval")
    prepared = prepare_search_sources(sources, conversation_id=conversation_id)
    return memory.remember_many(prepared, approved=True, actor=actor)
