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
    assert "<!-- WikiPro article 1: a-001 -->" in collection
    assert "<!-- WikiPro article 2: a-002 -->" in collection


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
