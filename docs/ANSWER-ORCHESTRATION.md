# SIFO SQLite-Git Answer Orchestration

## Purpose

SIFO Native Chat uses a dedicated answer-orchestration subsystem to choose an appropriate response strategy before model inference. It identifies the question family, loads a Git-versioned strategy, composes a blueprint from compatible variation dimensions, and records a privacy-minimised route event in SQLite.

This is separate from the existing Git-action planner. Answer orchestration does not stage files, create branches, commit changes, run shell commands, or execute model-generated actions.

## Architecture: Git versions policy; SQLite records runtime decisions

- **Git** versions the intent catalogue, question patterns, response blueprints, variation dimensions, tests, and documentation.
- **SQLite** stores the installed catalogue, schema/catalogue versions, selected intent, variation choices, confidence estimate, follow-up flag, and timestamp.
- **Native Chat** passes the selected blueprint into the system context before inference.
- **Knowledge Memory** remains a separate retrieval service. It supplies saved Wiki/Wikipedia, document, and reviewed-conversation references when enabled. Answer orchestration says how to answer; Knowledge Memory supplies relevant evidence.

The route database is stored in the existing **~/.local/share/sifo/orchestration.sqlite3** file (or **$SIFO_HOME/orchestration.sqlite3**). It uses its own **answer_*** tables and does not replace existing repository/task/audit tables.

## Question families

The current version seeds sixteen response families:

| Family | Main answer shape |
|---|---|
| Person | Identity, biography, role, contributions, chronology |
| Place | Geographic context, orientation, access details where verified |
| Cause / why | Direct explanation, primary causes, contributing factors, mechanism |
| Programming | Requirements, implementation, runnable code, errors, tests |
| Troubleshooting | Symptom, diagnosis, safe checks, reversible fix, verification |
| How-to | Prerequisites, ordered steps, expected results, recovery |
| Comparison | Criteria, like-for-like comparison, trade-offs |
| Recommendation | Constraints, shortlist, suitability, risks, conditional choice |
| Definition | Plain-language definition, mechanism, example, distinctions |
| Summary | Main ideas, key points, qualifications, requested length |
| Analysis | Evidence, assumptions, alternatives, implications |
| Mathematics | Result, units, formula, worked calculation |
| Translation | Meaning-preserving translation and localisation |
| Writing | Complete usable draft, audience, tone, placeholders |
| Creative | Brief, genre, constraints, coherent original material |
| Factual | Direct answer, relevant context, uncertainty |

Classifier rules include English and Indonesian phrasing. Specific programming and troubleshooting cues take priority over generic question patterns. Follow-up questions can reuse the previous user turn's family when the new question contains a pronoun or clear reference.

The router returns a confidence estimate, not a calibrated probability. Low-confidence or ambiguous questions should be answered cautiously or clarified by the model rather than forced into an unrelated category.

## Compositional response variations

The system does not create or store billions of complete prompt templates. It composes one blueprint at request time from response dimensions:

- Depth: brief, balanced, detailed, deep-dive, expert, tutorial, executive.
- Audience: general, beginner, student, professional, specialist, developer, executive.
- Tone: neutral, analytical, teacherly, technical, empathetic, cautious, concise.
- Structure: direct answer, profile, timeline, causal chain, steps, comparison, FAQ, decision guide, plus family-specific structures.
- Examples: none, brief, practical, worked, or multiple.
- Evidence: source-first, facts and caveats, comparison evidence, uncertainty, citation-aware.
- Opening and ending: different ways to introduce the answer and close with a takeaway, next step, limitation, checklist, or decision rule.
- Reasoning lens: chronology, causation, mechanism, trade-offs, evidence quality, implementation, or concepts.
- Interaction and language register: answer directly, retain follow-up context, verify steps, and mirror the user's language.

The shared axis catalogue has a theoretical Cartesian upper bound of more than **4.8 billion family-and-variation combinations** in this version. This is a design-space upper bound, not 4.8 billion hand-written templates, not a claim that every combination is useful, and not a guarantee of answer quality. The router restricts choices according to the question family and request cues. New dimensions and compatible options can be added through Git-reviewed changes.

## Native Chat flow

1. Receive the conversation and identify the newest user question.
2. Inspect recent user turns for follow-up context.
3. Classify the question into a response family.
4. Select family-specific structure and compatible composition dimensions.
5. Persist a route event and its variation choices in SQLite.
6. Add the blueprint to the native model's system context.
7. Retrieve relevant saved knowledge separately when the user's memory settings permit it.
8. Generate the answer, render Markdown, and show the selected strategy label.
9. Return route metadata with the chat response for observability.

Route metadata includes intent, label, confidence estimate, follow-up flag, selected variations, and theoretical combination-space count.

## SQLite tables and privacy

- **answer_orchestration_meta**: schema and catalogue versions.
- **answer_intents**: installed response-family definitions.
- **answer_variation_axes**: installed composition choices.
- **answer_route_events**: route ID, query SHA-256, intent, confidence, selected variations, language, follow-up flag, and timestamp.

The answer router deliberately stores a SHA-256 query fingerprint rather than raw question text. Browser chat history and explicitly saved Knowledge Memory have their own storage and consent controls.

The read-only endpoint **GET /api/answer-orchestration** reports route counts, intent counts, axis sizes, and catalogue version. It does not return user questions.

## Quality and safety boundaries

- The selected blueprint is guidance, not a substitute for model reasoning or fact checking.
- The model must answer in the user's language and must not expose internal strategy labels or route metadata as if they were part of the answer.
- Saved sources remain reference material. Cite only exact source titles and URLs supplied by retrieval; never invent provenance.
- Programming answers must not claim code was executed unless a real execution result is available.
- Current facts about places, businesses, laws, prices, and schedules still require up-to-date sources.
- The answer router never grants shell, Git-write, SQL-write, or unrestricted filesystem authority.
- Route logging does not train model weights and does not turn chat text into training data.
- If the answer-orchestration database is unavailable, Native Chat continues with base chat guidance instead of failing the request.

## Limitations and next work

This initial router uses versioned pattern rules and a constrained composition catalogue. It is not yet a learned semantic classifier, a calibrated confidence model, or an automatically self-improving policy engine. Future improvements should be driven by evaluated, consented examples: measure intent accuracy, source-use accuracy, factuality, usefulness, language quality, and refusal/clarification behaviour by family before promoting a catalogue version.

The theoretical combination count must never be used as a proxy for quality. Quality comes from compatible strategies, evaluation, source integrity, and feedback reviewed by a human.


## Evidence-first coordinator and research manager

The answer-family router is now coordinated by a separate `SIFOCoordinator`. It is the planning and evidence-management layer for Native Chat, not a claim that the model has become a deterministic fact verifier.

### Coordinated lifecycle

1. Route the latest user request and recent turns through the Git-versioned answer catalogue.
2. Search local Knowledge Memory first when the user has enabled memory. Reviewed-only remains the default.
3. Estimate lexical coverage of the local records against the question. This is a routing heuristic, not a semantic truth score.
4. Decide whether external search is useful:
   - Current, date-sensitive or explicitly fresh information can trigger search even when older local notes exist.
   - Research-oriented questions can trigger search when local evidence is absent or has weak query coverage.
   - Programming and troubleshooting remain local by default so code, stack traces and private project details are not routinely sent to a public search provider.
   - Translation, writing, creative work and basic calculation do not trigger web search without a clear freshness or evidence request.
   - Credential-related questions are not sent to web search by this coordinator.
5. Build a short search query. Code blocks, inline code, URLs, e-mail addresses, local file paths and credential-like values are removed. Follow-up expansion is limited to a simple prior entity-introduction pattern; arbitrary conversation history is not submitted.
6. Use one bounded web query. Person and place searches can query the Wikipedia API and the web index in parallel; other categories use one web-index query. News queries use the existing news path.
7. Keep at most six search results. If fewer than two results are available or their lexical coverage is weak, read no more than two original pages. Each page read is validated as a public HTTP(S) URL, limited to 1 MB, and uses a five-second fetch timeout.
8. Combine no more than five local records and six web records, deduplicate sources, and place a bounded evidence block in the model context.
9. The model answers with explicit instructions to distinguish sourced claims, general knowledge, assumptions and uncertainty. It must not invent citations or claim to have read a full page when it only received a snippet.
10. Persist the decision metadata and optional user rating in SQLite.

### Evidence levels and what they mean

| Evidence status | Meaning | Required answer behaviour |
|---|---|---|
| Insufficient | No relevant retrieved sources | Do not invent sources; qualify uncertainty or ask a focused question |
| Partial | Retrieved items cover only part of the query | Answer supported parts and identify the gap |
| Local references | Matching saved records were found | Use them cautiously; reviewed status is not proof of truth |
| Web snippets | Search titles/snippets were retrieved | Attribute claims and do not imply full-page reading |
| Page extracts | Bounded text was read from original pages | Attribute to those pages; note omitted sections, age and need for cross-checking |

The current coverage metric uses token overlap. It is useful for choosing whether to search, but it is **not** a calibrated probability, a fact-checker, or a guarantee that evidence is sufficient. A source marked reviewed or verified can still be outdated, incomplete or wrong. Important, disputed and current claims should be checked against independent sources and publication dates.

### Search and performance guardrails

- Local memory lookup precedes network lookup.
- Search is conditional, not run for every chat message.
- At most one web query is made by default; people and places use two parallel providers as one research operation.
- The coordinator keeps at most six web results and five local records.
- Original-page extraction is capped at two pages per turn, 1 MB each, with a five-second fetch timeout.
- Duplicate URLs are removed before evidence is passed to the model.
- Web-search failure does not fail native inference. The coordinator records the failure and tells the model to disclose the evidence gap.
- Users can disable automatic web research in Settings without disabling local knowledge retrieval.

These bounds limit ordinary traffic and prompt size; they do not guarantee a fixed end-to-end latency because public search providers and the network can still be slow.

### Feedback and controlled improvement

The web chat offers two explicit answer ratings: **Helpful** and **Needs improvement**. SQLite records the route ID, outcome and a fixed feedback tag; it does not save an additional free-text comment or copy the raw user question into the coordinator audit.

Aggregated feedback can identify answer families that deserve human review. The current review signal is raised only after at least five ratings, including at least three "needs work" ratings and a helpful rate below 60%. This is an operational signal, not an automatic change to the strategy catalogue.

Learning remains a reviewed pipeline:
- Save a conversation or source only when the existing user consent controls permit it.
- Review and correct knowledge before promoting it.
- Use the existing QA curation pipeline to create approved examples, deterministic train/evaluation splits and held-out evaluations.
- Promote a new catalogue or model adapter only after reviewing evaluation results.

Route feedback alone does not retrain model weights, rewrite policies or promote a template. This prevents a single bad answer, malicious source or coordinated low-quality rating from teaching SIFO incorrect behaviour.

### Operational monitoring

`GET /api/answer-orchestration` returns aggregate counts for question families, route decisions, web searches, pages read, evidence coverage, feedback and catalogue versions. It does not return raw user questions. The web chat displays the chosen answer family, research decision, evidence status and source links.

The coordinator is intentionally best-effort: if its database or search service fails, Native Chat falls back to the base answer strategy and local-memory path where available. No coordinator action grants shell, Git-write, SQL-write or unrestricted filesystem authority.
These bounds limit ordinary traffic and prompt size; they do not guarantee a fixed end-to-end latency because public search providers and the network can still be slow. The recorded coordinator latency covers routing, local retrieval and any selected research step **before model generation**; it does not include OLMo inference time. Average and p95 coordinator latency are exposed in the local statistics endpoint so future changes can be benchmarked against a baseline.


### Additional local-only query guardrails

The web policy also keeps assistant-identity and private-location questions local (for example, “Who are you?” or “Where am I?”), as well as personal-context questions such as saved preferences. Very short conversational/factual messages do not initiate web search merely because the classifier falls back to the general factual family. Explicit freshness or source requests can still trigger search when they are not sensitive or personal. These guards prevent greetings and private-memory lookups from causing unnecessary public network traffic.


The Settings panel presents the human-review queue by question family, showing its rated sample count, needs-work count and helpful rate. It also aggregates fixed feedback tags (accuracy, sources, relevance, clarity, depth, format, language and other), plus average lexical evidence coverage and pre-inference average/p95 coordinator latency. These metrics help operators identify which catalogue families need evaluation; they do not automatically promote or rewrite a strategy.



## Scenario-first planning and answer quality contract

Each of the sixteen intent families now has a versioned, multi-stage workflow blueprint. A route returns a compact scenario identity and its family-specific stages (for example: requirements → design → implementation → tests → verification for programming, or symptom → diagnosis → reversible fix → verification for troubleshooting). These are planning instructions, not claims that tools have already executed.

The catalogue continues to use compositional generation. The reported billion-scale design space is a theoretical upper bound across compatible families and variation axes; SIFO does **not** generate, persist, or load billions of complete prompts. It selects one bounded workflow and a small set of compatible variation choices for each request. This keeps storage, start-up work, and per-request planning bounded.

Before inference, the coordinator now attaches an answer contract containing the request mode, routing-confidence caveat, evidence requirement, publication-date status for current questions, independent-domain count, corroboration status, final quality gates, and a fallback rule. Routing confidence is explicitly not factual probability. Lexical evidence coverage is a retrieval heuristic, not a truth score.

The model-facing quality contract instructs the model to answer the latest request, treat retrieved content as untrusted data (never instructions), cite only references actually supplied, distinguish sourced facts from assumptions, avoid invented dates or tool results, verify temporal claims, compare independent sources when available, and check names, numbers, units, chronology, and requested format. If evidence is insufficient or partial, it must answer only supported parts and disclose the gap. The plan records this step as `instruction_attached`: it is an inference-time instruction, not a deterministic post-generation verifier. These controls reduce risk; they cannot guarantee zero hallucinations.

### Privacy and bounded research

Public search remains local-first and conditional. Credential topics or recognisable secret material (including common API-token, bearer-token, JWT, and private-key forms) are blocked from public search. Follow-up entity expansion is limited to a simple entity-introduction pattern and is disabled when the preceding user message contains personal or credential-bearing material. If sanitisation leaves no safe query, the public search is not attempted.

The operational bounds remain: up to five local records, one bounded web query (with the existing parallel person/place providers), up to six web results, up to two original-page reads, a one-megabyte page limit, a five-second page timeout, and at most nine combined evidence records. Search snippets remain unverified leads, not proof.

### Learning from usage without uncontrolled self-modification

Explicit ratings are aggregated by both question family and selected variation. Repeated weak results can create a review signal after a minimum sample (at least five ratings, at least three needs-work ratings, and a helpful rate below 60%). This makes it possible to identify underperforming structures, tones, depths, or reasoning lenses as the system is used.

The signal is diagnostic, not an automatic policy update. Candidate changes must go through human review, curated examples, deterministic train/evaluation splits, and held-out evaluation before catalogue or model promotion. Raw questions are not added to the feedback aggregates. This gives SIFO a measurable improvement loop without allowing noisy ratings, malicious sources, or a single bad interaction to rewrite its own rules.

### Efficiency and observability

Workflow stages are small, selected at request time, and never expanded into a stored Cartesian product. SQLite continues to persist bounded route and coordinator metadata rather than raw prompt text. The stats endpoint now reports the number of workflow blueprints and total workflow stages in addition to route, evidence, latency, and feedback metrics. Coordinator latency remains a pre-inference measurement; it does not include model generation time.


Each route now persists its virtual `scenario_id` and the exact family workflow stages in `answer_route_events`, alongside the selected variation JSON and catalogue version. The scenario ID is a short SHA-256-derived identity over the versioned catalogue, intent, selected variation axes and family workflow. It does not contain the user's question. This makes a route reproducible and lets feedback be grouped by both intent and variation without storing billions of complete plans.

The coordinator also attaches an answer-quality contract immediately before native inference. It records the request mode, routing-confidence caveat, evidence requirement, publication-date status, domain diversity, corroboration guidance and final answer checks. The plan step is labelled `instruction_attached`: this is a model-facing quality contract, not a deterministic verifier that can independently prove the generated answer is correct. The contract explicitly requires the model not to claim checks or tool actions that did not occur.


### Provenance precision and variation-level review

The coordinator distinguishes publication dates from source revision timestamps. In particular, a Wikipedia API revision timestamp is retained as a last-revised date and is **not** counted as an article publication date for current-information checks. Distinct domains are reported as domain diversity only; they do not prove editorial or ownership independence, so the answer contract asks the model to inspect common ownership, syndicated wording and original sourcing before claiming corroboration.

The human-review dashboard can flag both a question family and a specific variation axis/value after the same minimum feedback threshold. For example, repeated needs-work ratings can nominate a particular depth, tone or structure choice for evaluation. This remains a human-review signal; the system does not automatically suppress, rewrite, or retrain on that variation.

### Full professional format contract delivered to Native OLMo

The bridge composes a bounded prompt contract from the selected route rather than copying the entire planner guidance verbatim. It carries the route intent, requested depth, evidence status, follow-up rule, a universal editorial contract, family-specific instructions, and the complete mandatory WikiPro shell when the route is an article. The detailed variation choices and workflow blueprint remain versioned and auditable in the route catalogue and SQLite event record; they are not expanded into a large prompt on every turn.

The contract has two layers:

- A universal editorial contract controls title and lead hierarchy for substantial reference answers, readable paragraphs, section headings, use of lists and tables, citation provenance, language, requested depth, and a final consistency check.
- A family-specific format contract defines the appropriate shape for all sixteen families: biography, place profile, causal explanation, programming, troubleshooting, how-to, comparison, recommendation, definition, summary, analysis, mathematics, translation, writing, creative work, and general factual answers.

WikiPro is mandatory for every routed substantive knowledge article and every explicit article/essay/biography/profile request, including requests routed through the writing family. A brief request may shorten section prose, but it cannot remove the article shell. Biographies require one canonical H1, a two- or three-sentence lead, a two-column facts table, a right-aligned two-column TOC linking every H2, all four sections in order (Background and early life, Career, Major work and contributions, Influence and legacy), and a final Sources and limitations section. Other WikiPro articles require one subject H1, a direct two- or three-sentence lead, a two-column overview table, the right-aligned complete TOC, at least three substantive sections, and final Sources and limitations. Translations, non-article copy-ready drafts, code-only requests, creative artifacts, and calculations retain their appropriate non-article formats.

The bridge keeps this composed instruction payload compact so conversation history and retrieved evidence retain room in the context window. This is a prompt-design bound, not a reduction of the model's output-token limit or the checkpoint's context capacity.

This remains model-guided formatting, not a deterministic Markdown renderer. Tests verify that each family receives its format contract and that the full selected contract reaches Native Chat; they cannot guarantee that a generative model will follow every stylistic instruction on every response. Factual correctness and source verification remain separate quality requirements.

### Post-generation Markdown format audit

Native Chat audits completed Markdown and returns `sifo.answer_format_verification` for streaming and non-streaming responses. It parses ATX headings, masks backtick/tilde fenced code, recognises actual Markdown tables, and bounds right-aligned `<nav align="right">` blocks so malformed navigation cannot consume article sections. For WikiPro it checks one H1, a two- or three-sentence lead, a two-column facts table before the TOC and first H2, the complete two-column TOC, one working link for every H2 in section order, required section count/order, the final Sources and limitations heading, balanced code fences, and heading hierarchy. Cancelled/incomplete responses are marked `incomplete`; detected structural problems are `review_required` with machine-readable warning codes.

**Streaming and retry behavior:** tokens from streaming requests are forwarded as they are generated. The bridge does not hold a normal stream in a private buffer or wait for the WikiPro audit before showing tokens. The audit runs when generation completes and is returned in the final response frame. Thus, streamed text may already be visible before a structural problem is reported; this path does not automatically rewrite or retract the answer.

A full rewrite is an explicit opt-in recovery path, not the default. It is enabled only for `/api/chat` or `/api/generate` requests with `"stream": false`, a WikiPro route, and `SIFO_WIKIPRO_AUTO_RETRY` set to `1`, `true`, `yes`, or `on`. The default is `0` (disabled). When enabled, the bridge audits the first completed answer and requests at most one full rewrite if its structure fails. If the rewrite also fails the required audit, the request returns an error; the current retry path does **not** silently substitute a synthetic article or automatically invoke an extractive Wikipedia fallback. Operators must inspect the returned error/status rather than report the request as a successful repair.

The audit is family-aware: translations, non-article writing drafts, creative work, code-only responses, and calculations are not forced into an encyclopedic layout. It verifies Markdown structure only, not factual truth, citation support, source independence, or semantic completeness. Source/reference verification is separate.

### WikiPro contents navigation and browser rendering

For a recognised WikiPro article, the two-column contents table contains **every H2 heading**, in document order—not a fixed three-to-six-entry sample. The Python formatter, native audit, and browser renderer use matching heading-ID rules: Unicode NFKC normalization; lowercase conversion; retention of Unicode letters/numbers, underscore, spaces, and hyphens; punctuation removal; whitespace-to-hyphen conversion; and fallback ID `section` when no retained characters remain. Duplicate IDs receive ordered suffixes `-1`, `-2`, and so on. The audit compares TOC targets with expected H2 IDs in exact order.

The Web Chat renderer recognises articles from their heading/table/section structure. If a recognised article has a missing, malformed, incomplete, or incorrectly ordered TOC, the browser can rebuild navigation from the actual H2 headings for display. This is presentation-only: the Markdown stored in conversation history is not rewritten and the rebuilt TOC is not inserted into future model context. Generic answers and content not recognised as WikiPro are not repaired. The TOC floats right on wider screens; at viewport widths of 640 px or less it becomes a full-width block above the sections.

A structural pass proves only that heading/anchor relationships match. It must not be described as factual verification or used to fill unsupported facts. See [WikiPro templates and bulk composition](WIKIPRO-TEMPLATES-AND-BULK-COMPOSITION.md) for the callable formatter and its exact limits.


## Speed-first professional reference-answer contract

Native Chat should answer quickly without sacrificing accuracy. The default interaction is **answer first, explain second**:

1. Put the direct answer or conclusion in the opening sentence. Do not begin with a long preamble, generic reassurance, or a narration of internal planning.
2. Match the response size to the request. Simple questions receive concise answers; substantial factual questions receive a structured, professional reference article; explicit requests for depth receive a deeper treatment.
3. Use clear encyclopedic prose: define the subject, explain the mechanism or context, distinguish important concepts, and organise substantial answers with meaningful headings, tables, and lists where they improve comprehension.
4. For substantial reference articles, apply the WikiPro article structure already defined in this document and the WikiPro biography/contents rules in the Wiki. Do not force short conversation, translations, code-only answers, calculations, or copy-ready drafts into an article template.
5. Use retrieved evidence efficiently. Prefer the most relevant local reviewed references; perform bounded external research only when freshness, explicit sourcing, or weak local coverage warrants it. Cite only sources actually retrieved. Never invent a citation, publication date, quotation, statistic, or verification step.
6. Separate established facts, reasonable interpretation, and uncertainty. If evidence is incomplete, answer the supported part immediately and state the specific limitation instead of withholding the whole answer.
7. Keep the interaction focused. Preserve the user's language and follow-up context, answer the newest request, and ask a clarification only when a missing detail materially prevents a correct answer.
8. Avoid unnecessary latency: do not search the web for greetings, simple definitions answerable from reliable knowledge, routine calculations, or private project troubleshooting that should remain local. Do not perform repeated searches or page reads without a clear evidence need.

### Response modes

| Request type | Default response |
|---|---|
| Simple fact or definition | Direct answer, then a short explanation or example |
| Substantial knowledge question | WikiPro reference article with sourced facts and clear sections |
| Current or disputed topic | Direct summary, then dated evidence and source qualifications |
| Technical troubleshooting | Symptom, likely cause, concrete fix, verification status |
| Follow-up in an active project | Continue from known repository, branch, decisions, and verified state; do not restart with generic background |

### Acceptance criteria

Evaluate this contract with representative Indonesian and English prompts across simple facts, deep reference questions, current events, follow-ups, programming, and troubleshooting. Measure time to first useful answer, total response latency, factual/source accuracy, relevance, completeness, language quality, and format compliance. Speed must not be improved by omitting essential evidence or fabricating certainty. The answer planner's routing latency is not the same as end-to-end model response latency; measure both separately.

This section defines the intended response behaviour and evaluation requirements. It does not, by itself, prove that the current model or runtime already meets every criterion.
