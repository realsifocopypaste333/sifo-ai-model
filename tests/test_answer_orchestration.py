import json
import sqlite3

import pytest

from sifo.orchestration.answering import AnswerOrchestrator


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Who is Richard Stallman?", "person"),
        ("Where is Mount Fuji?", "place"),
        ("Why does Linux use a monolithic kernel?", "cause"),
        ("How do I install SIFO?", "how_to"),
        ("Write a Python function to sort a list", "programming"),
        ("Fix this traceback in the Python script", "troubleshooting"),
        ("Compare GNU/Linux and BSD", "comparison"),
        ("Which option do you recommend?", "recommendation"),
        ("What is SQL?", "definition"),
        ("Summarize the main points", "summary"),
        ("Analyze the risks and implications", "analysis"),
        ("Calculate 17 percent of 250", "math"),
        ("Compute 17 percent of 250", "math"),
        ("Compute the determinant of a matrix", "math"),
        ("Translate this paragraph into Indonesian", "translation"),
        ("Write a formal email to the team", "writing"),
        ("Brainstorm a science-fiction story", "creative"),
        ("Jelaskan sejarah GNU dan Linux", "factual"),
    ],
)
def test_answer_router_classifies_common_question_families(tmp_path, question, expected):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    result = router.route(question)
    assert result["intent"] == expected
    assert result["label"]
    assert result["confidence"] > 0
    assert "[SIFO ANSWER ORCHESTRATION" in result["guidance"]
    assert "Professional quality gate" in result["guidance"]


def test_person_questions_default_to_a_balanced_encyclopedic_profile(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    result = router.route("Who is Richard Stallman?")

    assert result["intent"] == "person"
    assert result["variation"]["depth"] == "balanced"
    assert result["variation"]["structure"] == "profile"
    assert "WIKIPRO BIOGRAPHY FORMAT" in result["guidance"]
    assert "Background and early life" in result["guidance"]
    assert "Career; Major work and contributions" in result["guidance"]
    assert "Major work and contributions" in result["guidance"]
    assert "Influence and legacy" in result["guidance"]
    assert "250–450 words" in result["guidance"]
    assert "two-column Markdown table of contents" in result["guidance"]
    assert "right-aligned HTML nav wrapper" in result["guidance"]


def test_explicitly_brief_person_request_stays_brief(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    result = router.route("Who is Richard Stallman? Keep it brief.")

    assert result["intent"] == "person"
    assert result["variation"]["depth"] == "brief"
    assert result["variation"]["structure"] == "quick-profile"
    assert result["format_profile"] == "wikipro"
    assert "There is no brief/compact exception" in result["guidance"]
    assert "Sources and limitations" in result["guidance"]




@pytest.mark.parametrize(
    "question",
    [
        "Where is Mount Fuji?",
        "Why does Linux use a monolithic kernel?",
        "How do I install SIFO?",
        "Fix this traceback in the Python script",
        "Compare GNU/Linux and BSD",
        "Which option do you recommend?",
        "What is SQL?",
        "Summarize the main points",
        "Analyze the risks and implications",
        "Jelaskan sejarah GNU dan Linux",
    ],
)
def test_all_knowledge_article_families_use_mandatory_wikipro(tmp_path, question):
    router = AnswerOrchestrator(tmp_path / "wikipro-articles.sqlite3")
    result = router.route(question)
    assert result["format_profile"] == "wikipro"
    assert "WIKIPRO ARTICLE FORMAT" in result["guidance"]
    assert "two-column Markdown table of contents" in result["guidance"]
    assert "Sources and limitations" in result["guidance"]
    assert "There is no brief/compact exception" in result["guidance"]



def test_casual_greeting_is_not_misclassified_as_a_knowledge_article(tmp_path):
    router = AnswerOrchestrator(tmp_path / "casual-chat.sqlite3")
    result = router.route("hello")
    assert result["intent"] == "factual"
    assert result["format_profile"] == "compact"
    assert "WIKIPRO ARTICLE FORMAT" not in result["guidance"]



def test_person_articles_keep_full_wikipro_shell_even_for_explicit_brief_requests(tmp_path):
    router = AnswerOrchestrator(tmp_path / "wikipro-brief.sqlite3")
    result = router.route("Who is Richard Stallman? Keep it brief.")
    assert result["variation"]["depth"] == "brief"
    assert result["format_profile"] == "wikipro"
    for marker in (
        "two-column Markdown facts table",
        "two-column Markdown table of contents",
        "Background and early life",
        "Major work and contributions",
        "Influence and legacy",
        "Sources and limitations",
    ):
        assert marker in result["guidance"]

def test_answer_router_reuses_prior_intent_for_follow_up(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    result = router.route(
        "What did he create?",
        history=[
            {"role": "user", "content": "Who is Linus Torvalds?"},
            {"role": "assistant", "content": "Linus Torvalds created the Linux kernel."},
        ],
    )
    assert result["intent"] == "person"
    assert result["base_intent"] == "person"
    assert result["follow_up"] is True
    assert "preceding conversation" in result["guidance"]
    assert "Who is Linus Torvalds?" not in result["guidance"]


def test_short_why_follow_up_inherits_previous_question_family(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    result = router.route(
        "Why?",
        history=[{"role": "user", "content": "Who is Richard Stallman?"}],
    )
    assert result["intent"] == "person"
    assert result["follow_up"] is True


def test_new_cause_question_does_not_inherit_previous_person_route(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    result = router.route(
        "Why is free software important?",
        history=[{"role": "user", "content": "Who is Richard Stallman?"}],
    )
    assert result["intent"] == "cause"
    assert result["follow_up"] is False


def test_concept_name_is_not_misclassified_as_programming(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    assert router.route("What is Python?")["intent"] == "definition"
    assert router.route("What is Java?")["intent"] == "definition"
    assert router.route("Write Java code to parse JSON")["intent"] == "programming"


def test_answer_router_generates_billions_of_compositional_variants(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    assert router.combination_count() >= 1_000_000_000
    result = router.route("Who is Richard Stallman?")
    assert result["combination_space"] == router.combination_count()
    assert len(result["variation"]) >= 10


def test_route_variants_are_saved_and_reproducible_from_sqlite(tmp_path):
    database = tmp_path / "orchestration.sqlite3"
    router = AnswerOrchestrator(database)
    result = router.route("Who is Richard Stallman?")
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT intent, query_sha256, variation_json, catalogue_version, scenario_id, workflow_json "
            "FROM answer_route_events WHERE id=?",
            (result["route_id"],),
        ).fetchone()
    stats = AnswerOrchestrator(database).stats()
    assert row is not None
    assert row[0] == "person"
    assert len(row[1]) == 64
    assert "Richard Stallman" not in row[1]
    assert '"depth"' in row[2]
    assert row[3] == stats["catalogue_version"]
    assert row[4] == result["scenario_id"]
    assert json.loads(row[5]) == result["workflow_blueprint"]
    assert stats["scenarios_recorded"] == 1
    assert stats["workflow_blueprints"] == 16
    assert stats["workflow_stages"] >= 70

    assert stats["routes_recorded"] == 1
    assert stats["intent_counts"]["person"] == 1
    assert stats["catalogue_version"]


def test_route_database_does_not_store_raw_user_questions(tmp_path):
    database = tmp_path / "orchestration.sqlite3"
    router = AnswerOrchestrator(database)
    private_query = "Who is a secret test phrase SIFO-ROUTE-781?"
    router.route(private_query)
    with sqlite3.connect(database) as connection:
        tables = [
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        ]
        assert "answer_route_events" in tables
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(answer_route_events)")
        }
    assert "query_sha256" in columns
    assert "question" not in columns
    assert "request" not in columns
    assert "SIFO-ROUTE-781" not in database.read_bytes().decode("latin-1")


def test_catalogue_migration_is_idempotent(tmp_path):
    database = tmp_path / "orchestration.sqlite3"
    first = AnswerOrchestrator(database)
    first.route("Why is the Linux kernel important?")
    second = AnswerOrchestrator(database)
    stats = second.stats()
    assert stats["routes_recorded"] == 1
    assert stats["intent_counts"]["cause"] == 1
    assert stats["schema_version"] == 3


def test_answer_schema_migrates_legacy_route_table(tmp_path):
    database = tmp_path / "orchestration.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("""
            CREATE TABLE answer_route_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query_sha256 TEXT NOT NULL,
                intent TEXT NOT NULL,
                base_intent TEXT,
                confidence REAL NOT NULL,
                variation_json TEXT NOT NULL,
                language TEXT NOT NULL,
                follow_up INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
    router = AnswerOrchestrator(database)
    result = router.route("Who is Richard Stallman?")
    with sqlite3.connect(database) as connection:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(answer_route_events)")
        }
        catalogue = connection.execute(
            "SELECT catalogue_version FROM answer_route_events WHERE id=?",
            (result["route_id"],),
        ).fetchone()[0]
    assert "catalogue_version" in columns
    assert "scenario_id" in columns
    assert "workflow_json" in columns
    assert catalogue == router.stats()["catalogue_version"]
    assert router.stats()["schema_version"] == 3
    assert router.stats()["scenarios_recorded"] == 1



def test_route_returns_family_workflow_and_virtual_scenario_identity(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    result = router.route("Build a production Python API with tests")
    assert result["intent"] == "programming"
    assert len(result["scenario_id"]) == 20
    assert len(result["workflow_blueprint"]) >= 5
    assert "acceptance criteria" in " ".join(result["workflow_blueprint"])
    assert "Adaptive answer workflow" in result["guidance"]
    assert router.combination_count() >= 1_000_000_000


@pytest.mark.parametrize(
    ("question", "expected_intent", "format_marker"),
    [
        ("Who is Richard Stallman?", "person", "WIKIPRO BIOGRAPHY FORMAT"),
        ("Where is Mount Fuji?", "place", "Geography and setting"),
        ("Why does Linux use a monolithic kernel?", "cause", "Primary causes"),
        ("How do I install SIFO?", "how_to", "Prerequisites"),
        ("Write a Python function to sort a list", "programming", "Requirements or approach"),
        ("Fix this traceback in the Python script", "troubleshooting", "Confirmed facts"),
        ("Compare GNU/Linux and BSD", "comparison", "like-for-like comparison"),
        ("Which option do you recommend?", "recommendation", "decision criteria"),
        ("What is SQL?", "definition", "plain-language definition"),
        ("Summarize the main points", "summary", "Key points"),
        ("Analyze the risks and implications", "analysis", "Evidence and assumptions"),
        ("Calculate 17 percent of 250", "math", "Formula, Substitution, Calculation"),
        ("Translate this paragraph into Indonesian", "translation", "translation itself"),
        ("Write a formal email to the team", "writing", "copy-ready draft"),
        ("Brainstorm a science-fiction story", "creative", "creative artifact"),
        ("Jelaskan sejarah GNU dan Linux", "factual", "descriptive title"),
    ],
)
def test_every_question_family_gets_a_professional_format_contract(
    tmp_path, question, expected_intent, format_marker
):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    result = router.route(question)

    assert result["intent"] == expected_intent
    assert "UNIVERSAL PROFESSIONAL EDITORIAL FORMAT CONTRACT" in result["guidance"]
    assert "FAMILY-SPECIFIC PROFESSIONAL FORMAT" in result["guidance"]
    assert format_marker in result["guidance"]
    assert "Precedence: preserve the user's language" in result["guidance"]
    assert "Never print internal route IDs" in result["guidance"]


def test_route_uses_cached_catalogue_and_combines_audit_write(tmp_path, monkeypatch):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    first = router.route("Who is Richard Stallman?")
    assert router._catalogue_cache is not None
    assert router._variation_cache is not None

    def fail_on_request_time_catalogue_read():
        raise AssertionError("catalogue lookup should stay cached")

    monkeypatch.setattr(router, "_cached_catalogue", lambda: (
        router._catalogue_cache, router._variation_cache
    ))
    second = router.route("Who is Grace Hopper?")
    assert first["format_profile"] == second["format_profile"] == "wikipro"
    with sqlite3.connect(router.db_path) as connection:
        rows = connection.execute(
            "SELECT scenario_id,variation_json,workflow_json FROM answer_route_events ORDER BY id"
        ).fetchall()
    assert len(rows) == 2
    assert all(row[0] and json.loads(row[1]) and json.loads(row[2]) for row in rows)


def test_variation_is_stable_for_identical_question_and_catalogue(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    first = router.route("Who is Richard Stallman?")
    second = router.route("Who is Richard Stallman?")
    assert first["variation"] == second["variation"]
    assert first["scenario_id"] == second["scenario_id"]
    assert first["guidance"] == second["guidance"]


def test_route_catalogue_cache_preserves_complete_audit_rows(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    first = router.route("Who is Richard Stallman?")
    assert router._catalogue_cache is not None
    assert router._variation_cache is not None
    second = router.route("Who is Grace Hopper?")
    assert first["format_profile"] == second["format_profile"] == "wikipro"
    with sqlite3.connect(router.db_path) as connection:
        rows = connection.execute(
            "SELECT scenario_id,variation_json,workflow_json FROM answer_route_events ORDER BY id"
        ).fetchall()
    assert len(rows) == 2
    assert all(row[0] and json.loads(row[1]) and json.loads(row[2]) for row in rows)


def test_route_variations_are_repeatable_for_same_question(tmp_path):
    router = AnswerOrchestrator(tmp_path / "orchestration.sqlite3")
    first = router.route("Who is Richard Stallman?")
    second = router.route("Who is Richard Stallman?")
    assert first["variation"] == second["variation"]
    assert first["scenario_id"] == second["scenario_id"]
    assert first["guidance"] == second["guidance"]

@pytest.mark.parametrize(
    "question",
    [
        "Write an article about Vulkan compute",
        "Create an article about Vulkan compute",
        "Buat artikel tentang arsitektur Vulkan",
        "Draft a biography about Ada Lovelace",
    ],
)
def test_explicit_article_requests_always_select_wikipro_even_when_router_uses_writing_intent(
    tmp_path, question
):
    router = AnswerOrchestrator(tmp_path / "explicit-wikipro.sqlite3")
    result = router.route(question)
    assert result["format_profile"] == "wikipro"
    assert "two-column Markdown table of contents" in result["guidance"]
    assert "Sources and limitations" in result["guidance"]
    if result["intent"] == "person":
        assert "WIKIPRO BIOGRAPHY FORMAT" in result["guidance"]
        assert "two-column Markdown facts table" in result["guidance"]
        assert "Background and early life" in result["guidance"]
        assert "Major work and contributions" in result["guidance"]
        assert "Influence and legacy" in result["guidance"]
    else:
        assert "WIKIPRO ARTICLE FORMAT" in result["guidance"]
        assert "two-column Markdown overview/facts table" in result["guidance"]



@pytest.mark.parametrize(
    "question",
    [
        "Tell me about the history of Vulkan compute",
        "Describe the Vulkan memory model in detail",
        "Explain how a Vulkan compute pipeline works",
    ],
)
def test_factual_reference_article_requests_always_select_wikipro(tmp_path, question):
    router = AnswerOrchestrator(tmp_path / "factual-articles.sqlite3")
    result = router.route(question)
    assert result["format_profile"] == "wikipro"
    assert "WIKIPRO ARTICLE FORMAT" in result["guidance"]


def test_brief_explicit_article_request_keeps_complete_wikipro_contract(tmp_path):
    router = AnswerOrchestrator(tmp_path / "brief-article.sqlite3")
    result = router.route("Write a brief article about Vulkan compute")
    assert result["format_profile"] == "wikipro"
    assert "There is no brief/compact exception" in result["guidance"]
    assert "Sources and limitations" in result["guidance"]
