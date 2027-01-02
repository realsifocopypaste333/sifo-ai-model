# WikiPro templates and bulk composition

This guide documents the implemented formatter in `src/sifo/formatting/wikipro.py`, the native bridge structural audit, and Web Chat rendering. These are separate layers: the formatter composes Markdown from caller-supplied fields, the bridge checks structure, and the browser renders headings/navigation. None proves factual truth or citation support.

## Supported templates

`get_template(intent, language="en")` returns canonical section keys and labels. The current deterministic formatter has two shapes:
- `intent="person"`: four biography sections — background, career, contributions, legacy.
- Every other intent: three common sections — overview, background, details.

Language is Indonesian when `language` begins with `id`; otherwise it is English. There is not a unique deterministic section catalogue for every answer intent. Native answer-orchestration prompts may include family-specific instructions; that is separate from this formatter API.

## Render one article

```python
from sifo.formatting.wikipro import render_article

markdown = render_article(
    title="Contoh topik",
    lead="Kalimat identifikasi pertama. Kalimat identifikasi kedua.",
    facts={"Kategori": "Contoh", "Status": "Terverifikasi sebagian"},
    sections={
        "overview": "Gambaran umum berdasarkan bahan yang tersedia.",
        "background": "Konteks yang didukung bahan.",
        "details": "Rincian dan analisis yang didukung bahan.",
    },
    sources=[{"title": "Dokumentasi", "url": "https://example.org/docs"}],
    limitations="Data yang tidak tersedia tidak disimpulkan.",
    intent="factual",
    language="id",
)
```

The result contains one H1, a two- or three-sentence lead, a two-column facts table, a right-aligned `<nav align="right">` with a two-column TOC, the template H2 sections, and a final sources/limitations H2. The TOC includes every template section and the final sources/limitations heading. Biography has four template sections; other intents have three. Empty section bodies receive an unavailable-information sentence. An empty facts mapping receives a placeholder status row. Leads shorter than two sentences are supplemented; leads longer than three are reduced to their first three sentences.

Source links are included only for mappings with a non-empty title and a URL beginning with `http://` or `https://`. This is a syntax check only—not a network fetch, source validation, citation-support check, or fact-check. The formatter uses caller-provided fields and does not retrieve or invent evidence.

## Heading IDs and anchors

The public `heading_slug(value)` helper is shared by the formatter and native bridge. It applies Unicode NFKC normalization, lowercase conversion (matching JavaScript `toLowerCase()`, not Unicode case-folding), keeps Unicode letters/numbers plus underscore, spaces and hyphens, removes other characters, trims the result, and converts whitespace runs to hyphens. If nothing remains, it returns `section`.

Duplicate normalized headings are disambiguated by the structural audit and browser renderer with `-1`, `-2`, and later suffixes. A valid WikiPro TOC links every H2 in exact document order. The audit ignores heading/table/navigation-like content inside backtick and tilde fenced code.

## Browser navigation

On wide screens the recognized TOC floats right. At viewport widths of 640 px or less it becomes full-width above the sections. If a recognised WikiPro article has a missing, malformed, incomplete, or out-of-order TOC, Web Chat can rebuild a display-only TOC from the actual H2 headings. This does not modify Markdown saved in conversation history or add the repaired TOC to later model context. Generic answers and content not recognised as articles are not upgraded to WikiPro.

## Native format audit and retry

The bridge's `_verify_answer_format` returns structural status and warning codes. For WikiPro it checks title, lead, facts-table shape/position, required sections, final source-and-limitations heading (with a language-specific label), fenced-code balance, heading hierarchy, right-aligned TOC wrapper, two-column TOC table, and exact anchor order. A structural pass does not prove factual accuracy or source support.

- **Streaming (default):** tokens are forwarded immediately. The completed response is audited and `sifo.answer_format_verification` is returned in the final stream frame. The normal stream is not buffered for retry, and an audit failure does not retract text already shown.
- **Non-streaming:** the response includes the format audit. One full rewrite can be enabled only for `/api/chat` or `/api/generate`, with `stream: false`, a WikiPro route, and `SIFO_WIKIPRO_AUTO_RETRY` set to `1`, `true`, `yes`, or `on`. Default is `0` (disabled). If the initial answer fails, one rewrite is attempted. If the rewrite also fails, the request returns an error; this retry path does not automatically publish a synthetic or extractive fallback.

See [Answer Orchestration](ANSWER-ORCHESTRATION.md) and [Real Browser and Integration Testing](TESTING-REAL-BROWSER-AND-INTEGRATION.md).

## Compose completed articles

```python
from sifo.formatting.wikipro import compose_collection

bundle = compose_collection(
    [
        {"id": "article-0001", "title": "First article", "content": first_markdown},
        {"id": "article-0002", "title": "Second article", "content": second_markdown},
    ],
    title="WikiPro reference collection",
    max_articles=5000,
)
```

Each mapping requires a unique non-empty `id` and non-empty string `content`; `title` is optional and defaults to the ID. The composer preserves input order and article content after trimming surrounding whitespace, creates an index and per-article anchors, and does not parse, regenerate, validate, or persist article bodies. Invalid entries or duplicate IDs raise `ValueError`.

The limits are 5,000 articles by default (`max_articles`) and 20,000,000 total characters (`max_characters`); one article cannot exceed the same character cap. At least one article is required. Exceeding a limit raises `ValueError` rather than silently truncating content. These limits do not mean SIFO automatically generates or stores thousands of articles.

## Performance target and operational limits

The five-minute end-to-end delivery objective is an operational target, not a formatter guarantee. The formatter performs local string composition only. A production service objective still needs measurements on the target model/hardware, representative load tests, and enforced timeouts/cancellation. Measure routing/retrieval, time to first token, model generation, and total request latency separately. Keep interactive streaming enabled when early token delivery matters; do not generate a large collection in one unbounded request.
