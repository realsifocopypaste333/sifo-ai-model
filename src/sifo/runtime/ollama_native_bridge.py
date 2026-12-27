"""Ollama HTTP protocol adapter for SIFO-native inference.

No upstream/proxy URL exists here. A caller must inject a qualified SIFO model
registry and native executor. The adapter fails closed when either is absent.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Iterable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import threading
import uuid

from sifo.runtime.webchat import WEB_CHAT_HTML


class _ReadablePageParser(HTMLParser):
    """Extract readable page text while ignoring executable and layout-only markup."""

    _BLOCKED = {"script", "style", "noscript", "svg", "canvas", "iframe", "form"}
    _BREAKS = {"article", "main", "section", "h1", "h2", "h3", "h4", "p", "li", "pre", "br"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self._in_title = False
        self._blocked_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._blocked_depth:
            if tag in self._BLOCKED:
                self._blocked_depth += 1
            return
        if tag in self._BLOCKED:
            self._blocked_depth = 1
            return
        if tag == "title":
            self._in_title = True
        if tag in self._BREAKS:
            self.text_parts.append("\\n")

    def handle_endtag(self, tag: str) -> None:
        if self._blocked_depth:
            if tag in self._BLOCKED:
                self._blocked_depth = max(0, self._blocked_depth - 1)
            return
        if tag == "title":
            self._in_title = False
        if tag in self._BREAKS:
            self.text_parts.append("\\n")

    def handle_data(self, data: str) -> None:
        if self._blocked_depth:
            return
        clean = " ".join(data.split())
        if not clean:
            return
        if self._in_title:
            self.title_parts.append(clean)
        self.text_parts.append(clean)

    def result(self) -> tuple[str, str]:
        title = " ".join(" ".join(self.title_parts).split())[:400]
        text = "\\n".join(
            line.strip() for line in "\\n".join(self.text_parts).splitlines() if line.strip()
        )
        return title, text[:20000]


class _RejectRedirects(HTTPRedirectHandler):
    """Force redirects through our own public-URL validation loop."""

    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        return None


def _validate_public_web_url(raw_url: str) -> str:
    """Reject non-public addresses, credentials and unusual ports before fetching."""
    if not isinstance(raw_url, str) or not raw_url.strip() or len(raw_url) > 2048:
        raise ValueError("A valid public source URL is required.")
    parsed = urlsplit(raw_url.strip())
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("The source URL contains an invalid port.") from exc
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or port not in {None, 80, 443}
    ):
        raise ValueError("Only public HTTP/HTTPS source URLs on standard ports are supported.")
    host = parsed.hostname.rstrip(".").casefold()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Private and local network destinations are not allowed.")
    try:
        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:
            port_number = port or (443 if parsed.scheme == "https" else 80)
            infos = socket.getaddrinfo(host, port_number, type=socket.SOCK_STREAM)
            addresses = [ipaddress.ip_address(item[4][0]) for item in infos]
    except (OSError, ValueError) as exc:
        raise ValueError("The source hostname could not be resolved safely.") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private, loopback, link-local and reserved network addresses are blocked.")
    return parsed.geturl()


def _fetch_public_web_page(raw_url: str) -> dict[str, str]:
    """Read a bounded public HTML/text page without following unchecked redirects."""
    current_url = _validate_public_web_url(raw_url)
    opener = build_opener(_RejectRedirects())
    response = None
    for _ in range(4):
        request = Request(
            current_url,
            headers={
                "User-Agent": "SIFO-Native-WebResearch/1.0",
                "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9",
            },
        )
        try:
            response = opener.open(request, timeout=12)
            break
        except HTTPError as exc:
            if exc.code not in {301, 302, 303, 307, 308}:
                raise RuntimeError(f"The source server returned HTTP {exc.code}.") from exc
            location = str(exc.headers.get("Location") or "").strip()
            if not location:
                raise RuntimeError("The source server returned an empty redirect.") from exc
            current_url = _validate_public_web_url(urljoin(current_url, location))
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError("The source page could not be reached.") from exc
    else:
        raise RuntimeError("The source page redirected too many times.")

    if response is None:
        raise RuntimeError("The source page could not be opened.")
    try:
        content_type = response.headers.get_content_type().lower()
        if content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
            raise ValueError("Only readable HTML and plain-text pages can be previewed.")
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("The source page exceeds the 2 MB preview limit.")
        charset = response.headers.get_content_charset() or "utf-8"
        document = raw.decode(charset, errors="replace")
    finally:
        response.close()

    parsed = urlsplit(current_url)
    if content_type == "text/plain":
        title = parsed.hostname or current_url
        text_content = "\\n".join(line.strip() for line in document.splitlines() if line.strip())[:20000]
    else:
        parser = _ReadablePageParser()
        parser.feed(document)
        parser.close()
        title, text_content = parser.result()
        if not title:
            title = parsed.hostname or current_url
    if not text_content:
        raise RuntimeError("The source page did not contain readable text.")
    return {
        "title": title,
        "url": current_url,
        "domain": parsed.hostname or "",
        "content": text_content,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


def _search_duckduckgo(query: str, search_type: str = "web") -> list[dict[str, str]]:
    """Use SIFO Super Chat's multi-backend DDGS search path.

    This is an independent HTTP search operation. It does not call, inspect,
    or add anything to the native model executor or chat prompt.
    """
    try:
        from ddgs import DDGS
    except ImportError as exc:
        raise RuntimeError(
            "Web search requires the 'websearch' extra. Re-run the SIFO installer."
        ) from exc

    if search_type not in {"web", "news"}:
        raise ValueError("Search type must be 'web' or 'news'.")

    method_name = "news" if search_type == "news" else "text"
    last_errors: list[str] = []
    for backend in ("auto", "bing,brave,google"):
        try:
            client = DDGS()
            method = getattr(client, method_name)
            raw_results = method(query, max_results=12, backend=backend) or []
        except Exception as exc:
            last_errors.append(exc.__class__.__name__)
            continue

        results: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        for item in raw_results:
            if not isinstance(item, Mapping):
                continue
            title = str(item.get("title") or "").strip()
            url = str(item.get("href") or item.get("url") or "").strip()
            snippet = str(item.get("body") or item.get("description") or "").strip()
            published = str(
                item.get("date") or item.get("published") or item.get("published_at") or ""
            ).strip()
            source = str(item.get("source") or "").strip()
            parsed = urlsplit(url)
            try:
                port = parsed.port
            except ValueError:
                continue
            if (
                not title
                or parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or port not in {None, 80, 443}
                or parsed.path.startswith("/go/v1/")
                or url in seen_urls
            ):
                continue
            seen_urls.add(url)
            results.append({
                "title": title[:400],
                "url": url[:2048],
                "domain": parsed.hostname.lower()[:180],
                "source": source[:180],
                "snippet": snippet[:1600],
                "date": published[:100],
            })
            if len(results) >= 12:
                break
        if results:
            return results

    if last_errors:
        raise RuntimeError(
            "The available web-search backends could not complete the request: "
            + ", ".join(dict.fromkeys(last_errors))
        )
    return []


def _safe_media_result_url(raw_url: Any, *, https_only: bool = True) -> str:
    """Validate a public media/source URL before exposing it to the browser."""
    if not isinstance(raw_url, str) or not raw_url.strip():
        return ""
    try:
        normalized = _validate_public_web_url(raw_url.strip())
    except ValueError:
        return ""
    parsed = urlsplit(normalized)
    if https_only and parsed.scheme != "https":
        return ""
    return normalized


def _youtube_video_id(raw_url: Any) -> str:
    """Extract only canonical 11-character YouTube IDs from official watch URLs."""
    if not isinstance(raw_url, str) or not raw_url.strip():
        return ""
    try:
        parsed = urlsplit(raw_url.strip())
    except ValueError:
        return ""
    host = (parsed.hostname or "").casefold().rstrip(".")
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/", 1)[0]
    elif host == "youtube.com" or host.endswith(".youtube.com"):
        if parsed.path == "/watch":
            candidate = (parse_qs(parsed.query).get("v") or [""])[0]
        else:
            parts = [part for part in parsed.path.split("/") if part]
            candidate = parts[1] if len(parts) >= 2 and parts[0] in {"embed", "shorts", "live", "v"} else ""
    else:
        return ""
    return candidate if re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate or "") else ""


def _search_youtube_media(query: str, *, page: int, kind: str) -> tuple[list[dict[str, str]], bool, str]:
    """Search YouTube with yt-dlp first; use DDGS videos as a bounded fallback."""
    page_size = 50 if kind == "video" else 12
    page = max(1, min(int(page), 40 if kind == "video" else 1))
    offset = (page - 1) * page_size if kind == "video" else 0
    cumulative_limit = min(2000, offset + page_size + (1 if kind == "video" else 0))
    raw_entries: list[Mapping[str, Any]] = []
    provider = "YouTube · yt-dlp"

    try:
        import yt_dlp

        options = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "playlistend": cumulative_limit,
            "ignoreerrors": True,
            "socket_timeout": 10,
            "retries": 1,
            "extractor_retries": 1,
        }
        with yt_dlp.YoutubeDL(options) as extractor:
            payload = extractor.extract_info(
                f"ytsearch{cumulative_limit}:{query}",
                download=False,
            )
        entries = payload.get("entries", []) if isinstance(payload, Mapping) else []
        raw_entries = [item for item in entries or [] if isinstance(item, Mapping)]
    except Exception:
        raw_entries = []

    # Supplement short yt-dlp result pages with DDGS video discovery. The
    # canonical YouTube-ID parser below discards non-YouTube providers.
    if len(raw_entries) < cumulative_limit:
        try:
            from ddgs import DDGS
            client = DDGS()
            discovered = [
                item for item in (
                    client.videos(query, max_results=min(2000, cumulative_limit)) or []
                )
                if isinstance(item, Mapping)
            ]
            if discovered:
                if not raw_entries:
                    provider = "DuckDuckGo video index · YouTube results"
                else:
                    provider = "YouTube · yt-dlp + DDGS fallback"
                raw_entries.extend(discovered)
        except Exception as exc:
            if not raw_entries:
                raise RuntimeError(
                    "Video search requires yt-dlp or the installed DDGS websearch extra."
                ) from exc

    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for entry in raw_entries:
        video_id = ""
        for key in ("id", "url", "webpage_url", "original_url", "href", "content"):
            value = entry.get(key)
            if isinstance(value, str):
                video_id = _youtube_video_id(
                    value if "://" in value else "https://www.youtube.com/watch?v=" + value
                )
                if video_id:
                    break
        if not video_id or video_id in seen:
            continue
        availability = str(entry.get("availability") or "").casefold()
        if availability == "private":
            continue
        seen.add(video_id)
        thumbnail = str(entry.get("thumbnail") or "").strip()
        try:
            parsed_thumbnail = urlsplit(thumbnail)
            thumbnail_scheme = parsed_thumbnail.scheme
            thumbnail_host = (parsed_thumbnail.hostname or "").casefold().rstrip(".")
        except ValueError:
            thumbnail_scheme = ""
            thumbnail_host = ""
        if (
            thumbnail_scheme != "https"
            or not (thumbnail_host == "i.ytimg.com" or thumbnail_host.endswith(".ytimg.com"))
        ):
            thumbnail = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
        watch_url = f"https://www.youtube.com/watch?v={video_id}"
        results.append({
            "title": str(entry.get("title") or entry.get("name") or "YouTube video")[:300],
            "url": watch_url,
            "embed_url": f"https://www.youtube-nocookie.com/embed/{video_id}?rel=0",
            "thumbnail": thumbnail[:2048],
            "domain": "youtube.com",
            "source": "YouTube",
            "snippet": str(entry.get("description") or entry.get("descriptionSnippet") or "")[:1200],
            "duration": str(entry.get("duration_string") or entry.get("duration") or "")[:40],
            "video_id": video_id,
        })

    has_more = False
    if kind == "video":
        page_results = results[offset:offset + page_size]
        has_more = page < 40 and len(results) >= offset + page_size
    else:
        page_results = results[:page_size]
    return page_results, has_more, provider


def _search_media_results(query: str, media_type: str, page: int = 1) -> dict[str, Any]:
    """Run media discovery independently of the model; return safe inline chat cards."""
    query = str(query or "").strip()
    if not query or len(query) > 400:
        raise ValueError("A media search query is required and must be 400 characters or fewer.")
    if media_type not in {"image", "video", "audio"}:
        raise ValueError("Media type must be image, video, or audio.")

    if media_type in {"video", "audio"}:
        results, has_more, provider = _search_youtube_media(
            query, page=page, kind=media_type,
        )
    else:
        try:
            from ddgs import DDGS
        except ImportError as exc:
            raise RuntimeError(
                "Image search requires the 'websearch' extra. Re-run the SIFO installer."
            ) from exc
        try:
            candidates = DDGS().images(query, max_results=30) or []
        except Exception as exc:
            raise RuntimeError("The image-search provider could not complete the request.") from exc

        results = []
        seen_images: set[str] = set()
        for item in candidates:
            if not isinstance(item, Mapping):
                continue
            image_url = _safe_media_result_url(item.get("image") or item.get("thumbnail"))
            if not image_url or image_url in seen_images:
                continue
            source_url = _safe_media_result_url(item.get("url") or "")
            thumbnail_url = _safe_media_result_url(item.get("thumbnail") or "")
            if not thumbnail_url:
                thumbnail_url = image_url
            parsed = urlsplit(source_url or image_url)
            seen_images.add(image_url)
            results.append({
                "title": str(item.get("title") or item.get("source") or "Web image")[:300],
                "url": source_url or image_url,
                "image_url": image_url,
                "thumbnail": thumbnail_url,
                "domain": (parsed.hostname or "Image source")[:180],
                "source": str(item.get("source") or parsed.hostname or "Web")[:180],
                "snippet": str(item.get("description") or item.get("title") or "")[:1000],
            })
            if len(results) >= 24:
                break
        provider = "DuckDuckGo Images"

        return {
            "query": query,
            "type": media_type,
            "provider": provider,
            "results": results,
            "page": 1,
            "has_more": False,
            "searched_at": datetime.now(timezone.utc).isoformat(),
        }

    return {
        "query": query,
        "type": media_type,
        "provider": provider,
        "results": results,
        "page": max(1, min(int(page), 40 if media_type == "video" else 1)),
        "has_more": has_more,
        "searched_at": datetime.now(timezone.utc).isoformat(),
    }


class NativeBridgeError(RuntimeError):
    """The native SIFO bridge cannot safely serve the requested model."""


NativeExecutor = Callable[[str, list[dict[str, str]], Mapping[str, Any]], str | Iterable[str]]


def _json_bytes(value: dict[str, Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _normalise_model_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ValueError("model name cannot be empty")
    return name if ":" in name else f"{name}:latest"


def create_native_ollama_server(
    host: str,
    port: int,
    *,
    models: Mapping[str, Mapping[str, Any]],
    executor: NativeExecutor,
    runtime_info: Mapping[str, Any] | None = None,
) -> ThreadingHTTPServer:
    """Create an Ollama-compatible server backed only by an injected SIFO executor."""
    if not callable(executor):
        raise TypeError("a SIFO-native executor is required")
    if not models:
        raise ValueError("at least one API-qualified SIFO model is required")

    registry: dict[str, tuple[str, dict[str, Any]]] = {}
    for model_id, metadata in models.items():
        if not isinstance(model_id, str) or not model_id.strip():
            raise ValueError("model registry contains an invalid model id")
        if not isinstance(metadata, Mapping):
            raise ValueError(f"metadata for {model_id!r} must be an object")
        public_name = _normalise_model_name(str(metadata.get("name") or model_id))
        family = str(metadata.get("family") or "unknown")
        public = {
            "name": public_name,
            "model": public_name,
            "modified_at": str(metadata.get("modified_at") or datetime.now(timezone.utc).isoformat()),
            "size": int(metadata.get("size") or 0),
            "digest": str(metadata.get("digest") or ""),
            "details": {
                "format": "sifo",
                "family": family,
                "families": [family],
                "parameter_size": str(metadata.get("parameter_size") or "unknown"),
                "quantization_level": str(metadata.get("quantization_level") or "unknown"),
            },
        }
        registry[public_name] = (model_id, public)
        registry[model_id] = (model_id, public)

    runtime = dict(runtime_info or {})
    request_states: dict[str, dict[str, Any]] = {}
    request_events: dict[str, threading.Event] = {}
    request_lock = threading.Lock()

    def _set_state(request_id: str, **updates: Any) -> None:
        with request_lock:
            state = request_states.get(request_id)
            if state is not None:
                state.update(updates)
                state["elapsed_seconds"] = round(time.monotonic() - state["started_monotonic"], 1)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            body = _json_bytes(payload)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _read(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ValueError("invalid Content-Length") from exc
            if length <= 0 or length > 16 * 1024 * 1024:
                raise ValueError("request body must be between 1 byte and 16 MiB")
            value = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError("request body must be a JSON object")
            return value

        def _resolve(self, requested: Any):
            if not isinstance(requested, str) or not requested:
                self._send(400, {"error": "model is required"})
                return None
            resolved = registry.get(requested)
            if resolved is None:
                try:
                    resolved = registry.get(_normalise_model_name(requested))
                except ValueError:
                    resolved = None
            if resolved is None:
                self._send(404, {"error": f"model not found in SIFO registry: {requested}"})
            return resolved

        def _serve_web_search(self) -> None:
            params = parse_qs(urlsplit(self.path).query)
            query = (params.get("q") or [""])[0].strip()
            search_type = (params.get("type") or ["web"])[0].strip().lower()
            if not query:
                self._send(400, {"error": "A search query is required."})
                return
            if len(query) > 600:
                self._send(400, {"error": "Search queries must be 600 characters or fewer."})
                return
            if search_type not in {"web", "news"}:
                self._send(400, {"error": "Search type must be web or news."})
                return
            try:
                results = _search_duckduckgo(query, search_type)
            except Exception as exc:
                self._send(502, {
                    "error": str(exc)[:500] or "The web-search provider could not complete the request."
                })
                return
            self._send(200, {
                "query": query,
                "type": search_type,
                "provider": "DuckDuckGo · multi-backend",
                "results": results,
            })

        def _serve_media_search(self) -> None:
            params = parse_qs(urlsplit(self.path).query)
            query = (params.get("q") or [""])[0].strip()
            media_type = (params.get("type") or ["image"])[0].strip().lower()
            try:
                page = max(1, min(int((params.get("page") or ["1"])[0]), 40))
            except (TypeError, ValueError):
                self._send(400, {"error": "Media search page must be a positive integer."})
                return
            if not query:
                self._send(400, {"error": "A media search query is required."})
                return
            if len(query) > 400:
                self._send(400, {"error": "Media search queries must be 400 characters or fewer."})
                return
            if media_type not in {"image", "video", "audio"}:
                self._send(400, {"error": "Media type must be image, video, or audio."})
                return
            try:
                payload = _search_media_results(query, media_type, page)
            except ValueError as exc:
                self._send(400, {"error": str(exc)})
                return
            except Exception as exc:
                self._send(502, {
                    "error": str(exc)[:500] or "The media-search provider could not complete the request."
                })
                return
            self._send(200, payload)

        def _serve_web_page(self) -> None:
            params = parse_qs(urlsplit(self.path).query)
            source_url = (params.get("url") or [""])[0].strip()
            if not source_url:
                self._send(400, {"error": "A source URL is required."})
                return
            try:
                page = _fetch_public_web_page(source_url)
            except ValueError as exc:
                self._send(400, {"error": str(exc)})
                return
            except Exception as exc:
                self._send(502, {
                    "error": str(exc)[:500] or "The source page could not be read."
                })
                return
            self._send(200, page)

        def do_GET(self) -> None:
            if self.path == "/":
                body = WEB_CHAT_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/version":
                self._send(200, {"version": "0.1.0-sifo-native"})
            elif self.path in {"/api/tags", "/api/ps"}:
                unique = {entry[1]["name"]: entry[1] for entry in registry.values()}
                self._send(200, {"models": list(unique.values())})
            elif urlsplit(self.path).path == "/api/web-search":
                self._serve_web_search()
            elif urlsplit(self.path).path == "/api/web-page":
                self._serve_web_page()
            elif urlsplit(self.path).path == "/api/media-search":
                self._serve_media_search()
            elif urlsplit(self.path).path == "/api/status":
                query = parse_qs(urlsplit(self.path).query)
                request_id = (query.get("request_id") or [None])[0]
                if request_id:
                    with request_lock:
                        state = dict(request_states.get(request_id) or {})
                    state.pop("started_monotonic", None)
                    self._send(200, {"request_id": request_id, "known": bool(state), **state})
                else:
                    with request_lock:
                        active = sum(1 for state in request_states.values() if state.get("active"))
                    self._send(200, {"ready": True, "active_requests": active,
                                     "backend": str(runtime.get("backend") or "Native"),
                                     "device": str(runtime.get("device") or "Local device"),
                                     "model": str(runtime.get("model") or "OLMo 3 1B")})
            else:
                self._send(404, {"error": "endpoint not found"})

        def do_POST(self) -> None:
            try:
                payload = self._read()
                if self.path == "/api/cancel":
                    request_id = payload.get("request_id")
                    if not isinstance(request_id, str) or not request_id:
                        raise ValueError("request_id is required")
                    with request_lock:
                        cancel_event = request_events.get(request_id)
                        state = request_states.get(request_id)
                        active = bool(state and state.get("active"))
                    if cancel_event is not None and active:
                        cancel_event.set()
                        _set_state(request_id, phase="cancelling", detail="Stop requested; waiting for the next safe stopping point")
                    self._send(200, {"request_id": request_id, "cancelled": bool(cancel_event is not None and active)})
                    return
                if self.path == "/api/show":
                    resolved = self._resolve(payload.get("model"))
                    if resolved is None:
                        return
                    model_id, public = resolved
                    self._send(200, {
                        "license": "",
                        "modelfile": f"FROM {public['name']}",
                        "parameters": "",
                        "template": "",
                        "details": public["details"],
                        "model_info": {"general.architecture": public["details"]["family"]},
                        "capabilities": ["completion"],
                        "sifo": {"model_id": model_id, "runtime": "native"},
                    })
                    return
                if self.path not in {"/api/chat", "/api/generate"}:
                    self._send(404, {"error": "endpoint not found"})
                    return
                resolved = self._resolve(payload.get("model"))
                if resolved is None:
                    return
                model_id, public = resolved
                if self.path == "/api/chat":
                    messages = payload.get("messages")
                    if not isinstance(messages, list) or not messages:
                        raise ValueError("messages must be a non-empty array")
                    normalised = []
                    for item in messages:
                        if not isinstance(item, dict):
                            raise ValueError("each message must be an object")
                        role, text = item.get("role"), item.get("content")
                        if role not in {"system", "user", "assistant"} or not isinstance(text, str):
                            raise ValueError("only system/user/assistant text messages are supported")
                        if item.get("images") or item.get("tool_calls"):
                            raise ValueError("this native executor currently accepts text messages only")
                        normalised.append({"role": role, "content": text})
                else:
                    prompt = payload.get("prompt")
                    if not isinstance(prompt, str) or not prompt:
                        raise ValueError("prompt must be a non-empty string")
                    normalised = []
                    if payload.get("system"):
                        normalised.append({"role": "system", "content": str(payload["system"])})
                    normalised.append({"role": "user", "content": prompt})
                options = payload.get("options") or {}
                if not isinstance(options, dict):
                    raise ValueError("options must be an object")
                options = dict(options)
                options["_sifo_api_mode"] = "generate" if self.path == "/api/generate" else "chat"
                request_id = payload.get("request_id") or uuid.uuid4().hex
                if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
                    raise ValueError("request_id must be a non-empty string of at most 128 characters")
                cancel_event = threading.Event()
                started = time.monotonic()
                state = {
                    "active": True, "phase": "starting", "detail": "Preparing inference",
                    "prompt_tokens": 0, "processed_prompt_tokens": 0, "generated_tokens": 0,
                    "backend": str(runtime.get("backend") or "Native"),
                    "device": str(runtime.get("device") or "Local device"),
                    "model": str(runtime.get("model") or "OLMo 3 1B"),
                    "started_monotonic": started, "elapsed_seconds": 0.0, "cancelled": False,
                }
                with request_lock:
                    if request_id in request_states and request_states[request_id].get("active"):
                        raise ValueError("request_id is already active")
                    request_states[request_id] = state
                    request_events[request_id] = cancel_event
                    if len(request_states) > 64:
                        for old_id, old_state in list(request_states.items()):
                            if not old_state.get("active") and old_id != request_id:
                                request_states.pop(old_id, None)
                                request_events.pop(old_id, None)
                                if len(request_states) <= 48:
                                    break

                def progress(update: Mapping[str, Any]) -> None:
                    if not isinstance(update, Mapping):
                        return
                    safe = {key: update[key] for key in (
                        "phase", "detail", "prompt_tokens", "processed_prompt_tokens", "generated_tokens"
                    ) if key in update}
                    _set_state(request_id, **safe)

                if getattr(executor, "supports_sifo_control", False):
                    options["_sifo_cancel_event"] = cancel_event
                    options["_sifo_progress_callback"] = progress
                try:
                    result = executor(model_id, normalised, options)
                    chunks = (result,) if isinstance(result, str) else result
                    if payload.get("stream", True):
                        self.send_response(200)
                        self.send_header("Content-Type", "application/x-ndjson")
                        self.send_header("Transfer-Encoding", "chunked")
                        self.send_header("Connection", "close")
                        self.end_headers()
                        for chunk in chunks:
                            if not isinstance(chunk, str):
                                raise NativeBridgeError("native executor yielded a non-text chunk")
                            if not chunk:
                                continue
                            if self.path == "/api/generate":
                                item = {"model": public["name"], "created_at": public["modified_at"],
                                        "response": chunk, "done": False}
                            else:
                                item = {"model": public["name"], "created_at": public["modified_at"],
                                        "message": {"role": "assistant", "content": chunk}, "done": False}
                            self._write_chunk(_json_bytes(item) + b"\n")
                        _set_state(request_id, phase="cancelled" if cancel_event.is_set() else "complete",
                                   detail="Generation stopped" if cancel_event.is_set() else "Response complete",
                                   cancelled=cancel_event.is_set())
                        final = {"model": public["name"], "created_at": public["modified_at"],
                                 "done": True, "cancelled": cancel_event.is_set(),
                                 "total_duration": int((time.monotonic()-started)*1e9)}
                        self._write_chunk(_json_bytes(final) + b"\n")
                        self.wfile.write(b"0\r\n\r\n")
                        self.wfile.flush()
                    else:
                        text = "".join(chunks)
                        if self.path == "/api/generate":
                            output = {"model": public["name"], "created_at": public["modified_at"],
                                      "response": text, "done": True,
                                      "cancelled": cancel_event.is_set(),
                                      "total_duration": int((time.monotonic()-started)*1e9)}
                        else:
                            output = {"model": public["name"], "created_at": public["modified_at"],
                                      "message": {"role": "assistant", "content": text}, "done": True,
                                      "cancelled": cancel_event.is_set(),
                                      "total_duration": int((time.monotonic()-started)*1e9)}
                        self._send(200, output)
                finally:
                    _set_state(request_id, active=False,
                               phase="cancelled" if cancel_event.is_set() else "complete",
                               detail="Generation stopped" if cancel_event.is_set() else "Ready",
                               cancelled=cancel_event.is_set())
                    with request_lock:
                        request_events.pop(request_id, None)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._send(400, {"error": str(exc)})
            except Exception as exc:
                try:
                    self._send(500, {"error": f"SIFO native inference failed: {exc}"})
                except OSError:
                    pass

        def _write_chunk(self, payload: bytes) -> None:
            self.wfile.write(f"{len(payload):X}\r\n".encode("ascii"))
            self.wfile.write(payload + b"\r\n")
            self.wfile.flush()

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server
