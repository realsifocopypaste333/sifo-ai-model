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
