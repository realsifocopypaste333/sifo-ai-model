"""Deterministic WikiPro templates and lossless multi-article composition.

This module formats supplied content; it never invents missing facts or sources.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata
from typing import Iterable, Mapping, Sequence
from urllib.parse import quote


@dataclass(frozen=True)
class WikiProTemplate:
    intent: str
    sections: tuple[tuple[str, str], ...]
    language: str = "en"


_EN_COMMON = (
    ("overview", "Overview"),
    ("background", "Background and context"),
    ("details", "Key details and analysis"),
)
_ID_COMMON = (
    ("overview", "Gambaran umum"),
    ("background", "Latar belakang dan konteks"),
    ("details", "Rincian dan analisis"),
)
_PERSON_EN = (
    ("background", "Background and early life"),
    ("career", "Career"),
    ("contributions", "Major work and contributions"),
    ("legacy", "Influence and legacy"),
)
_PERSON_ID = (
    ("background", "Latar belakang dan kehidupan awal"),
    ("career", "Karier"),
    ("contributions", "Karya utama dan kontribusi"),
    ("legacy", "Pengaruh dan warisan"),
)


def get_template(intent: str, language: str = "en") -> WikiProTemplate:
    """Return the canonical template for an answer family."""
    family = str(intent or "factual").strip().casefold()
    lang = "id" if str(language).casefold().startswith("id") else "en"
    if family == "person":
        sections = _PERSON_ID if lang == "id" else _PERSON_EN
    else:
        sections = _ID_COMMON if lang == "id" else _EN_COMMON
    return WikiProTemplate(family, sections, lang)


def _clean(value: object, limit: int = 200_000) -> str:
    if value is None:
        return ""
    return str(value).strip()[:limit]


def heading_slug(value: object) -> str:
    """Return the exact normalized heading ID used by the browser renderer.

    NFKC normalization and lowercase (rather than Unicode case-folding) are
    intentional: the browser uses JavaScript toLowerCase() for these IDs.
    """
    normalized = unicodedata.normalize("NFKC", str(value or "")).lower()
    slug = "".join(
        char for char in normalized
        if unicodedata.category(char)[0] in {"L", "N"} or char in "_ -"
    )
    return re.sub(r"\s+", "-", slug.strip()) or "section"


def _slug(value: str) -> str:
    """Backward-compatible internal alias for :func:`heading_slug`."""
    return heading_slug(value)


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]


def render_article(
    *,
    title: str,
    lead: str,
    facts: Mapping[str, object] | None,
    sections: Mapping[str, object] | None,
    sources: Sequence[Mapping[str, object]] | None = None,
    limitations: str = "",
    intent: str = "factual",
    language: str = "en",
) -> str:
    """Render one article using the stable WikiPro shell and supplied content only."""
    template = get_template(intent, language)
    title = " ".join(_clean(title, 500).split()) or ("Artikel tanpa judul" if template.language == "id" else "Untitled article")
    lead = " ".join(_clean(lead, 4_000).split())
    lead_sentences = _sentences(lead)
    if len(lead_sentences) < 2:
        lead = (lead + " " if lead else "") + (
            "Informasi yang tersedia belum cukup untuk memastikan rincian lebih lanjut."
            if template.language == "id" else
            "Available information is insufficient to confirm further details."
        )
    elif len(lead_sentences) > 3:
        lead = " ".join(lead_sentences[:3])

    facts = facts if isinstance(facts, Mapping) else {}
    sections = sections if isinstance(sections, Mapping) else {}
    if template.language == "id":
        facts_heading = "Fakta utama"
        unknown = "Belum tersedia"
        source_heading = "Sumber dan batasan informasi"
        no_source = "Tidak ada sumber yang disertakan untuk artikel ini."
        limitation_default = "Rincian yang tidak didukung sumber tidak disimpulkan."
    else:
        facts_heading = "Key facts"
        unknown = "Not available"
        source_heading = "Sources and information limitations"
        no_source = "No sources were supplied for this article."
        limitation_default = "Unsupported details have not been inferred."

    field_label, detail_label = ("Bidang", "Rincian") if template.language == "id" else ("Field", "Details")
    rows = [
        f"# {title}",
        "",
        lead,
        "",
        f"**{facts_heading}**",
        "",
        f"| {field_label} | {detail_label} |",
        "|---|---|",
    ]
    for key, value in facts.items():
        label = _clean(key, 120).replace("|", "\\|")
        detail = _clean(value, 1_000).replace("|", "\\|").replace("\n", " ")
        if label and detail:
            rows.append(f"| {label} | {detail} |")
    if len(rows) == 8:
        rows.append(f"| Status | {unknown} |")

    rows.extend(["", '<nav align="right">', "", "| Contents | Section |", "|---|---|"])
    section_titles = list(template.sections) + [("sources", source_heading)]
    for index, (key, heading) in enumerate(section_titles, 1):
        rows.append(f"| {index:02d} | [{heading}](#{_slug(heading)}) |")
    rows.extend(["", "</nav>", ""])

    for key, heading in template.sections:
        body = _clean(sections.get(key), 200_000)
        if not body:
            body = (
                "Informasi yang memadai belum tersedia dalam sumber yang diberikan."
                if template.language == "id" else
                "Sufficient information was not present in the supplied material."
            )
        rows.extend([f"## {heading}", "", body, ""])

    rows.extend([f"## {source_heading}", ""])
    valid_sources = []
    for source in sources or ():
        if not isinstance(source, Mapping):
            continue
        label = _clean(source.get("title"), 300)
        url = _clean(source.get("url"), 2_048)
        if label and re.match(r"^https?://", url):
            valid_sources.append(f"- [{label}]({url})")
    rows.extend(valid_sources or [no_source])
    rows.extend(["", _clean(limitations, 4_000) or limitation_default, ""])
    return "\n".join(rows)


def compose_collection(
    articles: Iterable[Mapping[str, object]],
    *,
    title: str = "WikiPro Collection",
    max_articles: int = 5_000,
    max_characters: int = 20_000_000,
) -> str:
    """Combine up to 5,000 already-rendered articles without rewriting their bodies.

    Each item requires a unique id and a non-empty markdown body. Input order is
    preserved, duplicate IDs are rejected, and a collection index is generated.
    """
    if not 1 <= max_articles <= 5_000:
        raise ValueError("max_articles must be between 1 and 5000")
    material: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    total = 0
    for item in articles:
        if len(material) >= max_articles:
            raise ValueError("collection exceeds the configured article limit")
        if not isinstance(item, Mapping):
            raise ValueError("each collection entry must be a mapping")
        article_id = _clean(item.get("id"), 128)
        article_title = _clean(item.get("title"), 500)
        raw_body = item.get("content")
        if not isinstance(raw_body, str):
            raise ValueError("each collection entry content must be a string")
        body = raw_body.strip()
        if len(body) > max_characters:
            raise ValueError("an article exceeds the configured character limit")
        if not article_id or not body:
            raise ValueError("each collection entry requires a unique id and content")
        if article_id in seen:
            raise ValueError(f"duplicate article id: {article_id}")
        seen.add(article_id)
        total += len(body)
        if total > max_characters:
            raise ValueError("collection exceeds the configured character limit")
        material.append((article_id, article_title or article_id, body))

    if not material:
        raise ValueError("at least one article is required")
    heading = _clean(title, 500) or "WikiPro Collection"
    output = [f"# {heading}", "", f"Articles: {len(material)}", "", "## Collection index", ""]
    for index, (article_id, article_title, _) in enumerate(material, 1):
        output.append(f"{index}. [{article_title}](#article-{quote(article_id, safe='')})")
    for index, (article_id, article_title, body) in enumerate(material, 1):
        output.extend([
            "",
            f'<a id="article-{quote(article_id, safe="")}"></a>',
            "",
            f"**Article {index}: {article_title}**",
            "",
            body,
        ])
    return "\n".join(output).rstrip() + "\n"
