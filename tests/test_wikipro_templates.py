from sifo.formatting.wikipro import compose_collection, get_template, render_article


def test_person_template_has_canonical_biography_sections():
    template = get_template("person", "id")
    assert [key for key, _ in template.sections] == [
        "background", "career", "contributions", "legacy"
    ]


def test_render_article_creates_complete_indonesian_wikipro_shell():
    article = render_article(
        title="Contoh",
        lead="Ini kalimat pertama. Ini kalimat kedua.",
        facts={"Kategori": "Contoh"},
        sections={
            "overview": "Gambaran yang didukung.",
            "background": "Konteks yang tersedia.",
            "details": "Rincian yang tersedia.",
        },
        intent="factual",
        language="id",
    )
    assert article.startswith("# Contoh")
    assert "| Kategori | Contoh |" in article
    assert '<nav align="right">' in article
    assert "## Sumber dan batasan informasi" in article
    assert "Informasi yang memadai belum tersedia" not in article


def test_collection_composes_many_articles_in_input_order():
    collection = compose_collection([
        {"id": "a-001", "title": "Satu", "content": "# Satu\nIsi satu."},
        {"id": "a-002", "title": "Dua", "content": "# Dua\nIsi dua."},
    ], title="Kompilasi")
    assert collection.index("Satu") < collection.index("Dua")
    assert "**Article 1: Satu**" in collection
    assert "**Article 2: Dua**" in collection


def test_collection_rejects_duplicate_ids_and_oversized_batches():
    duplicate = [
        {"id": "same", "content": "one"},
        {"id": "same", "content": "two"},
    ]
    try:
        compose_collection(duplicate)
    except ValueError as exc:
        assert "duplicate article id" in str(exc)
    else:
        raise AssertionError("duplicate IDs must be rejected")

    try:
        compose_collection(
            [{"id": "one", "content": "12345"}], max_characters=4
        )
    except ValueError as exc:
        assert "character limit" in str(exc)
    else:
        raise AssertionError("oversized collection must be rejected")



def test_rendered_article_passes_native_wikipro_format_audit():
    from sifo.runtime.ollama_native_bridge import _verify_answer_format

    long_text = (
        "Topik ini memiliki konteks historis dan teknis yang dijelaskan dari "
        "bahan yang tersedia. Rincian berikut membedakan fakta terverifikasi "
        "dari hal yang belum dapat dipastikan. "
    ) * 3
    article = render_article(
        title="Contoh Referensi",
        lead="Ini adalah kalimat pengenal pertama. Ini adalah kalimat pengenal kedua.",
        facts={"Jenis": "Referensi", "Status": "Berdasarkan sumber"},
        sections={
            "overview": long_text,
            "background": long_text,
            "details": long_text,
        },
        sources=[{"title": "Dokumentasi", "url": "https://example.org/docs"}],
        intent="factual",
        language="id",
    )
    audit = _verify_answer_format(article, {
        "intent": "factual",
        "format_profile": "wikipro",
    })
    assert audit["status"] == "passed", audit["warnings"]


def test_collection_rejects_single_article_over_limit_without_truncation():
    try:
        compose_collection(
            [{"id": "one", "content": "12345"}], max_characters=4
        )
    except ValueError as exc:
        assert "article exceeds" in str(exc)
    else:
        raise AssertionError("oversized article must be rejected")


def test_heading_slug_matches_browser_nfkc_lowercase_and_empty_fallback():
    from sifo.formatting.wikipro import heading_slug

    assert heading_slug("Straße") == "straße"
    assert heading_slug("ＡＢＣ") == "abc"
    assert heading_slug("Café 日本語") == "café-日本語"
    assert heading_slug("Heading & details") == "heading-details"
    assert heading_slug("!!!") == "section"


def test_rendered_article_uses_normalized_unicode_toc_anchors():
    article = render_article(
        title="東京とCafé",
        lead="Ini kalimat pertama. Ini kalimat kedua.",
        facts={"Jenis": "Pengujian", "Status": "Sumber disediakan"},
        sections={
            "overview": "Gambaran topik yang didukung sumber.",
            "background": "Konteks yang tersedia dan batasannya.",
            "details": "Rincian yang dapat diperiksa.",
        },
        language="id",
    )
    assert "[Gambaran umum](#gambaran-umum)" in article
    assert "[Sumber dan batasan informasi](#sumber-dan-batasan-informasi)" in article
