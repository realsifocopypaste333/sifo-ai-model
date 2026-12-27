"""SIFO direct web and media search.

Port of the direct-retrieval behavior used by SIFO Super Chat. Search and source
retrieval run independently of the language model. The caller can render these
structured records in any UI or HTTP server.
"""
from __future__ import annotations

import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote, urlparse, urlsplit

import requests
from ddgs import DDGS

USER_AGENT = "SIFO-Native-Search/1.0 (+https://github.com/realsifocopypaste333/sifo-ai-model)"
TIMEOUT = (5, 20)
MAX_RESULTS = 10
MAX_PAGE_BYTES = 16 * 1024 * 1024


def _valid_http_url(value: str) -> bool:
    try:
        p = urlsplit(str(value or "").strip())
        return p.scheme in {"http", "https"} and bool(p.hostname) and not p.username and not p.password
    except ValueError:
        return False


def _search_text(query: str, limit: int = 8) -> list[dict]:
    """Independent metasearch: DDGS auto backend, then Bing/Brave/Google."""
    query = str(query or "").strip()
    if not query or len(query) > 600:
        return []
    limit = max(1, min(int(limit), 20))
    for backend in ("auto", "bing,brave,google"):
        try:
            raw = list(DDGS().text(query, max_results=limit, backend=backend) or [])
        except Exception:
            continue
        found, seen = [], set()
        for item in raw:
            url = str(item.get("href") or "").strip()
            if not _valid_http_url(url) or url in seen:
                continue
            seen.add(url)
            found.append({
                "title": str(item.get("title") or urlparse(url).hostname)[:300],
                "url": url[:2048],
                "published": str(item.get("date") or item.get("published") or "")[:80],
                "snippet": str(item.get("body") or "")[:1600],
                "source": urlparse(url).hostname or "",
            })
        if found:
            return found
    return []


def _parallel_queries(queries: list[str], per_query: int = 8) -> list[dict]:
    records, seen = [], set()
    with ThreadPoolExecutor(max_workers=min(5, len(queries) or 1)) as pool:
        batches = list(pool.map(lambda q: _search_text(q, per_query), queries))
    for batch in batches:
        for item in batch:
            key = item["url"].split("#", 1)[0].rstrip("/").casefold()
            if key not in seen:
                seen.add(key)
                records.append(item)
    return records


def search_web(query: str, limit: int = MAX_RESULTS) -> dict:
    """Search exact subject, Wikipedia, Fandom, Grokipedia and official sources."""
    q = str(query or "").strip()
    if not q or len(q) > 600:
        raise ValueError("query must contain 1-600 characters")
    queries = [
        q,
        f"site:en.wikipedia.org {q}",
        f"site:fandom.com OR site:wikia.com {q}",
        f"site:grokipedia.com {q}",
        f"{q} official website",
    ]
    results = _parallel_queries(queries, 8)
    terms = {t.casefold() for t in re.findall(r"[\w'-]{2,}", q)}
    def score(item):
        text = (item["title"] + " " + item["snippet"] + " " + item["url"]).casefold()
        return sum(2 if term in item["title"].casefold() else 1 for term in terms if term in text)
    results.sort(key=score, reverse=True)
    return {"query": q, "results": results[:max(1, min(int(limit), MAX_RESULTS))],
            "search_engine": "DDGS multi-backend", "ai_required": False}


def fetch_page(url: str, max_bytes: int = MAX_PAGE_BYTES) -> dict:
    """Fetch a public HTTP(S) page directly; does not bypass access controls."""
    if not _valid_http_url(url):
        raise ValueError("Only public HTTP(S) URLs are accepted")
    response = requests.get(url, headers={"User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5"},
        timeout=TIMEOUT, stream=True, allow_redirects=True)
    response.raise_for_status()
    chunks, size = [], 0
    for chunk in response.iter_content(65536):
        size += len(chunk)
        if size > max_bytes:
            raise ValueError("page exceeds configured retrieval limit")
        chunks.append(chunk)
    body = b"".join(chunks)
    return {"url": response.url, "status": response.status_code,
            "content_type": response.headers.get("content-type", ""),
            "body": body.decode(response.encoding or "utf-8", errors="replace"),
            "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
            "retrieval": "original-http-response"}


def fetch_wikipedia_article(url: str) -> dict | None:
    """Use official MediaWiki parse API as fallback for en/id Wikipedia pages."""
    p = urlsplit(str(url or "").strip())
    host = (p.hostname or "").casefold()
    if p.scheme != "https" or host not in {"en.wikipedia.org", "id.wikipedia.org"} or not p.path.startswith("/wiki/"):
        return None
    title = unquote(p.path.split("/wiki/", 1)[1]).replace("_", " ").strip()
    if not title or len(title) > 500:
        return None
    response = requests.get(f"https://{host}/w/api.php", params={
        "action": "parse", "page": title, "prop": "text|displaytitle|revid",
        "disableeditsection": 1, "redirects": 1, "format": "json", "formatversion": 2,
    }, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, timeout=TIMEOUT)
    response.raise_for_status()
    page = response.json().get("parse") or {}
    html = page.get("text") or ""
    if isinstance(html, dict):
        html = html.get("*") or ""
    if not isinstance(html, str) or not html.strip():
        return None
    return {"title": page.get("displaytitle") or page.get("title") or title,
            "url": f"https://{host}/wiki/{quote(str(page.get('title') or title).replace(' ', '_'), safe='()!,')}",
            "html": html, "revision_id": page.get("revid"),
            "retrieval": "mediawiki-api-rendered-html", "ai_required": False}


def search_video(query: str, limit: int = 50, page: int = 1) -> dict:
    """YouTube-first discovery; playback remains on the official YouTube player."""
    q = str(query or "").strip()
    if not q:
        raise ValueError("query is required")
    limit = max(1, min(int(limit), 50))
    page = max(1, int(page))
    offset = (page - 1) * limit
    found, seen = [], set()
    try:
        import yt_dlp
        opts = {"quiet": True, "no_warnings": True, "skip_download": True,
                "extract_flat": "in_playlist", "playlistend": offset + limit,
                "ignoreerrors": True, "socket_timeout": 10,
                "extractor_args": {"youtube": {"player_client": ["tv", "web_safari", "ios", "android"]}}}
        with yt_dlp.YoutubeDL(opts) as ydl:
            data = ydl.extract_info(f"ytsearch{offset + limit}:{q}", download=False)
        for entry in (data or {}).get("entries", []) or []:
            vid = str(entry.get("id") or "")
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) or vid in seen:
                continue
            seen.add(vid)
            found.append({"title": entry.get("title") or "YouTube video",
                "url": f"https://www.youtube.com/watch?v={vid}",
                "embed_url": f"https://www.youtube.com/embed/{vid}",
                "thumbnail": entry.get("thumbnail"), "platform": "YouTube"})
    except Exception:
        pass
    if len(found) < limit:
        for item in _search_text(f"site:youtube.com/watch {q}", min(40, limit * 2)):
            match = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", item["url"])
            if match and match.group(1) not in seen:
                vid = match.group(1); seen.add(vid)
                found.append({"title": item["title"], "url": f"https://www.youtube.com/watch?v={vid}",
                    "embed_url": f"https://www.youtube.com/embed/{vid}", "platform": "YouTube"})
    return {"query": q, "page": page, "results": found[offset:offset + limit] if len(found) > offset else found[:limit],
            "player": "official-youtube-embed", "ai_required": False}


def search_audio(query: str, limit: int = 12) -> dict:
    """Discover public audio/media across supported platforms."""
    q = str(query or "").strip()
    if not q:
        raise ValueError("query is required")
    results = _parallel_queries([
        f"site:youtube.com {q} music OR audio",
        f"site:odysee.com {q}", f"site:peertube.tv {q}",
        f"site:bilibli.com OR site:bilibili.com {q}",
        f"site:vimeo.com {q}", f"site:dailymotion.com {q}",
    ], 8)
    return {"query": q, "results": results[:max(1, min(int(limit), 12))],
            "ai_required": False}


def search_images(query: str, limit: int = 100) -> dict:
    """Return direct image-index candidates; download/archive is a separate step."""
    q = str(query or "").strip()
    if not q:
        raise ValueError("query is required")
    candidates, seen = [], set()
    variants = [q, f"{q} photos", f"{q} images", f"{q} gallery", f"{q} portrait"]
    for variant in variants:
        try:
            items = DDGS().images(variant, max_results=min(100, int(limit))) or []
        except Exception:
            continue
        for item in items:
            url = str(item.get("image") or "").strip()
            if not _valid_http_url(url) or url in seen:
                continue
            seen.add(url)
            candidates.append({"title": str(item.get("title") or q)[:300],
                "image_url": url, "thumbnail": item.get("thumbnail"),
                "source": item.get("source") or "", "query_variant": variant})
            if len(candidates) >= int(limit):
                return {"query": q, "results": candidates, "ai_required": False}
    return {"query": q, "results": candidates, "ai_required": False}


def detect_direct_search_request(message: str) -> dict | None:
    """Route explicit search/media commands without calling a language model."""
    text = re.sub(r"\s+", " ", str(message or "")).strip()
    if not text or len(text) > 20000:
        return None
    patterns = {
        "video": r"\b(video|videos|clip|klip)\b",
        "image": r"\b(image|images|gambar|foto|photo|photos|picture|wallpaper)\b",
        "audio": r"\b(audio|lagu|musik|music|song|songs|podcast)\b",
        "web": r"\b(wikipedia|wiki|web|internet|website|situs|referensi|news|berita)\b",
    }
    kind = next((k for k, pat in patterns.items() if re.search(pat, text, re.I)), None)
    if not kind or not re.search(r"\b(cari|carikan|temukan|tampilkan|search|find|show|research|check|cek|telusuri|buka)\b", text, re.I):
        return None
    query = re.sub(r"\b(cari|carikan|temukan|tampilkan|search|find|show|research|check|cek|telusuri|buka|di|on|the|web|internet|wikipedia|wiki|video|videos|clip|klip|image|images|gambar|foto|photo|photos|picture|wallpaper|audio|lagu|musik|music|song|songs|podcast)\b", " ", text, flags=re.I)
    query = re.sub(r"\s+", " ", query).strip(" .,!?")
    return {"kind": kind, "query": query} if query else None


__all__ = ["search_web", "fetch_page", "fetch_wikipedia_article", "search_video",
           "search_audio", "search_images", "detect_direct_search_request"]
