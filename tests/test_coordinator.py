from __future__ import annotations

import sqlite3
from typing import Any

import pytest

from sifo.orchestration.answering import AnswerOrchestrator
from sifo.orchestration.coordinator import (
    SIFOCoordinator,
    _safe_search_query,
    _evidence_metrics,
    _web_policy,
    verify_answer_references,
)


def _source(
    title: str,
    content: str,
    *,
    trust: str = "reviewed",
    url: str = "https://en.wikipedia.org/wiki/example",
) -> dict[str, Any]:
    return {
        "id": 1,
        "source_type": "wikipedia",
        "source_id": url,
        "title": title,
        "content": content,
        "trust": trust,
        "created_at": "2026-12-29 00:00:00",
        "metadata": {"source_url": url, "domain": "en.wikipedia.org"},
    }


def _stack(tmp_path):
    database = tmp_path / "orchestration.sqlite3"
    router = AnswerOrchestrator(database)
    return router, SIFOCoordinator(database, router)


def test_local_references_prevent_unnecessary_web_search(tmp_path):
    router, manager = _stack(tmp_path)
    calls = []
    local = _source(
        "Linus Torvalds",
        "Linus Torvalds is a Finnish-American software engineer known for creating the Linux kernel.",
    )
    result = manager.coordinate(
        "Who is Linus Torvalds?",
        memory_search=lambda query, **kwargs: [local],
        web_search=lambda query, kind, intent: calls.append((query, kind, intent)) or [],
    )
    assert result["metadata"]["decision"] == "local_only"
    assert result["metadata"]["scenario_id"] == result["route"]["scenario_id"]
    assert result["metadata"]["answer_contract"]["scenario_id"] == result["route"]["scenario_id"]
    assert result["metadata"]["plan_steps"][0]["scenario_id"] == result["route"]["scenario_id"]
    assert result["metadata"]["plan_steps"][0]["workflow_stage_count"] == len(result["route"]["workflow_blueprint"])
    assert result["metadata"]["web_search_planned"] is False
    assert result["metadata"]["evidence_status"] == "local_references_available"
    assert [step["step"] for step in result["metadata"]["plan_steps"]] == [
        "question_routing", "local_memory_retrieval", "evidence_assessment",
        "web_search", "bounded_page_extraction", "evidence_assembly",
        "answer_quality_gate", "native_inference",
    ]
    assert result["metadata"]["plan_steps"][-2]["status"] == "instruction_attached"
    assert result["sources"][0]["title"] == "Linus Torvalds"
    assert calls == []
    assert manager.stats()["runs_recorded"] == 1


def test_missing_person_evidence_triggers_one_bounded_web_search(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []

    def search(query, kind, intent):
        calls.append((query, kind, intent))
        return {
            "provider": "test search provider",
            "results": [{
                "title": "Richard Stallman",
                "url": "https://www.gnu.org/people/rms/",
                "domain": "gnu.org",
                "snippet": "Richard Stallman founded the GNU Project and the Free Software Foundation.",
                "date": "",
            }],
        }

    result = manager.coordinate(
        "Who is Richard Stallman?",
        memory_search=lambda query, **kwargs: [],
        web_search=search,
    )
    assert len(calls) == 1
    assert calls[0][1:] == ("web", "person")
    assert result["metadata"]["web_search_attempted"] is True
    assert result["metadata"]["web_source_count"] == 1
    assert result["metadata"]["decision"] == "web_fallback"
    assert result["metadata"]["evidence_status"] == "web_snippets_available"
    assert result["web_sources"][0]["metadata"]["evidence_level"] == "search_result_snippet"
    assert "not a full-page verification" in result["guidance"]


def test_person_search_query_removes_question_wrapper_and_keeps_subject(tmp_path):
    query = _safe_search_query(
        "Who is Charice Papengco?",
        follow_up=False,
        history=[],
        intent="person",
    )
    assert query == "Charice Papengco"


def test_person_evidence_matching_tolerates_a_minor_surname_typo():
    source = _source(
        "Jake Zyrus",
        "Jake Zyrus, formerly known professionally as Charice Pempengco, is a Filipino singer.",
        trust="unverified",
    )
    metrics = _evidence_metrics(
        "Who is Charice Papengco?", [source], typo_tolerant=True
    )
    assert metrics["coverage"] == 1.0
    assert metrics["matched_terms"] == 2


def test_coordinator_resolves_misspelled_public_person_name_from_retrieved_reference(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []

    def search(query, kind, intent):
        calls.append((query, kind, intent))
        return {
            "provider": "test Wikipedia search",
            "results": [{
                "title": "Jake Zyrus",
                "url": "https://en.wikipedia.org/wiki/Jake_Zyrus",
                "domain": "en.wikipedia.org",
                "source": "English Wikipedia",
                "snippet": (
                    "Jake Zyrus, formerly known professionally as Charice Pempengco, "
                    "is a Filipino singer and television personality."
                ),
            }],
        }

    result = manager.coordinate(
        "Who is Charice Papengco?",
        memory_search=lambda query, **kwargs: [],
        web_search=search,
        page_fetch=lambda url: {
            "title": "Jake Zyrus",
            "url": url,
            "domain": "en.wikipedia.org",
            "content": (
                "Jake Zyrus, formerly known professionally as Charice Pempengco, "
                "is a Filipino singer and television personality. He gained international "
                "recognition after performances on The Ellen DeGeneres Show and The Oprah "
                "Winfrey Show. He later appeared in the television series Glee as Sunshine "
                "Corazon and served as a judge on The X Factor Philippines."
            ),
            "retrieved_at": "2026-12-29T00:00:00+00:00",
        },
    )

    assert calls == [("Charice Papengco", "web", "person")]
    assert result["metadata"]["evidence_status"] == "web_page_extracts_available"
    assert result["sources"][0]["title"] == "Jake Zyrus"
    assert result["metadata"]["answer_contract"]["request_mode"] == "evidence_guided_biography"
    assert "do not answer with" in result["guidance"].casefold()


def test_person_search_retries_with_given_name_when_full_name_search_is_weak(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []

    def search(query, kind, intent):
        calls.append((query, kind, intent))
        if query == "Charice Papengco":
            return {
                "provider": "test search",
                "results": [{
                    "title": "Charice music",
                    "url": "https://example.org/charice-music",
                    "domain": "example.org",
                    "snippet": "Charice is a singer who performed internationally.",
                }],
            }
        return {
            "provider": "test Wikipedia fallback",
            "results": [{
                "title": "Jake Zyrus",
                "url": "https://en.wikipedia.org/wiki/Jake_Zyrus",
                "domain": "en.wikipedia.org",
                "source": "English Wikipedia",
                "snippet": (
                    "Jake Zyrus, formerly known professionally as Charice Pempengco, "
                    "is a Filipino singer and television personality."
                ),
            }],
        }

    result = manager.coordinate(
        "Who is Charice Papengco?",
        memory_search=lambda query, **kwargs: [],
        web_search=search,
        page_fetch=lambda url: {
            "title": "Jake Zyrus",
            "url": url,
            "domain": "en.wikipedia.org",
            "content": (
                "Jake Zyrus, formerly known professionally as Charice Pempengco, is a Filipino "
                "singer and television personality. He gained international recognition after "
                "performances on The Ellen DeGeneres Show and The Oprah Winfrey Show."
            ),
        },
    )

    assert calls == [
        ("Charice Papengco", "web", "person"),
        ("Charice", "web", "person"),
    ]
    assert result["metadata"]["person_fallback_attempted"] is True
    assert result["metadata"]["person_fallback_query"] == "Charice"
    assert result["web_sources"][0]["title"] == "Jake Zyrus"


def test_current_information_searches_even_when_local_memory_has_sources(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []
    local = _source("Company overview", "This company was founded several years ago.")
    result = manager.coordinate(
        "Who is the current CEO of this company today?",
        memory_search=lambda query, **kwargs: [local],
        web_search=lambda query, kind, intent: calls.append((query, kind, intent)) or [],
    )
    assert calls
    assert result["metadata"]["web_search_planned"] is True
    assert result["metadata"]["decision_reason"] == "current_information_requires_fresh_sources"


def test_short_conversational_question_does_not_trigger_public_search(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []
    result = manager.coordinate(
        "hello",
        memory_search=lambda query, **kwargs: [],
        web_search=lambda query, kind, intent: calls.append(query) or [],
    )
    assert result["route"]["intent"] == "factual"
    assert result["metadata"]["web_search_planned"] is False
    assert result["metadata"]["decision_reason"] == "short_or_conversational_query_stays_local"
    assert calls == []


def test_assistant_identity_and_private_location_questions_stay_local(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []
    for question, expected in [
        ("Who are you?", "assistant_identity_or_private_location_stays_local"),
        ("What can you do?", "assistant_identity_or_private_location_stays_local"),
        ("Where am I?", "assistant_identity_or_private_location_stays_local"),
    ]:
        result = manager.coordinate(
            question,
            memory_search=lambda query, **kwargs: [],
            web_search=lambda query, kind, intent: calls.append(query) or [],
        )
        assert result["metadata"]["web_search_planned"] is False
        assert result["metadata"]["decision_reason"] == expected
    assert calls == []


def test_personal_knowledge_question_stays_local_even_without_exact_match(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []
    result = manager.coordinate(
        "What is my favorite drink?",
        memory_search=lambda query, **kwargs: [],
        web_search=lambda query, kind, intent: calls.append(query) or [],
    )
    assert result["metadata"]["web_search_planned"] is False
    assert result["metadata"]["decision_reason"] == "personal_context_stays_local"
    assert calls == []


def test_programming_and_diagnostics_are_not_sent_to_web_by_default(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []
    result = manager.coordinate(
        "Fix this Python traceback in the local project",
        memory_search=lambda query, **kwargs: [],
        web_search=lambda query, kind, intent: calls.append(query) or [],
    )
    assert result["route"]["intent"] in {"troubleshooting", "programming"}
    assert result["metadata"]["web_search_planned"] is False
    assert result["metadata"]["decision_reason"] == "code_and_diagnostics_stay_local_unless_freshness_is_requested"
    assert calls == []


def test_explicit_code_documentation_request_can_use_sanitised_web_lookup(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []
    result = manager.coordinate(
        "Find the latest Python API documentation for pathlib",
        memory_search=lambda query, **kwargs: [],
        web_search=lambda query, kind, intent: calls.append(query) or [],
    )
    assert result["metadata"]["web_search_attempted"] is True
    assert calls and "pathlib" in calls[0]


def test_sensitive_request_is_not_sent_to_external_search(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []
    result = manager.coordinate(
        "What should I do with my password reset token?",
        memory_search=lambda query, **kwargs: [],
        web_search=lambda query, kind, intent: calls.append(query) or [],
    )
    assert result["metadata"]["web_search_planned"] is False
    assert result["metadata"]["decision_reason"] == "sensitive_content_not_sent_to_web"
    assert calls == []


def test_web_search_can_be_disabled_without_disabling_local_retrieval(tmp_path):
    _router, manager = _stack(tmp_path)
    memory_calls = []
    web_calls = []
    result = manager.coordinate(
        "Who is Ada Lovelace?",
        allow_web_search=False,
        memory_search=lambda query, **kwargs: memory_calls.append(query) or [],
        web_search=lambda query, kind, intent: web_calls.append(query) or [],
    )
    assert memory_calls
    assert web_calls == []
    assert result["metadata"]["decision_reason"] == "web_search_disabled_by_user"


def test_disabling_saved_memory_does_not_call_local_memory(tmp_path):
    _router, manager = _stack(tmp_path)
    memory_calls = []
    result = manager.coordinate(
        "Who is Ada Lovelace?",
        memory_enabled=False,
        memory_search=lambda query, **kwargs: memory_calls.append(query) or [],
        web_search=lambda query, kind, intent: [],
    )
    assert memory_calls == []
    assert result["metadata"]["local_source_count"] == 0


def test_follow_up_search_resolves_simple_entity_and_sanitises_private_payload():
    history = [
        {"role": "user", "content": "Who is Linus Torvalds?"},
        {"role": "assistant", "content": "He created the Linux kernel."},
    ]
    assert "Linus Torvalds" in _safe_search_query(
        "What did he create?", follow_up=True, history=history
    )
    unsafe_history = [
        {"role": "user", "content": "Who is Linus Torvalds? password=secret-value"},
    ]
    result = _safe_search_query("What did he create?", follow_up=True, history=unsafe_history)
    assert "secret-value" not in result


def test_low_coverage_web_snippets_trigger_at_most_two_bounded_page_reads(tmp_path):
    _router, manager = _stack(tmp_path)
    page_calls = []

    def search(query, kind, intent):
        return {
            "provider": "test",
            "results": [{
                "title": "Ada Lovelace",
                "url": "https://example.org/ada",
                "domain": "example.org",
                "snippet": "Ada Lovelace was a mathematician.",
            }],
        }

    def read_page(url):
        page_calls.append(url)
        return {
            "title": "Ada Lovelace — biography",
            "url": url,
            "domain": "example.org",
            "content": (
                "Ada Lovelace was an English mathematician and writer. "
                "She worked on Charles Babbage's Analytical Engine and wrote "
                "notes describing a method for calculating Bernoulli numbers."
            ),
            "retrieved_at": "2026-12-29T00:00:00+00:00",
        }

    result = manager.coordinate(
        "Who is Ada Lovelace?",
        memory_search=lambda query, **kwargs: [],
        web_search=search,
        page_fetch=read_page,
    )
    assert page_calls == ["https://example.org/ada"]
    assert result["metadata"]["page_read_count"] == 1
    assert result["metadata"]["evidence_status"] == "web_page_extracts_available"
    assert result["metadata"]["plan_steps"][4]["status"] == "completed"
    assert result["web_sources"][0]["metadata"]["evidence_level"] == "bounded_page_extract"
    assert "bounded text extraction" in result["guidance"]
    assert manager.stats()["web_pages_read"] == 1


def test_web_page_reader_is_skipped_when_snippets_have_sufficient_coverage(tmp_path):
    _router, manager = _stack(tmp_path)
    page_calls = []
    result = manager.coordinate(
        "Who is Linus Torvalds?",
        memory_search=lambda query, **kwargs: [],
        web_search=lambda query, kind, intent: {
            "provider": "test",
            "results": [
                {
                    "title": "Linus Torvalds",
                    "url": "https://example.org/linus",
                    "domain": "example.org",
                    "snippet": "Linus Torvalds is a Finnish-American software engineer who created the Linux kernel.",
                },
                {
                    "title": "Linux Kernel",
                    "url": "https://example.org/linux",
                    "domain": "example.net",
                    "snippet": "Linus Torvalds created and maintains the Linux kernel.",
                },
            ],
        },
        page_fetch=lambda url: page_calls.append(url) or {},
    )
    assert len(result["web_sources"]) == 2
    assert result["metadata"]["page_read_count"] == 0
    assert page_calls == []


def test_coordinator_migrates_previous_run_table_without_page_count(tmp_path):
    database = tmp_path / "orchestration.sqlite3"
    router = AnswerOrchestrator(database)
    with sqlite3.connect(database) as connection:
        connection.execute("""
            CREATE TABLE answer_coordinator_runs (
                route_id INTEGER PRIMARY KEY,
                query_sha256 TEXT NOT NULL,
                intent TEXT NOT NULL,
                decision TEXT NOT NULL,
                decision_reason TEXT NOT NULL,
                local_enabled INTEGER NOT NULL,
                local_source_count INTEGER NOT NULL,
                local_coverage REAL NOT NULL,
                web_allowed INTEGER NOT NULL,
                web_planned INTEGER NOT NULL,
                web_attempted INTEGER NOT NULL,
                web_source_count INTEGER NOT NULL,
                combined_coverage REAL NOT NULL,
                evidence_status TEXT NOT NULL,
                search_kind TEXT NOT NULL,
                error_class TEXT NOT NULL DEFAULT '',
                latency_ms INTEGER NOT NULL,
                policy_version TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(route_id) REFERENCES answer_route_events(id) ON DELETE CASCADE
            )
        """)
    manager = SIFOCoordinator(database, router)
    with sqlite3.connect(database) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(answer_coordinator_runs)")}
    assert "page_read_count" in columns
    assert "plan_json" in columns
    assert manager.stats()["runs_recorded"] == 0


def test_coordinator_audit_stores_plan_and_hash_not_question_text(tmp_path):
    database = tmp_path / "orchestration.sqlite3"
    _router, manager = _stack(tmp_path)
    private_question = "Who is a private marker SIFO-COORDINATOR-9217?"
    result = manager.coordinate(private_question)
    route_id = result["metadata"]["route_id"]
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT query_sha256,plan_json FROM answer_coordinator_runs WHERE route_id=?",
            (route_id,),
        ).fetchone()
    assert row is not None
    assert len(row[0]) == 64
    assert "SIFO-COORDINATOR-9217" not in row[1]
    assert "question_routing" in row[1]
    assert "SIFO-COORDINATOR-9217" not in database.read_bytes().decode("latin-1")


def test_feedback_is_explicit_deduplicated_and_aggregated(tmp_path):
    _router, manager = _stack(tmp_path)
    first = manager.coordinate("Who is Ada Lovelace?")
    route_id = first["metadata"]["route_id"]
    recorded = manager.record_feedback(route_id, "helpful", "accuracy")
    duplicate = manager.record_feedback(route_id, "needs_work", "sources")
    assert recorded["recorded"] is True
    assert duplicate["recorded"] is False
    stats = manager.stats()
    assert stats["feedback"] == {"total": 1, "helpful": 1, "needs_work": 0}
    assert stats["feedback_by_tag"] == {"accuracy": 1}
    assert stats["by_intent"]["person"]["helpful_rate"] == 1.0


def test_feedback_rejects_unknown_route_and_unbounded_free_text(tmp_path):
    _router, manager = _stack(tmp_path)
    with pytest.raises(LookupError):
        manager.record_feedback(999, "helpful")
    result = manager.coordinate("Who is Grace Hopper?")
    with pytest.raises(ValueError):
        manager.record_feedback(result["metadata"]["route_id"], "excellent", "other")
    with pytest.raises(ValueError):
        manager.record_feedback(result["metadata"]["route_id"], "helpful", "private comment")


def test_local_and_web_sources_are_deduplicated_and_bounded(tmp_path):
    _router, manager = _stack(tmp_path)
    local = _source("Linus Torvalds", "Linus Torvalds created Linux.", url="https://example.org/linus")
    results = [
        {"title": "same", "url": "https://example.org/linus", "snippet": "Duplicate source."},
        *[
            {"title": f"Result {i}", "url": f"https://source{i}.example/item", "snippet": "Linus Torvalds Linux kernel"}
            for i in range(12)
        ],
    ]
    result = manager.coordinate(
        "Who is Linus Torvalds today?",
        memory_search=lambda query, **kwargs: [local],
        web_search=lambda query, kind, intent: {"provider": "test", "results": results},
    )
    assert len(result["web_sources"]) <= 6
    assert len(result["sources"]) <= 9
    urls = [item["metadata"].get("source_url") or item["source_id"] for item in result["sources"]]
    assert len(urls) == len(set(urls))

 

@pytest.mark.parametrize(
    "secret",
    [
        "sk-1234567890abcdefghijklmnop",
        "ghp_1234567890abcdefghijklmnopqrstuv",
        "AKIA1234567890ABCDEF",
        "Bearer abcdefghijklmnopqrstuvwxyz012345",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signaturevalue123",
    ],
)
def test_public_search_query_does_not_expand_secret_bearing_history(secret):
    history = [{"role": "user", "content": f"Who is Linus Torvalds? {secret}"}]
    result = _safe_search_query(
        "What is the latest version?", follow_up=True, history=history
    )
    assert secret not in result
    assert "Linus Torvalds" not in result


def test_direct_secret_material_is_not_sent_to_public_search():
    question = "Find current information for this token sk-1234567890abcdefghijklmnop"
    planned, reason, _kind = _web_policy(
        question, "factual", {"source_count": 0, "score": 0.0},
        allow_web_search=True,
    )
    assert planned is False
    assert reason == "sensitive_content_not_sent_to_web"


def test_wikipedia_revision_timestamp_is_not_counted_as_publication_date(tmp_path):
    _router, manager = _stack(tmp_path)
    result = manager.coordinate(
        "Who is Ada Lovelace today?",
        memory_search=lambda query, **kwargs: [],
        web_search=lambda query, kind, intent: {
            "provider": "Wikipedia API",
            "results": [{
                "title": "Ada Lovelace",
                "url": "https://en.wikipedia.org/wiki/Ada_Lovelace",
                "domain": "en.wikipedia.org",
                "source": "Wikipedia",
                "snippet": "Ada Lovelace was an English mathematician and writer.",
                "date": "2025-10-01T12:00:00Z",
            }],
        },
    )
    source = result["web_sources"][0]
    assert source["metadata"]["date_type"] == "last_revision"
    assert source["metadata"]["source_date"] == "2025-10-01T12:00:00Z"
    assert source["metadata"]["published_at"] == ""
    assert result["metadata"]["answer_contract"]["dated_source_count"] == 0
    assert result["metadata"]["answer_contract"]["temporal_status"] == "no_publication_dates_in_retrieved_sources"


def test_answer_contract_exposes_date_and_corroboration_gaps(tmp_path):
    _router, manager = _stack(tmp_path)
    result = manager.coordinate(
        "Who is the current CEO of Example Corp today?",
        memory_search=lambda query, **kwargs: [],
        web_search=lambda query, kind, intent: {
            "provider": "test",
            "results": [{
                "title": "Example Corp",
                "url": "https://example.org/company",
                "domain": "example.org",
                "snippet": "Example Corp is a company.",
            }],
        },
    )
    contract = result["metadata"]["answer_contract"]
    assert contract["request_mode"] == "time_sensitive_research"
    assert contract["routing_confidence_is_factual_probability"] is False
    assert contract["temporal_status"] == "no_publication_dates_in_retrieved_sources"
    assert contract["distinct_domain_count"] == 1
    assert result["metadata"]["plan_steps"][-2]["step"] == "answer_quality_gate"
    assert result["metadata"]["plan_steps"][-1]["step"] == "native_inference"
    assert "no_publication_dates" in result["guidance"]


def test_variation_feedback_is_aggregated_without_automatic_policy_changes(tmp_path):
    _router, manager = _stack(tmp_path)
    route_ids = []
    for index in range(6):
        result = manager.coordinate(f"Explain Linux kernel architecture example {index}")
        route_ids.append(result["metadata"]["route_id"])
    for route_id in route_ids[:4]:
        manager.record_feedback(route_id, "needs_work", "clarity")
    for route_id in route_ids[4:]:
        manager.record_feedback(route_id, "helpful", "clarity")
    stats = manager.stats()
    assert stats["variation_effectiveness"]
    assert stats["learning_policy"]["automatic_strategy_changes"] is False
    assert stats["learning_policy"]["promotion_requires_held_out_evaluation"] is True



def test_typo_corrected_local_entity_is_sufficient_and_skips_web(tmp_path):
    _router, manager = _stack(tmp_path)
    calls = []
    local = _source(
        "Linus Torvalds",
        "Linus Torvalds is a Finnish-American software engineer who created the Linux kernel.",
    )
    result = manager.coordinate(
        "who is linux torlvald?",
        memory_search=lambda query, **kwargs: [local],
        web_search=lambda query, kind, intent: calls.append(query) or [],
    )
    assert result["metadata"]["decision"] == "local_only"
    assert result["metadata"]["web_search_attempted"] is False
    assert result["sources"][0]["title"] == "Linus Torvalds"
    assert calls == []



def test_answer_reference_verifier_accepts_only_existing_source_ids_and_links():
    sources = [
        {"title": "Example", "metadata": {"source_url": "https://example.org/article/"}},
        {"title": "Another", "metadata": {"source_url": "https://docs.example.net/guide"}},
    ]
    result = verify_answer_references(
        "The first source [S1] and second [Source 2]. [Example](https://example.org/article)",
        sources,
    )
    assert result["status"] == "passed"
    assert result["citation_count"] == 2
    assert result["checks"]["source_ids_exist"] is True
    assert result["checks"]["markdown_links_match_evidence"] is True


def test_answer_reference_verifier_flags_unknown_ids_and_unmatched_links():
    result = verify_answer_references(
        "Claim [S3]. [Unverified](https://attacker.example/fake-source)",
        [{"title": "Known", "metadata": {"source_url": "https://known.example/page"}}],
    )
    assert result["status"] == "review_required"
    assert result["invalid_source_ids"] == [3]
    assert result["unmatched_markdown_urls"] == ["https://attacker.example/fake-source"]
    assert "answer_contains_unknown_source_ids" in result["warnings"]
    assert "answer_contains_markdown_links_not_found_in_evidence" in result["warnings"]


def test_answer_reference_verifier_is_explicit_about_empty_and_incomplete_answers():
    empty_evidence = verify_answer_references("A general explanation.", [])
    assert empty_evidence["status"] == "not_applicable"
    no_references = verify_answer_references("A sourced question answered without citations.", [{"title": "Known"}])
    assert no_references["status"] == "no_references"
    assert no_references["checks"]["has_references"] is False
    incomplete = verify_answer_references(
        "Partial [S1]", [{"title": "Known"}], complete=False
    )
    assert incomplete["status"] == "incomplete"
    assert incomplete["checks"]["answer_complete"] is False
    assert "does not establish" in incomplete["limitations"]
