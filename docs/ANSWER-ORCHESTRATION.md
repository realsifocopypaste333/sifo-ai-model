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
