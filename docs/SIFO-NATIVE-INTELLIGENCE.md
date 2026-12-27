# SIFO Native Intelligence integration

This branch now contains a standalone adaptation of the completed native
intelligence capabilities in
[realsifo-copypaste333/sifo-super-chat](https://github.com/realsifocopypaste333/sifo-super-chat),
especially its `sifo-native-intelligence` skill, bounded workspace inspection,
and deterministic coding planner.

The source application is Django-based. The adaptation deliberately removes
its Django settings dependency and does not copy the web application's chat,
authentication, database, provider, or frontend layers into this model runtime.

## Integrated primitives

`src/sifo/intelligence.py` provides:

- Bounded repository file listing with an explicit source/text allowlist.
- Literal, case-insensitive source search with capped result count and context.
- Bounded source-file reads.
- Deny rules for secrets, databases, dependency directories, caches, build
  output, symbolic links, absolute paths, and path traversal.
- A deterministic, AI-free parser for a small set of project-creation intents.
  Parsing produces an intent only; it does not write files or execute commands.

The module has no Django, shell, network, model-provider, or write dependency.

The same primitives are exposed through the `sifo workspace` CLI:

```bash
sifo workspace list /path/to/repository --glob "*.py"
sifo workspace search /path/to/repository "SQLiteTensorStager" --glob "*.py"
sifo workspace read /path/to/repository src/sifo/runtime/olmo3_native.py --start-line 1 --end-line 80
```

All three commands are read-only. They do not invoke a shell or modify the
inspected repository.
It can be called by a future SIFO agent/tool adapter while keeping repository
inspection read-only and deterministic parsing separate from model inference.

## Relationship to id Tech 4

The intelligence layer is a SIFO-owned subsystem, not code added to the
upstream Doom 3 engine. The intended composition is:

1. SIFO Native OLMo runtime interprets user intent and produces candidate plans.
2. Native Intelligence grounds plans in bounded repository evidence.
3. The deterministic planner validates supported intent shapes without an
   LLM-generated shell command.
4. The SIFO resource budget and task scheduler provide bounded execution
   capacity for later agent/tool work.
5. id Tech 4 remains a source of reusable systems-engineering patterns; its
   legacy OpenGL renderer is not treated as a Vulkan compute backend.

No arbitrary command execution, automatic source modification, or autonomous
repository write is enabled by this integration.

## Validation

Run:

```bash
python -m pytest tests/test_intelligence.py
python -m pytest
```

The tests cover source listing/search/read, secret and dependency exclusion,
path traversal rejection, deterministic project-intent parsing, and rejection
of unsupported commands.

## Remaining integration work

- Add an explicit tool adapter to the SIFO inference/chat interface.
- Add an LSP client adapter only when its executable and protocol lifecycle can
  be managed without importing the Django application.
- Add an approval-gated execution layer before enabling any file mutation.
- Connect scheduler/resource reservations to agent jobs and report measured
  CPU/RAM use.
- Keep all write operations disabled until audit logging, approval, rollback,
  and regression tests are in place.

This is a tested foundational integration, not a claim that the full
SIFO-Super-Chat collaborator, complete IDE/LSP workflow, or autonomous coding
agent has been ported.
