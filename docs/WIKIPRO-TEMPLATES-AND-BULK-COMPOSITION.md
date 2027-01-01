# WikiPro templates and bulk composition

The native answer bridge already selects the WikiPro prompt contract and audits
completed article structure. This module adds a deterministic, reusable
formatting layer for content pipelines that need to render or assemble many
WikiPro articles.

## One article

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

The renderer supplies the stable WikiPro shell: one H1, a two- or three-sentence
lead, two-column facts table, right-aligned two-column contents table, the
intent-specific sections, and a final sources/limitations section. Missing
section content is marked as unavailable; the renderer does not invent facts
or sources. Biography articles use the four canonical biography sections.

## Combine large collections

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

Collection composition preserves input order and each article body, creates a
collection index, rejects duplicate IDs, and enforces configurable article and
character limits. The default limits are 5,000 articles and 20 million
characters. This is a bounded composition limit, not a claim that SIFO has
generated or stored 5,000 articles automatically. Generate articles in batches,
persist each completed article, then pass the completed records to the composer.

## Latency target

The five-minute goal is an operational target for end-to-end answer delivery,
not a guarantee supplied by Markdown formatting. Streaming should remain enabled
for interactive answers so users receive tokens while generation continues.
Avoid making the model generate an entire bulk collection in one request:
generate one article per bounded job, persist it, and compose completed outputs
afterward. Track routing/retrieval time separately from model inference time.
A production five-minute service objective still requires measured hardware
benchmarks, deadline/cancellation enforcement in the runtime, and load testing
with the actual model and expected concurrency.
