
### Guard hardening after first server-side review

- Added source-prefix and source-suffix routing ("Wikipedia: Ayumi Hamasaki",
  "Ayumi Hamasaki on Wikipedia") as direct lookups, alongside action-prefixed
  requests. Conversational statements mentioning a source remain normal chat.
- Removed source labels from the actual search subject before adding fixed
  domain restrictions, preventing "wikipedia", "Fandom", or "official website"
  from being accidentally searched as part of the artist/entity name.
- Added tests for source-only phrasing and Indonesian Wikipedia language
  selection. Server-side guard CI remains pending.



## 2026-12-28 — Server-side enforcement: search requests cannot fall through to AI

### Reproduced architecture gap

- The previous direct-search guarantee existed only in the browser. A stale
  browser bundle, another client using the Ollama-compatible endpoint, or a
  UI classifier mismatch could still POST an explicit search instruction to
  \`/api/chat\` or \`/api/generate\`, which would then resolve a model and invoke
  the native inference executor.
- Existing tests proved that \`/api/web-search\` and \`/api/media-search\` were
  separate from inference, but did not prove that a search command sent to the
  chat endpoint was intercepted before model resolution.

### Server-side fix

- Added a second deterministic search-intent classifier inside the native
  bridge. It inspects only the newest user turn, and recognizes explicit web,
  Wikipedia, news, game-information, image, video, and audio/music lookups in
  English and Indonesian.
- Intercept \`/api/chat\` and \`/api/generate\` before model resolution. Direct
  search is served from the existing web/media provider functions and
  formatted into the appropriate Ollama-compatible response shape.
- A direct result includes \`sifo.route=direct-search\` and
  \`sifo.model_invoked=false\`, so clients can distinguish search from
  inference. A provider failure returns HTTP 502 and never invokes the model.
- Added endpoint-level regression tests using a deliberately invalid model
  name. These tests can pass only when the server handles the search before
  asking the SIFO model registry to resolve the model. They also assert the
  inference executor was never called.
- Normal explanatory and conversational requests are tested to stay out of
  the direct-search route.

### Verification

- Server-side intent matrix and endpoint-isolation tests: pending CI.
- Full Python suite, shell checks, lint, and OLMo3 reference parity: pending CI.


## 2026-12-28 — Expanded direct search and Wikipedia source fallback


### CI attempt 1 — commit 1630f964eec8bc001243ee9c0b90b17a8bae592a

- Shell syntax, Python \`compileall\`, Ruff: **PASS**.
- Pytest: **FAILED** — 177 passed, 1 failed, 1 skipped. The one failure was
  the existing regression case \`find anime videos on YouTube\`: the direct
  media query cleaner removed the platform name but left the preposition
  \`on\`, producing \`anime on\` instead of \`anime\`.
- Corrective action: remove \`on\` and \`in\` together with other instruction
  words during direct media-query normalization. The regression test already
  covers the exact example and remains in the suite.
- OLMo3 reference parity for this attempt: pending when this record was written.


### Reproduced failures

- The English Wikipedia suffix form worked, but "find Ayumi Hamasaki from Wikipedia" and "cari Ayumi Hamasaki di Wikipedia" did not route directly.
- "find Ayumi Hamasaki" and "find games about Ayumi Hamasaki" fell through to model inference.
- "find songs by Ayumi Hamasaki" left the preposition "by" in the provider query.
- Wikipedia search depended on DDGS results and had no official MediaWiki API fallback. Wikipedia Read Page also lacked an API fallback when public HTML retrieval failed.

### Fixes committed

- Expanded deterministic direct routing for explicit find/search actions, Wikipedia (English and Indonesian phrasing), Fandom/Wikia, Grokipedia, official sources, web/news, game information, audio/music, images, and videos. Conversational statements and explanatory questions remain in the AI path.
- Cleaned media query subjects, including prepositions such as "by", and preserved platform-specific media result handling.
- Run the official MediaWiki search API alongside DDGS for Wikipedia-filtered requests; either source can produce usable results if the other fails.
- Added an official MediaWiki article-parse fallback to direct Wikipedia source-page previews, clearly identified as API-rendered article text.
- Added regression tests asserting that all direct paths avoid the native model executor.

### Verification

- JavaScript parsing and routing matrix: pending commit-specific CI.
- Wikipedia API search and article-preview fallback tests: pending commit-specific CI.
- Full SIFO test suite and OLMo3 parity: pending commit-specific CI.


# SIFO Native AI — Reliability and Git Audit Log

This file is the version-controlled audit trail for implementation changes,
reproductions, failed checks, fixes, and successful verification. The matching
GitHub Actions run is the authoritative CI record for each commit.

## 2026-12-27 — Direct Wikipedia search and truthful Stop behavior

### Reproduced failures

- **Failed intent routing:** the literal request "in ayumi hamasaki in wikipedia"
  did not match the direct web/media search classifier. The browser therefore
  fell through to POST /api/chat and invoked the native model.
- **Unconfirmed stop state:** the Stop handler sent /api/cancel, then aborted
  the browser's chat fetch regardless of whether the native runtime accepted
  the cancellation. A failed or racing cancellation could consequently be shown
  to the user as "Generation stopped" while inference was still active.
- **Early-stop race:** /api/cancel only recognized an ID after the chat
  handler had registered it. A very fast Stop action could arrive first, receive
  cancelled: false, and fail to signal the request when it subsequently began.

### Fixes committed

- Route explicit Wikipedia suffix/prefix forms, including
  "in ayumi hamasaki in wikipedia", to the independent web-search endpoint
  with a site:en.wikipedia.org filter. These messages are marked as direct
  searches and are excluded from the native model prompt.
- Keep browser-side abort for direct provider searches only. For AI requests,
  wait for the native /api/cancel acknowledgement and keep the chat response
  open until the runtime exits its cooperative cancellation path. If the
  runtime does not accept the request, the UI no longer claims that generation
  stopped.
- Reserve a bounded, short-lived cancellation event when Stop arrives before
  request registration, then reuse that event when the matching chat request
  enters the native bridge. The native OLMo executor receives the event and the
  graph checks it at safe token/prefill boundaries.
- Add regression tests for the exact Wikipedia wording, common Wikipedia
  variants, AI prompt exclusion, acknowledged Stop behavior, and cancellation
  arriving before request registration.

### Test/verification record

| Check | Result |
|---|---|
| Pre-fix reproduction of Wikipedia classifier | **FAILED** — classifier returned no direct-search intent |
| Pre-fix Stop semantics | **FAILED** — browser fetch was aborted without requiring server acknowledgement |
| Python unit tests for new cases | Pending commit-specific GitHub Actions |
| JavaScript syntax check for embedded UI | Pending commit-specific GitHub Actions |
| Full CI and OLMo3 reference parity | Pending commit-specific GitHub Actions |
| Runtime verification on the target Debian/Vulkan host | Not run in this GitHub-only environment |


### CI attempt 1 — commit 261715251b243b1a349687fec98f3d38c4bae526

- Shell syntax validation: **PASS**.
- Python `compileall`: **PASS**.
- Ruff checks: **PASS**.
- Pytest: **FAILED** — 170 passed, 1 failed, 1 skipped. The one failure was
  in the newly added Stop UI test: its source-boundary lookup expected a
  newline/indentation substring that did not match the embedded script. The
  failure was in the test harness, not the Stop implementation or Wikipedia
  classifier.
- Corrective action: locate the next function by its stable function name
  instead of matching surrounding whitespace. This test-only correction is
  committed separately so the failed CI run remains preserved in Actions.
- OLMo3 reference parity for this attempt: still in progress at the time of
  this audit update.


### Commit-specific CI history

| Commit | GitHub Actions run | Python job | OLMo3 parity | Overall |
|---|---|---|---|---|
| `261715251b243b1a349687fec98f3d38c4bae526` | [Run #614](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52140977372) | **FAILED** — 170 passed, 1 failed, 1 skipped; Stop test harness delimiter | **PASS** — 1 passed | **FAILED** |
| `0cab497c8b67601c6a59a427ae00e317dd1a27fe` | [Run #615](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52141281434) | **PASS** — 171 passed, 1 skipped | **PASS** — 1 passed | **SUCCESS** |

Additional verified checks on the fixed commit:

- Shell-script syntax validation: **PASS**.
- Python `compileall`: **PASS**.
- Ruff correctness checks: **PASS**.
- Embedded chat JavaScript syntax: **PASS**.
- Direct-search classifier smoke test for four Wikipedia phrasings: **PASS**.
- No inference hardware/runtime test was performed on the user's Debian/Vulkan machine. CI success does not establish that a deployed service has been restarted or that the browser has loaded this commit yet.


### CI attempt 2 — commit eb5ca960da5800085ba986cf18525bdd77624c00

- Shell syntax, Python \`compileall\`, Ruff: **PASS**.
- Pytest: **FAILED** — 177 passed, 1 failed, 1 skipped. The first media
  preposition correction passed, but the existing Indonesian news command
  still retained the intent word \`berita\` in \`cari berita SQLite\`.
- Root cause: news commands take the source/news subject-normalization branch,
  not the generic web-search branch. The first follow-up targeted the wrong
  branch; an additional smoke check found \`latest\` also remained there.
- Corrective action: strip \`news\`, \`berita\`, \`headlines\`, \`latest\`,
  \`terbaru\`, and \`terkini\` from the source/news subject before dispatch.
- OLMo3 reference parity for this attempt: pending when this entry was created.


### Commit-specific CI history — expanded direct search

| Commit | Actions run | Python tests | OLMo3 parity | Overall |
|---|---|---|---|---|
| \`1630f964eec8bc001243ee9c0b90b17a8bae592a\` | [Run #617](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52146786108) | **FAILED** — 177 passed, 1 failed, 1 skipped; preposition "on" remained in a YouTube video query | Pending at first audit update; subsequently **PASS** — 1 passed | **FAILED** |
| \`eb5ca960da5800085ba986cf18525bdd77624c00\` | [Run #618](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52147011999) | **FAILED** — 177 passed, 1 failed, 1 skipped; Indonesian news intent words were not fully removed from the query | **PASS** — 1 passed | **FAILED** |
| \`34f0418523a9f3052313ea37d910e708de46ef75\` | [Run #619](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52147363206) | **PASS** — 178 passed, 1 skipped | **PASS** — 1 passed | **SUCCESS** |

The final green run also confirms shell syntax, \`compileall\`, and Ruff checks
for this commit. The external MediaWiki endpoint itself is covered by mocked
API contract tests; live Wikipedia availability and actual Debian/Vulkan host
runtime remain deployment checks.


### CI verification — server-enforced direct-search guard

- Commit: \`f9d6bb5fe3911b43f8675243fc9720a35b4a5732\`
- GitHub Actions [run #624](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52149258132): **SUCCESS**.
- Python job: **183 passed, 1 skipped**; shell validation, compileall and Ruff all passed.
- OLMo3 reference-parity job: **1 passed**.
- Endpoint isolation tests prove \`/api/chat\` and \`/api/generate\` route explicit searches before model resolution, even when the request supplies an invalid model name. The injected inference executor remains uncalled.
- Provider failure is returned as HTTP 502 with \`model_invoked=false\`; there is no hidden AI fallback.
- Branch comparison: \`sifo-native-ai-002\` is ahead of \`master\` and behind by zero commits. \`master\` and the model database/weights were not modified.

### Git and privacy policy

- Source changes, tests, this audit trail, and all CI outcomes are tied to
  immutable commit SHAs. Failed and successful CI attempts remain visible in
  the repository's GitHub Actions history and are recorded here when audited.
- User chat text, private conversations, and arbitrary live search queries are
  not pushed into the source repository. They remain in the chat UI's local
  conversation store; source control is not used as a public user-activity log.
- Changes remain on sifo-native-ai-002; master and model database/weights
  are not modified.
