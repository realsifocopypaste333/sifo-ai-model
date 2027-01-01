# SIFO Answer Orchestration

SIFO Native Chat uses a dedicated answer-orchestration layer to decide **how a question should be answered** before the model generates the answer. It complements, but does not replace, SQLite-Git repository action planning or saved Knowledge Memory.

## Question families

The current catalogue recognises sixteen families:

- Person and biography.
- Place and location.
- Why / cause and mechanism.
- Programming and software engineering.
- Troubleshooting and diagnosis.
- How-to and procedures.
- Comparison and trade-offs.
- Recommendations and decision support.
- Definitions and concepts.
- Summaries and synthesis.
- Analysis and evaluation.
- Mathematics and calculations.
- Translation and localisation.
- Writing and drafting.
- Creative work and ideation.
- General factual questions.

English and Indonesian patterns are included. More specific signals such as programming code or troubleshooting symptoms take priority over broad question phrases. Short follow-ups can inherit the previous user question's family when pronouns and references make the context clear.

## Composable professional answer blueprints

A family is combined with compatible choices for depth, audience, tone, structure, examples, evidence, opening, ending, reasoning lens, interaction style, and language register.

This version's shared variation catalogue has a theoretical upper bound above 4.8 billion family-and-variation combinations. These are composed at runtime; the project does not store billions of complete templates. The count is not a quality score, and incompatible combinations are constrained by the chosen family and request.

The router adapts choices to the question. For example, a programming question favours a technical implementation lens and verification examples, a biography question favours identity and chronology, a cause question favours causal reasoning, and a procedural question favours ordered steps.

## SQLite-Git split

- Git versions the catalogue, question patterns, blueprints, variation dimensions, tests, and documentation.
- SQLite stores the installed catalogue, selected route, chosen variations, confidence estimate, follow-up state, and timestamps.
- Native Chat adds the blueprint to the system context before inference.
- Knowledge Memory separately retrieves reviewed Wiki/Wikipedia, document, or conversation references when enabled.

The answer route records a SHA-256 question fingerprint, not raw question text. Runtime data is stored in the existing local orchestration database in dedicated answer-prefixed tables.

The local read-only endpoint **GET /api/answer-orchestration** returns aggregate route counts, intent counts, variation-axis sizes, and catalogue version. The chat response also includes route metadata; the web chat displays the chosen strategy label.

## Safety and limitations

Answer orchestration is a response planner, not an action executor. It cannot grant model access to arbitrary shell commands, Git writes, SQL writes, or unrestricted files. It does not train model weights or automatically save conversations as training data. The model is still responsible for factual accuracy, source handling, and appropriate uncertainty; route confidence is a heuristic estimate, not a calibrated probability.

See [the implementation guide](../docs/ANSWER-ORCHESTRATION.md) for the full catalogue, combination model, SQLite tables, privacy notes, integration, and future evaluation requirements.


## Evidence-first coordination

The coordinator checks local Knowledge Memory before considering public web research. Current or explicitly sourced questions and research-oriented questions with weak local coverage can trigger a bounded search. Programming and troubleshooting data remain local by default; credential-like queries are not sent to public search.

When web evidence is required, Native Chat uses one bounded query (Wikipedia and the web index in parallel for people and places), keeps at most six results, and may read up to two original public pages when snippets are insufficient. Page reads are URL-validated, limited to 1 MB and a five-second timeout. Search snippets are explicitly distinguished from bounded page extracts; neither is treated as guaranteed truth.

The evidence-coverage calculation is a lexical routing heuristic, not a calibrated confidence score or factual verification. When evidence is missing or conflicting, SIFO should qualify the answer rather than invent citations or details.

## Feedback and reviewed learning

Users can rate a completed answer as Helpful or Needs improvement. SQLite stores the route ID, outcome and fixed tag, not an extra free-text comment. Aggregate feedback may flag a question family for human review after a minimum sample threshold. It does not automatically change strategies or train the model.

Improvement uses the existing reviewed QA pipeline: inspect failures, curate corrected examples, approve them, export deterministic training/evaluation data, and evaluate any adapter on held-out examples. New search material is not promoted to trusted Knowledge Memory without explicit consent and review.

The coordinator's read-only status endpoint also reports web searches, bounded page reads, feedback and families flagged for review.


The web policy keeps greetings, short conversational messages, assistant self-identity questions, private-location questions, credential-like requests, and personal-memory queries local. These guardrails reduce unnecessary network traffic and avoid sending private context to public search.


The coordinator labels Wikipedia revision timestamps as last-revised dates rather than publication dates. Its domain-diversity count does not prove that sources are editorially independent. The Settings review queue can nominate both question families and individual variation choices for human evaluation; it never changes the catalogue or trains the model automatically.


## WikiPro biographical profile

Substantial public-person biography routes use the WikiPro profile shape: one canonical title, an identifying lead, a two-column facts table, four biography sections in order (background, career, major work/contributions, influence/legacy), and a final Sources and limitations section. The TOC links every H2. Facts and citations depend on retrieved evidence; unknown dates, affiliations, awards, and other fields must not be guessed. Short conversational answers and explicitly requested non-article formats remain separate from article routes.

The native bridge audits completed answers. Streaming tokens are forwarded immediately and are not held for format retry; the audit result is returned when the stream completes. Rewrite is disabled by default. It can be enabled only for non-streaming `/api/chat` or `/api/generate` requests with a WikiPro route by setting `SIFO_WIKIPRO_AUTO_RETRY=1` (also accepts `true`, `yes`, or `on`). The bridge then allows one full rewrite after a failed audit. If that retry also fails, the request returns an error. The current retry path does not automatically replace the failed answer with an extractive Wikipedia response or synthetic article. The audit checks structure, not factual accuracy or citation support.

## WikiPro table of contents for reference articles

Every H2 in a recognised WikiPro article is represented in the two-column TOC, in article order; the renderer does not cap it at three to six entries. Heading anchors use Unicode NFKC normalization and lowercase conversion, retain Unicode letters/numbers plus underscore, spaces and hyphens, remove punctuation, convert whitespace to hyphens, and use `section` if no characters remain. Duplicate IDs get suffixes `-1`, `-2`, and so on. Python, native audit, and browser renderer are tested against matching Unicode and duplicate-heading cases.

When it recognises a WikiPro article, Web Chat can rebuild a missing, malformed, incomplete, or out-of-order TOC from the real H2 headings. This is display-only: the original conversation Markdown remains unchanged. Generic responses and content that fails article recognition are not repaired. On wide screens the TOC floats right; at widths of 640 px or below it becomes full-width above the sections. Structural validation does not establish factual accuracy.

## Speed-first answers with WikiPro quality

The default Native Chat behaviour is **fast and direct first, detailed when the question deserves it**. The opening sentence should answer the newest question rather than introduce a long preamble or narrate internal planning.

- Simple facts and definitions: concise answer followed by only the context needed.
- Substantial knowledge questions: professional WikiPro reference article, with a clear lead, useful overview, structured sections, and sources/limitations.
- Current or disputed questions: direct summary supported by dated, retrieved evidence and clear qualifications.
- Programming and troubleshooting: concrete diagnosis or implementation first, followed by verification steps and an honest statement of what has or has not been tested.
- Follow-ups: retain the active topic and known project context; do not make the user repeat information already available.

Search is a tool for evidence, not a ritual. Use local reviewed knowledge first when enabled, and use bounded web research when freshness, explicit sourcing, or weak local coverage makes it necessary. Do not delay simple answers with unnecessary searches. Never invent citations or imply that snippets/pages were checked when they were not.

The model should distinguish facts, interpretation, and uncertainty. When only part of an answer is supported, provide that part immediately and identify the precise evidence gap. Match the user's language and requested depth. WikiPro article formatting applies to substantial reference articles, not to short conversational replies, translations, code-only responses, calculations, or copy-ready drafts.

Performance evaluation must measure time to first useful answer and end-to-end latency separately from pre-inference routing latency, alongside factual accuracy, source integrity, relevance, completeness, language quality, and format compliance. This is a documented target and acceptance contract, not a claim that every target is already achieved.
