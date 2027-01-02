"""SQLite-backed answer orchestration for SIFO Native Chat.

Git versions the strategy catalogue and response design. SQLite stores the
installed catalogue, route decisions, variation choices, and lightweight
telemetry. It does not store user prompt text or generate database-sized
collections of prewritten answers.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA_VERSION = 3
_MAX_ROUTE_EVENTS = 10_000
CATALOGUE_VERSION = "2026.12.29"
_MAX_QUESTION_CHARS = 5_000
_MAX_HISTORY_ITEMS = 12
_WIKIPRO_ARTICLE_INTENTS = frozenset({
    "person", "place", "cause", "troubleshooting", "how_to",
    "comparison", "recommendation", "definition", "summary", "analysis", "factual",
})

# Each family defines what a good answer should accomplish. The response
# blueprint is guidance for the model, not a rigid string substitution.
_INTENTS: tuple[dict[str, Any], ...] = (
    {
        "intent": "person",
        "label": "Person / biography",
        "priority": 90,
        "patterns": (
            r"\bwho\s+(?:is|was|are|were|created|invented|founded|developed|designed|wrote)\b",
            r"\bsiapa\b",
            r"\bsiapa\s+(?:yang\s+)?(?:membuat|menciptakan|mendirikan|mengembangkan)\b",
            r"\bbiograph(?:y|ical)\b",
            r"\btell\s+me\s+about\s+(?:the\s+)?(?:person|founder|creator)\b",
            r"\bsiapa\s+itu\b",
            r"\briwayat\s+hidup\b",
        ),
        "blueprint": (
            "Identify the person and canonical name first. Explain their role, "
            "background, notable work, timeline or contributions where relevant. "
            "Distinguish similarly named people. Do not invent dates, affiliations, "
            "quotes, or achievements; use available source references."
        ),
        "structures": ("profile", "biography", "timeline", "contributions", "quick-profile"),
    },
    {
        "intent": "place",
        "label": "Place / location",
        "priority": 88,
        "patterns": (
            r"\bwhere\s+(?:is|are|was|were)\b",
            r"\bwhere\s+can\s+i\s+find\b",
            r"\bdi\s+mana\b",
            r"\blokasi\b",
            r"\balamat\b",
            r"\bhow\s+do\s+i\s+get\s+to\b",
            r"\bcara\s+ke\b",
        ),
        "blueprint": (
            "Identify the place and its geographic context. Give country, region, "
            "and city when known; explain what it is known for and relevant access "
            "or orientation details. For current business, opening-hour, route, or "
            "safety claims, require current evidence and never fabricate an address."
        ),
        "structures": ("location-overview", "geographic-context", "visitor-guide", "orientation", "quick-facts"),
    },
    {
        "intent": "cause",
        "label": "Why / cause and explanation",
        "priority": 86,
        "patterns": (
            r"\bwhy\b",
            r"\bwhy\s+does\b",
            r"\bwhat\s+(?:caused|is\s+the\s+reason)\b",
            r"\bkenapa\b",
            r"\bmengapa\b",
            r"\bpenyebab\b",
            r"\balasan\s+sebab\b",
        ),
        "blueprint": (
            "Answer the causal question directly. Separate primary causes from "
            "contributing factors, explain the mechanism or chain of events, and "
            "distinguish established evidence from plausible interpretation. Avoid "
            "false certainty and simplistic single-cause explanations."
        ),
        "structures": ("direct-cause", "cause-chain", "factor-analysis", "mechanism", "cause-and-effect"),
    },
    {
        "intent": "programming",
        "label": "Programming / software engineering",
        "priority": 98,
        "patterns": (
            r"\b(program|programming|code|coding|script|function|class|module|api|regex|compiler|algorithm)\b",
            r"\bsql\s+(?:query|statement|script|schema)\b",
            r"\b(write|implement|refactor|debug|optimi[sz]e)\b.*\b(code|function|class|script|api)\b",
            r"\b(python|javascript|typescript|rust|java|c\+\+|bash)\s+(?:code|script|program|function|class|error|traceback|package|library)\b",
            r"\b(?:code|script|program|function|class|error|traceback|package|library)\s+(?:in|with|using)\s+(?:python|javascript|typescript|rust|java|c\+\+|bash)\b",
            r"\b(program|pemrograman|kode|coding|skrip|fungsi|kelas|modul|debugging)\b",
            r"\b(stack\s*trace|traceback|segmentation\s+fault|syntax\s+error)\b",
        ),
        "blueprint": (
            "Treat this as a software-engineering task. Clarify requirements only "
            "when essential; otherwise state assumptions. Explain the approach, "
            "provide correct and runnable code when requested, include dependencies "
            "and invocation, handle errors and edge cases, and add focused tests. "
            "Never claim code was executed unless execution evidence is available."
        ),
        "structures": ("solution-first", "implementation-walkthrough", "api-contract", "code-review", "test-driven", "architecture"),
    },
    {
        "intent": "troubleshooting",
        "label": "Troubleshooting / diagnosis",
        "priority": 104,
        "patterns": (
            r"\b(error|exception|failed|failure|crash|broken|does\s+not\s+work|not\s+working|hangs|stuck|regression|traceback|stack\s*trace)\b",
            r"\b(fix|resolve|diagnose|troubleshoot)\b",
            r"\b(gagal|error|rusak|macet|tidak\s+berjalan|tidak\s+bisa|perbaiki|atasi)\b",
        ),
        "blueprint": (
            "Diagnose rather than guess. State the most likely cause only when "
            "supported, separate symptoms from root cause, give safe checks in "
            "order, and offer the smallest reversible fix first. Ask for the "
            "specific log or environment detail only when it materially changes diagnosis."
        ),
        "structures": ("diagnosis-first", "symptom-cause-fix", "checklist", "decision-tree", "minimal-reproduction"),
    },
    {
        "intent": "how_to",
        "label": "How-to / procedure",
        "priority": 84,
        "patterns": (
            r"\bhow\s+(?:do\s+i|to|can\s+i|should\s+i)\b",
            r"\bsteps?\s+to\b",
            r"\bguide\s+to\b",
            r"\bbagaimana\s+(?:cara|melakukan|membuat|menggunakan)\b",
            r"\blangkah\b",
            r"\btutorial\b",
            r"\bcara\s+(?:membuat|menggunakan|memasang|menjalankan)\b",
        ),
        "blueprint": (
            "Give prerequisites first when needed, then a safe ordered procedure. "
            "Make each step actionable, show commands or examples in code blocks, "
            "explain expected results, and include verification plus recovery notes."
        ),
        "structures": ("numbered-procedure", "prerequisite-steps-verify", "quickstart", "checklist", "guided-workflow"),
    },
    {
        "intent": "comparison",
        "label": "Comparison / differences",
        "priority": 89,
        "patterns": (
            r"\b(compare|comparison|difference|differences|versus|vs\.?|pros\s+and\s+cons)\b",
            r"\b(beda|perbedaan|bandingkan|dibandingkan|kelebihan|kekurangan)\b",
        ),
        "blueprint": (
            "Define the options and comparison criteria. Compare like with like, "
            "highlight meaningful trade-offs, note where the comparison depends on "
            "version or context, and end with conditional guidance rather than a "
            "universal winner unless evidence supports one."
        ),
        "structures": ("comparison-table", "criteria-by-criteria", "tradeoff-analysis", "pros-cons", "decision-matrix"),
    },
    {
        "intent": "recommendation",
        "label": "Recommendation / decision support",
        "priority": 83,
        "patterns": (
            r"\b(recommend|recommendation|which\s+(?:one|is\s+best)|best\s+(?:option|choice|tool|way)|suggest)\b",
            r"\b(rekomendasi|sarankan|mana\s+(?:yang|yg)|pilih\s+yang|terbaik)\b",
        ),
        "blueprint": (
            "Identify decision criteria and constraints. Give a justified shortlist "
            "or recommendation, explain who each option suits, surface costs and "
            "trade-offs, and flag information that needs current verification."
        ),
        "structures": ("ranked-shortlist", "fit-by-use-case", "decision-tree", "recommendation-with-tradeoffs", "buying-guide"),
    },
    {
        "intent": "definition",
        "label": "Definition / concept",
        "priority": 80,
        "patterns": (
            r"\bwhat\s+is\b",
            r"\bwhat\s+are\b",
            r"\bdefine\b",
            r"\bapa\s+itu\b",
            r"\bwhat\s+does\s+.+\s+mean\b",
            r"\b(meaning|arti|artinya)\b",
            r"\bpengertian\b",
            r"\bdefinisi\b",
        ),
        "blueprint": (
            "Start with a concise definition in plain language. Then explain how "
            "the concept works, its boundaries, a concrete example, and how it "
            "differs from commonly confused concepts."
        ),
        "structures": ("definition-example", "concept-mechanism-example", "beginner-explainer", "glossary-entry"),
    },
    {
        "intent": "summary",
        "label": "Summary / synthesis",
        "priority": 82,
        "patterns": (
            r"\b(summarize|summary|summarise|in\s+short|key\s+points|tl;dr)\b",
            r"\b(ringkas|rangkum|rangkuman|intisari|poin\s+utama)\b",
        ),
        "blueprint": (
            "Preserve the source's central meaning and important qualifications. "
            "Prioritise key points, remove repetition, do not add unsupported facts, "
            "and match the requested length."
        ),
        "structures": ("executive-summary", "key-points", "layered-summary", "one-paragraph", "outline"),
    },
    {
        "intent": "analysis",
        "label": "Analysis / reasoning",
        "priority": 78,
        "patterns": (
            r"\b(analy[sz]e|analysis|explain\s+in\s+detail|evaluate|assess|implications|tradeoffs)\b",
            r"\b(analisis|evaluasi|dampak|implikasi|telaah|kajian)\b",
        ),
        "blueprint": (
            "Make the reasoning explicit and organised. Separate facts, assumptions, "
            "inferences, and uncertainties; consider alternative explanations or "
            "trade-offs; support conclusions with available evidence."
        ),
        "structures": ("thesis-evidence-implications", "multi-factor-analysis", "argument-map", "scenario-analysis", "prospects-and-risks"),
    },
    {
        "intent": "math",
        "label": "Mathematics / calculation",
        "priority": 91,
        "patterns": (
            r"\b(calculate|solve|equation|formula|percentage|convert\s+\d|how\s+many)\b",
            r"\bcompute\s+(?:\d+(?:[.,]\d+)?|(?:the\s+)?(?:value|sum|product|determinant|integral|derivative|eigenvalue|probability|percentage|mean|median|total|result))\b",
            r"\b(hitung|kalkulasi|persamaan|rumus|berapa\s+hasil|persentase)\b",
            r"[0-9]\s*[+*/=^]\s*[0-9]",
        ),
        "blueprint": (
            "State the result with units where applicable. Show the formula and "
            "substitution for non-trivial calculations, check rounding and assumptions, "
            "and do not add irrelevant exposition."
        ),
        "structures": ("answer-formula-steps", "worked-example", "unit-aware-result", "short-calculation"),
    },
    {
        "intent": "translation",
        "label": "Translation / localisation",
        "priority": 93,
        "patterns": (
            r"\b(translate|translation|locali[sz]e|in\s+(?:english|indonesian|japanese|french|spanish))\b",
            r"\b(terjemahkan|terjemahan|alih\s+bahasa|dalam\s+bahasa)\b",
        ),
        "blueprint": (
            "Preserve meaning, names, formatting, and tone. Do not explain or embellish "
            "unless asked. If wording has multiple valid translations, choose the most "
            "natural one for the stated context."
        ),
        "structures": ("translation-only", "source-and-translation", "localised-version", "terminology-notes"),
    },
    {
        "intent": "writing",
        "label": "Writing / drafting",
        "priority": 85,
        "patterns": (
            r"\b(write|draft|compose|rewrite|polish|proofread|edit\s+this)\b",
            r"\b(tulis|buatkan|susun|revisi|rapikan|perbaiki\s+teks)\b",
            r"\b(email|memo|letter|proposal|report|announcement|caption)\b",
        ),
        "blueprint": (
            "Produce a complete usable draft in the requested format and tone. "
            "Keep claims grounded, use placeholders for unknown essential details, "
            "and do not add commentary inside the draft unless requested."
        ),
        "structures": ("copy-ready-draft", "formal-document", "short-message", "structured-proposal", "editorial-revision"),
    },
    {
        "intent": "creative",
        "label": "Creative / ideation",
        "priority": 75,
        "patterns": (
            r"\b(creative|brainstorm|story|fiction|poem|lyrics|imagine|design\s+a\s+concept)\b",
            r"\b(kreatif|curah\s+ide|cerita|fiksi|puisi|imajinasi|konsep\s+desain)\b",
        ),
        "blueprint": (
            "Honor the creative brief, audience, genre, and constraints. Offer coherent "
            "original material; do not invent factual claims where realism is requested."
        ),
        "structures": ("concept-and-rationale", "story-arc", "options-and-variations", "creative-brief"),
    },
    {
        "intent": "factual",
        "label": "General factual question",
        "priority": 10,
        "patterns": (),
        "blueprint": (
            "Answer the specific question directly, define unfamiliar terms, organise "
            "supporting details by relevance, and disclose uncertainty where needed. "
            "Use available saved references when relevant."
        ),
        "structures": ("direct-answer-context", "facts-and-context", "question-led-explanation", "quick-reference"),
    },
)

_VARIATION_AXES: dict[str, tuple[str, ...]] = {
    "depth": ("brief", "balanced", "detailed", "deep-dive", "expert", "tutorial", "executive"),
    "audience": ("general", "beginner", "student", "professional", "specialist", "developer", "executive"),
    "tone": ("clear-neutral", "analytical", "teacherly", "technical", "empathetic", "cautious", "concise"),
    "structure": ("direct", "profile", "timeline", "causal-chain", "steps", "comparison", "faq", "decision-guide"),
    "examples": ("none", "one-brief", "practical", "worked", "multiple"),
    "evidence": ("source-first", "facts-and-caveats", "compare-evidence", "state-uncertainty", "citation-aware"),
    "opening": ("direct-answer", "key-takeaway", "context-first", "definition-first", "problem-first"),
    "ending": ("takeaway", "next-steps", "limitations", "checklist", "decision-rule"),
    "reasoning_lens": ("chronological", "causal", "mechanistic", "tradeoffs", "evidence-quality", "implementation", "conceptual"),
    "interaction": ("standalone", "anticipate-follow-up", "ask-only-if-needed", "include-verification", "offer-next-action"),
    "language_register": ("natural-user-language", "plain-language", "technical-terms-preserved", "localised-wording", "bilingual-terms-when-needed"),
}

_REASONING_LENSES_BY_INTENT: dict[str, tuple[str, ...]] = {
    "person": ("chronological", "biographical", "career-arc", "contribution-impact", "historical-context", "role-context", "influence"),
    "place": ("geographic-context", "historical-development", "regional-context", "visitor-orientation", "urban-structure", "environmental-context", "cultural-context"),
    "cause": ("causal", "mechanistic", "multi-factor", "timeline-of-events", "systems-level", "evidence-quality", "counterfactual"),
    "programming": ("implementation", "architecture", "algorithmic", "api-contract", "data-flow", "performance", "test-driven"),
    "troubleshooting": ("diagnostic", "root-cause", "minimal-reproduction", "dependency-analysis", "failure-isolation", "reversible-fix", "verification"),
    "how_to": ("stepwise", "prerequisite-driven", "task-oriented", "verification-first", "safety-first", "beginner-guided", "recovery-aware"),
    "comparison": ("tradeoffs", "criteria-based", "use-case-fit", "performance", "cost-and-risk", "compatibility", "long-term-impact"),
    "recommendation": ("decision-fit", "constraint-based", "risk-adjusted", "total-cost", "use-case", "future-proofing", "weighted-criteria"),
    "definition": ("conceptual", "mechanistic", "historical-origin", "category-boundaries", "example-led", "analogy-led", "terminology"),
    "summary": ("key-points", "hierarchical", "chronological", "decision-focused", "evidence-focused", "executive", "audience-focused"),
    "analysis": ("evidence-quality", "causal", "systems-level", "scenario-based", "comparative", "risk-based", "historical"),
    "math": ("worked-calculation", "algebraic", "geometric", "statistical", "unit-analysis", "approximation", "proof-oriented"),
    "translation": ("meaning-preservation", "register-preservation", "terminology", "localisation", "idiomatic", "literal-when-needed", "contextual"),
    "writing": ("audience-and-purpose", "argument-structure", "narrative-flow", "clarity", "persuasion", "formal-register", "editorial"),
    "creative": ("narrative-coherence", "character-driven", "world-building", "genre-convention", "visual-imagery", "emotional-arc", "conceptual"),
    "factual": ("facts-and-context", "chronological", "conceptual", "evidence-quality", "mechanistic", "geographic", "historical"),
}

# Request-time workflow blueprints: compose stages, never materialise a Cartesian product.
_WORKFLOW_BLUEPRINTS: dict[str, tuple[str, ...]] = {
    "person": ("resolve and disambiguate identity", "collect biographical facts and contributions", "organise chronology without inventing dates", "cross-check disputed or current claims", "draft the requested profile", "validate claims and attribution"),
    "place": ("disambiguate place and geographic scope", "separate stable facts from current access details", "retrieve fresh evidence for routes, hours, prices, or safety", "organise geographic and visitor context", "verify addresses and location-specific claims"),
    "cause": ("state the direct explanation", "separate primary causes from contributing factors", "explain mechanism and causal sequence", "consider alternatives and counter-evidence", "distinguish established evidence from interpretation"),
    "programming": ("extract requirements, constraints, and acceptance criteria", "inspect supplied code and errors without assuming execution", "select a compatible design and explain trade-offs", "implement with validation and failure handling", "add focused tests, edge cases, and performance checks", "provide reproducible verification and rollback guidance"),
    "troubleshooting": ("restate symptom and impact", "separate observations from hypotheses", "rank likely causes and identify missing diagnostics", "run safe reversible checks first", "apply the smallest reversible fix", "verify outcome and define rollback or escalation"),
    "how_to": ("confirm goal, prerequisites, and environment", "identify safety, permission, and data-loss risks", "give ordered steps with expected outcomes", "verify consequential steps", "provide recovery guidance"),
    "comparison": ("identify options and comparison assumptions", "select criteria relevant to the use case", "compare equivalent evidence and disclose gaps", "explain trade-offs and dependencies", "give a conditional conclusion"),
    "recommendation": ("extract goals, constraints, and non-negotiables", "define transparent decision criteria", "compare feasible options using current evidence when needed", "surface risks, costs, and dependencies", "make a conditional recommendation"),
    "definition": ("give a precise plain-language definition", "explain core mechanism and boundaries", "show a representative example", "distinguish commonly confused concepts", "state exceptions and limitations"),
    "summary": ("identify source scope and requested length", "extract central claims and support", "preserve material qualifications and disagreements", "remove repetition without adding facts", "check fidelity to the source"),
    "analysis": ("frame question, scope, and decision context", "separate evidence, assumptions, and unknowns", "compare explanations and counter-evidence", "derive implications and causal links", "stress-test conclusions and disclose limits"),
    "math": ("parse quantities, units, and precision", "select and state the formula or method", "show substitutions and intermediate work when useful", "check units, bounds, and arithmetic", "present result with assumptions and rounding"),
    "translation": ("identify languages, audience, and register", "preserve intent, meaning, and nuance", "keep names, numbers, and terminology consistent", "localise idioms without changing facts", "review fluency and terminology"),
    "writing": ("identify audience, purpose, medium, and constraints", "choose an appropriate structure", "draft with coherent progression", "use placeholders for unknown facts", "check tone, completeness, and usability"),
    "creative": ("extract creative brief, genre, audience, and boundaries", "select a coherent concept and structure", "develop original material with internal consistency", "check continuity and brief compliance", "deliver requested creative form"),
    "factual": ("resolve exact question and scope", "classify claims as stable, specialised, personal, or time-sensitive", "retrieve local or external evidence when policy requires", "answer supported parts and mark uncertainty", "check dates, names, quantities, and attribution"),
}

_FOLLOW_UP = re.compile(
    r"\b(?:it|he|she|they|him|her|his|this|that|these|those|there|then|what about|"
    r"tell me more|explain more|and\s+what|dia|mereka|ini|itu|tersebut|"
    r"bagaimana dengan|lalu|lanjutkan|terus|"
    r"why\s+(?:did|does|is|was|were|are)\s+(?:he|she|it|they)|"
    r"how\s+(?:did|does|is|was|were|are)\s+(?:he|she|it|they))\b",
    re.IGNORECASE,
)


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _question_text(value: Any) -> str:
    return _clean(str(value or "").replace("\x00", ""))[:_MAX_QUESTION_CHARS]


def _detect_language(query: str) -> str:
    lowered = query.casefold()
    id_markers = ("apa ", "siapa ", "kenapa ", "mengapa ", "bagaimana ", "tolong ", "jelaskan ", "buatkan ")
    return "Indonesian" if any(marker in lowered for marker in id_markers) else "mirror the user's language"


class AnswerOrchestrator:
    """Classify chat requests and compose professional response blueprints.

    The catalogue and variation axes are shipped as Git-versioned Python source.
    SQLite persists the catalogue version and route audit without storing prompts.
    """

    def __init__(self, db_path: str | Path, *, timeout: float = 10.0) -> None:
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.timeout = max(0.1, float(timeout))
        self._catalogue_cache: dict[str, tuple[str, str, tuple[str, ...]]] | None = None
        self._variation_cache: dict[str, tuple[str, ...]] | None = None
        self._initialize()
        self._combination_space: int | None = None
        if os.name == "posix":
            try:
                self.db_path.chmod(0o600)
            except OSError:
                pass

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=self.timeout)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS answer_orchestration_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS answer_intents (
                    intent TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    priority INTEGER NOT NULL,
                    blueprint TEXT NOT NULL,
                    structures_json TEXT NOT NULL,
                    catalogue_version TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS answer_variation_axes (
                    axis TEXT NOT NULL,
                    value TEXT NOT NULL,
                    ordinal INTEGER NOT NULL,
                    catalogue_version TEXT NOT NULL,
                    PRIMARY KEY(axis, value)
                );
                CREATE TABLE IF NOT EXISTS answer_route_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_sha256 TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    base_intent TEXT,
                    confidence REAL NOT NULL,
                    variation_json TEXT NOT NULL,
                    language TEXT NOT NULL,
                    catalogue_version TEXT NOT NULL DEFAULT 'legacy',
                    scenario_id TEXT NOT NULL DEFAULT '',
                    workflow_json TEXT NOT NULL DEFAULT '[]',
                    follow_up INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(intent) REFERENCES answer_intents(intent)
                );
                CREATE INDEX IF NOT EXISTS idx_answer_routes_intent_created
                    ON answer_route_events(intent, created_at);
            """)
            route_columns = {
                str(row["name"])
                for row in connection.execute("PRAGMA table_info(answer_route_events)")
            }
            if "catalogue_version" not in route_columns:
                connection.execute(
                    "ALTER TABLE answer_route_events "
                    "ADD COLUMN catalogue_version TEXT NOT NULL DEFAULT 'legacy'"
                )
            if "scenario_id" not in route_columns:
                connection.execute(
                    "ALTER TABLE answer_route_events "
                    "ADD COLUMN scenario_id TEXT NOT NULL DEFAULT ''"
                )
            if "workflow_json" not in route_columns:
                connection.execute(
                    "ALTER TABLE answer_route_events "
                    "ADD COLUMN workflow_json TEXT NOT NULL DEFAULT '[]'"
                )
            for item in _INTENTS:
                connection.execute("""
                    INSERT INTO answer_intents(
                        intent,label,priority,blueprint,structures_json,catalogue_version,enabled
                    ) VALUES(?,?,?,?,?,?,1)
                    ON CONFLICT(intent) DO UPDATE SET
                        label=excluded.label, priority=excluded.priority,
                        blueprint=excluded.blueprint, structures_json=excluded.structures_json,
                        catalogue_version=excluded.catalogue_version, enabled=1
                """, (
                    item["intent"], item["label"], item["priority"], item["blueprint"],
                    json.dumps(item["structures"], ensure_ascii=False),
                    CATALOGUE_VERSION,
                ))
            connection.execute(
                "DELETE FROM answer_variation_axes WHERE catalogue_version<>?",
                (CATALOGUE_VERSION,),
            )
            for axis, values in _VARIATION_AXES.items():
                for ordinal, value in enumerate(values):
                    connection.execute("""
                        INSERT INTO answer_variation_axes(axis,value,ordinal,catalogue_version)
                        VALUES(?,?,?,?)
                        ON CONFLICT(axis,value) DO UPDATE SET
                            ordinal=excluded.ordinal,
                            catalogue_version=excluded.catalogue_version
                    """, (axis, value, ordinal, CATALOGUE_VERSION))
            connection.execute("""
                INSERT INTO answer_orchestration_meta(key,value)
                VALUES('schema_version',?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """, (str(SCHEMA_VERSION),))
            connection.execute("""
                INSERT INTO answer_orchestration_meta(key,value)
                VALUES('catalogue_version',?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """, (CATALOGUE_VERSION,))

    @staticmethod
    def _classify(query: str) -> tuple[str, float]:
        normalized = _question_text(query).casefold()
        if not normalized:
            return "factual", 0.05
        scored: list[tuple[int, int, str]] = []
        for item in _INTENTS:
            hits = sum(1 for pattern in item["patterns"] if re.search(pattern, normalized))
            if hits:
                    scored.append((item["priority"] + hits, item["priority"], item["intent"]))
        if not scored:
            return "factual", 0.38
        scored.sort(reverse=True)
        winner = scored[0]
        if len(scored) > 1 and scored[1][0] == winner[0]:
            return winner[2], 0.58
        confidence = min(0.96, 0.62 + 0.08 * (winner[0] - scored[1][0] if len(scored) > 1 else 2))
        return winner[2], confidence

    @staticmethod
    def _history_users(history: Iterable[Mapping[str, Any]]) -> list[str]:
        result: list[str] = []
        for item in history:
            if not isinstance(item, Mapping) or item.get("role") != "user":
                continue
            text = _question_text(item.get("content"))
            if text:
                result.append(text)
        return result[-_MAX_HISTORY_ITEMS:]

    def _cached_catalogue(self) -> tuple[dict[str, tuple[str, str, tuple[str, ...]]], dict[str, tuple[str, ...]]]:
        """Return immutable in-memory catalogue snapshots; SQLite remains the audit store."""
        catalogue = getattr(self, "_catalogue_cache", None)
        axes = getattr(self, "_variation_cache", None)
        if catalogue is None or axes is None:
            with self._connect() as connection:
                rows = connection.execute(
                    "SELECT intent,label,blueprint,structures_json FROM answer_intents WHERE enabled=1"
                ).fetchall()
                axis_rows = connection.execute(
                    "SELECT axis,value FROM answer_variation_axes "
                    "WHERE catalogue_version=? ORDER BY axis,ordinal",
                    (CATALOGUE_VERSION,),
                ).fetchall()
            catalogue = {
                str(row["intent"]): (
                    str(row["label"]), str(row["blueprint"]),
                    tuple(json.loads(row["structures_json"])),
                )
                for row in rows
            }
            mutable_axes: dict[str, list[str]] = {}
            for row in axis_rows:
                mutable_axes.setdefault(str(row["axis"]), []).append(str(row["value"]))
            axes = {key: tuple(values) for key, values in mutable_axes.items()}
            self._catalogue_cache = catalogue
            self._variation_cache = axes
        return catalogue, axes

    @staticmethod
    def _stable_pick(query_hash: str, route_id: int, key: str, values: tuple[str, ...]) -> str:
        if not values:
            return ""
        digest = hashlib.sha256(
            f"{query_hash}:{route_id}:{key}".encode("utf-8")
        ).digest()
        return values[int.from_bytes(digest[:8], "big") % len(values)]

    def _cached_catalogue(self) -> tuple[dict[str, tuple[str, str, tuple[str, ...]]], dict[str, tuple[str, ...]]]:
        """Load immutable catalogue snapshots once; persist only request audit records."""
        if self._catalogue_cache is None or self._variation_cache is None:
            with self._connect() as connection:
                rows = connection.execute(
                    "SELECT intent,label,blueprint,structures_json FROM answer_intents WHERE enabled=1"
                ).fetchall()
                axis_rows = connection.execute(
                    "SELECT axis,value FROM answer_variation_axes "
                    "WHERE catalogue_version=? ORDER BY axis,ordinal",
                    (CATALOGUE_VERSION,),
                ).fetchall()
            self._catalogue_cache = {
                str(row["intent"]): (
                    str(row["label"]), str(row["blueprint"]),
                    tuple(json.loads(row["structures_json"])),
                )
                for row in rows
            }
            grouped: dict[str, list[str]] = {}
            for row in axis_rows:
                grouped.setdefault(str(row["axis"]), []).append(str(row["value"]))
            self._variation_cache = {name: tuple(values) for name, values in grouped.items()}
        return self._catalogue_cache, self._variation_cache

    @staticmethod
    def _stable_pick(query_hash: str, key: str, values: tuple[str, ...]) -> str:
        if not values:
            return ""
        digest = hashlib.sha256(f"{query_hash}:{key}".encode("utf-8")).digest()
        return values[int.from_bytes(digest[:8], "big") % len(values)]

    def combination_count(self) -> int:
        """Return the compositional upper bound without a request-time SQL query."""
        if self._combination_space is None:
            count = len(_INTENTS)
            _, axes = self._cached_catalogue()
            for axis in _VARIATION_AXES:
                count *= max(1, len(axes.get(axis, ())))
            self._combination_space = count
        return self._combination_space

    def route(
        self,
        question: str,
        *,
        history: Iterable[Mapping[str, Any]] = (),
    ) -> dict[str, Any]:
        """Route using cached catalogues and one transactional audit write."""
        query = _question_text(question) or "Please clarify the request."
        previous_users = self._history_users(history)
        if previous_users and previous_users[-1].casefold() == query.casefold():
            previous_users = previous_users[:-1]
        short_follow_up = (
            len(query.split()) <= 3
            and bool(re.match(r"^(?:why|how|kenapa|mengapa|bagaimana)[?!., ]*$", query, re.IGNORECASE))
        )
        follow_up = bool(previous_users and (_FOLLOW_UP.search(query) or short_follow_up))
        base_intent: str | None = None
        if follow_up:
            base_intent, base_confidence = self._classify(previous_users[-1])
            if base_intent != "factual":
                intent, confidence = base_intent, min(0.92, base_confidence)
            else:
                intent, confidence = self._classify(query)
        else:
            intent, confidence = self._classify(query)

        catalogue, axis_values = self._cached_catalogue()
        selected = catalogue.get(intent)
        if selected is None:
            intent = "factual"
            selected = catalogue.get(intent)
        if selected is None:
            raise RuntimeError("answer intent catalogue is unavailable")
        label, blueprint, structures = selected
        query_hash = hashlib.sha256(query.casefold().encode("utf-8")).hexdigest()
        language = _detect_language(query)
        variation: dict[str, str] = {
            axis: self._stable_pick(query_hash, axis + ":" + intent, values)
            for axis, values in axis_values.items() if values
        }
        if structures:
            variation["structure"] = self._stable_pick(query_hash, "structure", structures)
        lowered = query.casefold()
        explicit_brief = any(
            word in lowered for word in ("brief", "short", "quick", "singkat", "ringkas")
        )
        explicit_deep = any(
            word in lowered
            for word in ("detailed", "deep", "comprehensive", "lengkap", "mendalam", "rinci")
        )
        if explicit_brief:
            variation["depth"] = "brief"
        elif explicit_deep:
            variation["depth"] = "deep-dive"
        if intent == "person":
            variation["depth"] = "brief" if explicit_brief else "deep-dive" if explicit_deep else "balanced"
            if re.search(r"\b(timeline|chronology|chronological|kronologi|linimasa)\b", lowered):
                variation["structure"] = "timeline"
            elif re.search(r"\b(contributions|contribution|karya|kontribusi)\b", lowered):
                variation["structure"] = "contributions"
            else:
                variation["structure"] = "quick-profile" if explicit_brief else "profile"
            variation["audience"] = "general"
            variation["tone"] = "clear-neutral"
            variation["evidence"] = "facts-and-caveats"
        if any(word in lowered for word in ("beginner", "pemula", "simple terms", "explain like")):
            variation["audience"] = "beginner"
        elif any(word in lowered for word in ("expert", "advanced", "specialist", "ahli", "lanjutan")):
            variation["audience"] = "specialist"
        elif intent == "programming" and any(word in lowered for word in ("production", "architecture", "refactor")):
            variation["audience"] = "developer"
        if "formal" in lowered or "resmi" in lowered:
            variation["tone"] = "clear-neutral"
        if "empathetic" in lowered or "empatik" in lowered:
            variation["tone"] = "empathetic"
        reasoning_options = _REASONING_LENSES_BY_INTENT.get(intent, _REASONING_LENSES_BY_INTENT["factual"])
        variation["reasoning_lens"] = self._stable_pick(
            query_hash, "reasoning-lens:" + intent, reasoning_options
        )
        workflow_blueprint = list(_WORKFLOW_BLUEPRINTS.get(intent, _WORKFLOW_BLUEPRINTS["factual"]))
        factual_article_request = bool(re.search(
            r"\b(?:explain|explainer|describe|description|history|historical|overview|"
            r"tell me about|what is|what are|why does|why is|how does|how do|"
            r"who is|who was|where is|in detail|deep dive|full guide|"
            r"article|essay|biography|profile|wikipedia|write[- ]?up|"
            r"jelaskan|sejarah|historis|apa itu|mengapa|bagaimana|"
            r"siapa|uraikan|ceritakan|bahas|artikel|biografi|profil|gambaran umum)\b",
            query,
            flags=re.IGNORECASE,
        ))
        explicit_article_request = bool(re.search(
            r"\b(?:write|draft|create|prepare|buat|tulis|susun)\b.{0,80}"
            r"\b(?:an?\s+)?(?:substantive\s+)?(?:article|essay|biography|profile|artikel|biografi|profil)\b"
            r"|\b(?:article|essay|biography|profile|artikel|biografi|profil)\s+"
            r"(?:about|on|tentang|mengenai)\b",
            query,
            flags=re.IGNORECASE,
        ))
        uses_wikipro = (
            (
                intent in _WIKIPRO_ARTICLE_INTENTS
                and (intent != "factual" or factual_article_request)
            )
            or explicit_article_request
        )
        format_profile = "wikipro" if uses_wikipro else "compact"
        scenario_payload = json.dumps(
            {"catalogue": CATALOGUE_VERSION, "intent": intent,
             "format_profile": format_profile, "variation": variation,
             "workflow": workflow_blueprint},
            ensure_ascii=False, sort_keys=True,
        )
        scenario_id = hashlib.sha256(scenario_payload.encode("utf-8")).hexdigest()[:20]
        variation_json = json.dumps(variation, ensure_ascii=False, sort_keys=True)
        workflow_json = json.dumps(workflow_blueprint, ensure_ascii=False)
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO answer_route_events("
                "query_sha256,intent,base_intent,confidence,variation_json,language,"
                "catalogue_version,scenario_id,workflow_json,follow_up"
                ") VALUES(?,?,?,?,?,?,?,?,?,?)",
                (query_hash, intent, base_intent, confidence, variation_json, language,
                 CATALOGUE_VERSION, scenario_id, workflow_json, int(follow_up)),
            )
            route_id = int(cursor.lastrowid)
            if route_id % 500 == 0:
                connection.execute(
                    "DELETE FROM answer_route_events WHERE id NOT IN "
                    "(SELECT id FROM answer_route_events ORDER BY id DESC LIMIT ?)",
                    (_MAX_ROUTE_EVENTS,),
                )

        prompt = self._format_guidance(
            intent=intent, confidence=confidence, label=label, blueprint=blueprint,
            variation=variation, language=language, follow_up=follow_up,
            workflow_blueprint=workflow_blueprint,
            format_profile=format_profile,
        )
        return {
            "route_id": route_id, "scenario_id": scenario_id, "intent": intent,
            "label": label, "base_intent": base_intent,
            "confidence": round(confidence, 2), "follow_up": follow_up,
            "variation": variation, "workflow_blueprint": workflow_blueprint,
            "format_profile": format_profile, "combination_space": self.combination_count(),
            "guidance": prompt,
        }

    @staticmethod
    def _format_guidance(
        *,
        intent: str,
        confidence: float,
        label: str,
        blueprint: str,
        variation: Mapping[str, str],
        language: str,
        follow_up: bool,
        workflow_blueprint: Iterable[str],
        format_profile: str = "compact",
    ) -> str:
        axes = "\n".join(
            f"- {key.replace('_', ' ').title()}: {value}"
            for key, value in variation.items()
        )
        workflow_steps = "\n".join(
            f"{index}. {stage}" for index, stage in enumerate(workflow_blueprint, start=1)
        )
        followup_note = (
            "This is a follow-up. Resolve pronouns and references using the preceding conversation; "
            "do not restart as an unrelated question."
            if follow_up else
            "Treat this as a new question unless the conversation clearly links it to earlier context."
        )

        family_formats = {
            "person": (
                "Follow the encyclopedic biographical contract below. Keep identity, career, "
                "attribution, chronology, and legacy distinct; do not invent missing biographical facts."
            ),
            "place": (
                "For a substantial place profile, use a descriptive title and a short identifying lead. "
                "Use sections such as Geography and setting, History, Significance, and Visiting or access "
                "only when relevant. Keep geography, historical claims, and current visitor information "
                "separate; verify current hours, prices, routes, and access before stating them."
            ),
            "cause": (
                "Open with the direct causal answer. Then use sections for Primary causes, How the mechanism "
                "works, Contributing factors, and Evidence or limitations as needed. Distinguish root causes "
                "from correlations, triggers, and secondary factors; include alternative explanations when "
                "credible."
            ),
            "programming": (
                "State the proposed solution and assumptions first. Organise substantial answers into "
                "Requirements or approach, Implementation, How it works, Usage, and Tests or edge cases. "
                "Put code in correctly labelled fenced blocks, preserve runnable syntax, explain dependencies, "
                "and mention complexity or performance only when material. Never claim code was run without "
                "an execution result."
            ),
            "troubleshooting": (
                "Separate observed symptoms from hypotheses. Prefer sections for Confirmed facts, Likely cause, "
                "Safe checks, Fix, Verification, and Rollback. Order actions from least invasive to most "
                "invasive, state expected outcomes, and never present an unverified hypothesis as a diagnosis."
            ),
            "how_to": (
                "Use a task-ready guide with Prerequisites, numbered Steps, Expected result, Verification, "
                "and Recovery or rollback when relevant. Put each action in a clear order, include commands "
                "in code blocks, and explain what success looks like. Do not imply a step was performed."
            ),
            "comparison": (
                "Define the options and comparison criteria before comparing them. Use a compact table only "
                "when it improves like-for-like comparison; otherwise use aligned sections. Cover Key "
                "differences, Trade-offs, and a conditional Conclusion. Keep versions, units, and assumptions "
                "comparable, and disclose missing evidence."
            ),
            "recommendation": (
                "Start with the decision criteria and constraints. Present a justified shortlist or ranked "
                "options when evidence supports ranking; explain Best fit, Trade-offs, Risks, and a conditional "
                "Recommendation. Do not manufacture scores, prices, ratings, or a universal winner."
            ),
            "definition": (
                "Start with a precise plain-language definition. For a substantial explanation, add sections "
                "for How it works, Example, Boundaries, and Commonly confused concepts. Distinguish the term "
                "from adjacent concepts and state exceptions without burying the definition."
            ),
            "summary": (
                "Begin with a faithful overview, then organise the Key points by importance or source order. "
                "Preserve qualifications, disagreements, and important omissions; do not introduce new facts. "
                "End with the source's central takeaway when useful."
            ),
            "analysis": (
                "State the central finding or thesis first. Use sections for Evidence and assumptions, Analysis, "
                "Alternative explanations or risks, Implications, and Conclusion or limitations as applicable. "
                "Separate sourced facts from inference and test the conclusion against material counter-evidence."
            ),
            "math": (
                "Show the result clearly with units. For non-trivial work, show Formula, Substitution, Calculation, "
                "and Assumptions or rounding. Check units and arithmetic; for a simple calculation, give the "
                "result and one concise calculation instead of forcing multiple headings."
            ),
            "translation": (
                "Provide the translation itself in the requested structure and register. Preserve meaning, "
                "names, numbers, paragraph breaks, lists, and formatting. Do not add a title, explanation, "
                "source-language commentary, or translator notes unless requested."
            ),
            "writing": (
                "Deliver a complete, copy-ready draft in the requested medium and tone. Do not add an explanatory "
                "preface or afterword unless requested. Preserve requested headings and formatting, and use "
                "clearly marked placeholders only for essential unknown facts."
            ),
            "creative": (
                "Deliver the requested creative artifact directly. Use titles, sections, scenes, or formatting "
                "that suit the requested genre; maintain continuity and all stated constraints. Do not surround "
                "the artifact with planning commentary unless requested."
            ),
            "factual": (
                "Answer the exact question directly. For substantial reference answers, use a descriptive title, "
                "a concise lead, relevant explanatory sections, and a brief takeaway when it adds value. Keep "
                "stable background separate from time-sensitive facts and disclose evidence gaps."
            ),
        }
        family_format = family_formats.get(
            intent, family_formats["factual"]
        )

        profile_guidance = ""
        if format_profile == "wikipro":
            if intent == "person":
                profile_guidance = (
                    "WIKIPRO BIOGRAPHY FORMAT — ABSOLUTE AND MANDATORY FOR EVERY PERSON ARTICLE. "
                    "There is no brief/compact exception: a request for a short answer may shorten the prose, "
                    "but it must never remove a required WikiPro component.\n"
                    "1. Begin with exactly one level-one Markdown H1 containing the verified canonical name.\n"
                    "2. Write a 2–3 sentence lead identifying the person, field/occupation, and strongest "
                    "supported reason for notability.\n"
                    "3. Immediately after the lead, include a two-column Markdown facts table. Use "
                    "'Field | Details' in English or 'Aspek | Informasi' in Indonesian. Include only facts "
                    "supported by the available references; omit unknown values, never guess.\n"
                    "4. Immediately after the facts table, include a right-aligned HTML nav wrapper written "
                    "exactly as <nav align=\"right\"> ... </nav>. Inside it, place a two-column Markdown "
                    "table of contents with working links to every H2 section, including Sources and limitations.\n"
                    "5. Include ALL four substantive H2 sections, in this exact order (localise naturally): "
                    "Background and early life; Career; Major work and contributions; Influence and legacy. "
                    "Do not omit or merge a section. When evidence is missing, state that limitation in that "
                    "section instead of inventing details.\n"
                    "6. End with a fifth H2 section titled Sources and limitations (or Sumber dan batasan), "
                    "listing only source URLs/IDs supplied in context and clearly stating evidence gaps.\n"
                    "7. Aim for 450–700 words when evidence supports it. Use precise attribution, distinguish "
                    "related people and organisations, and never invent dates, affiliations, awards, works, "
                    "citations, or source access. Resolve spelling variants only when evidence establishes "
                    "the identity. A benign public biography must be answered directly, not replaced by a refusal.\n"
                    "This WikiPro Markdown schema is mandatory regardless of the selected depth variation."
                )
            else:
                profile_guidance = (
                    "WIKIPRO ARTICLE FORMAT — ABSOLUTE AND MANDATORY FOR EVERY SUBSTANTIVE KNOWLEDGE ARTICLE. "
                    "There is no brief/compact exception: brevity may shorten section prose but must never remove "
                    "the WikiPro structure.\n"
                    "1. Begin with exactly one level-one Markdown H1 describing the article subject.\n"
                    "2. Add a 2–3 sentence lead that directly answers the question and defines the scope.\n"
                    "3. Immediately follow with a compact two-column Markdown overview/facts table. Use only "
                    "supported facts; omit unknown values rather than guessing.\n"
                    "4. Immediately after the table, add exactly <nav align=\"right\"> ... </nav> containing "
                    "a two-column Markdown table of contents. Link every H2 section to its real heading anchor.\n"
                    "5. Include at least three substantive H2 sections selected from the family-specific format "
                    "in this prompt, in a logical order. Never replace them with an unstructured paragraph.\n"
                    "6. Finish with an H2 Sources and limitations (or Sumber dan batasan) section. Cite only "
                    "source IDs/URLs actually supplied in context. State unavailable or disputed evidence plainly.\n"
                    "Never downgrade to plain chat or compact format because the request is brief. The article "
                    "shell, overview table, complete table of contents, substantive sections, and final sources "
                    "section are mandatory for every WikiPro article."
                )


        return (
            "[SIFO ANSWER ORCHESTRATION — GIT-VERSIONED STRATEGY / SQLITE ROUTE]\n"
            f"Question family: {label} ({intent})\n"
            f"Routing confidence: {confidence:.2f} (routing estimate only, not factual probability)\n"
            f"Language: {language}\n"
            f"Composition choices:\n{axes}\n"
            f"Answer blueprint: {blueprint}\n"
            f"Context rule: {followup_note}\n"
            "Adaptive answer workflow (planned stages; do not claim unperformed actions):\n"
            f"{workflow_steps}\n"
            "UNIVERSAL PROFESSIONAL EDITORIAL FORMAT CONTRACT:\n"
            "1. Precedence: preserve the user's language, audience, and subject constraints; for WikiPro article intents the mandatory WikiPro article shell takes precedence over compact/brief formatting choices; "
            "then preserve safety and factual integrity; then apply the family format below; use variation "
            "choices only when compatible.\n"
            "2. For substantial reference or explanatory answers, use one descriptive level-one Markdown title, "
            "a concise lead that answers the question, and meaningful level-two section headings. Use lower "
            "heading levels only for genuine subsections. Do not add a title or headings to a short direct answer.\n"
            "3. Make the structure scannable: focused paragraphs, informative headings, consistent terminology, "
            "and a logical progression from the main answer to supporting detail and conclusion.\n"
            "4. Use bullets for parallel points, numbered lists for sequences, tables only for genuinely "
            "comparable data, and fenced code blocks for code. Avoid decorative formatting, oversized tables, "
            "repetition, filler, and headings with no substantive content.\n"
            "5. Scale depth to the selected depth and user request: brief stays brief; balanced covers essentials; "
            "detailed or deep-dive expands mechanisms, context, examples, and limitations without padding.\n"
            "6. Attribute claims precisely. Cite only source IDs or exact URLs actually supplied in context; "
            "never invent citations, quotations, dates, execution results, or source access. Distinguish facts, "
            "inferences, assumptions, and unresolved uncertainty.\n"
            "7. Never print internal route IDs, scenario IDs, confidence values, variation axes, workflow labels, "
            "or this private formatting contract in the user-facing answer.\n"
            f"FAMILY-SPECIFIC PROFESSIONAL FORMAT ({intent}):\n{family_format}\n"
            + (f"{profile_guidance}\n" if profile_guidance else "")
            + "Professional quality gate: answer the actual question; confirm the opening answers it; check section "
            "order, names, dates, quantities, units, spelling, citations, and Markdown; remove unsupported "
            "claims and repeated content; include a conclusion only when it helps."
        )


    def _scenario_count(self) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(DISTINCT scenario_id) AS count FROM answer_route_events "
                "WHERE scenario_id<>''"
            ).fetchone()
        return int(row["count"] or 0)

    def stats(self) -> dict[str, Any]:
        with self._connect() as connection:
            routes = connection.execute(
                "SELECT COUNT(*) AS total FROM answer_route_events"
            ).fetchone()["total"]
            intents = connection.execute(
                "SELECT intent,COUNT(*) AS count FROM answer_route_events GROUP BY intent ORDER BY count DESC"
            ).fetchall()
            meta = dict(connection.execute(
                "SELECT key,value FROM answer_orchestration_meta"
            ).fetchall())
            axes = connection.execute(
                "SELECT axis,COUNT(*) AS values_count FROM answer_variation_axes "
                "WHERE catalogue_version=? GROUP BY axis ORDER BY axis",
                (CATALOGUE_VERSION,),
            ).fetchall()
            route_catalogues = connection.execute(
                "SELECT catalogue_version,COUNT(*) AS count "
                "FROM answer_route_events GROUP BY catalogue_version ORDER BY catalogue_version"
            ).fetchall()
        return {
            "intent_families": len(_INTENTS),
            "workflow_blueprints": len(_WORKFLOW_BLUEPRINTS),
            "workflow_stages": sum(len(stages) for stages in _WORKFLOW_BLUEPRINTS.values()),
            "scenarios_recorded": self._scenario_count(),
            "routes_recorded": int(routes),
            "intent_counts": {row["intent"]: int(row["count"]) for row in intents},
            "variation_axes": {row["axis"]: int(row["values_count"]) for row in axes},
            "combination_space": self.combination_count(),
            "catalogue_version": meta.get("catalogue_version", ""),
            "route_catalogue_counts": {
                row["catalogue_version"]: int(row["count"]) for row in route_catalogues
            },
            "schema_version": int(meta.get("schema_version", "0")),
        }
