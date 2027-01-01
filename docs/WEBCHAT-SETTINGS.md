# Web Chat Settings — Implementation Reference

This document is the implementation-oriented companion to the [Settings and Configuration wiki chapter](../wiki/20-Settings-and-Configuration.md). Values are taken from the current browser chat and packaged launcher source.

## Front-end preference defaults

| Property | Default | Meaning |
|---|---|---|
| theme | midnight | Theme ID on the root document element |
| accent | lime | Accent ID on the root document element |
| font | system | Generic system stack or fontconfig family name |
| fontSize | 15 | Main conversation font size in CSS px |
| temperature | 0.7 | Sampling temperature |
| topP | 0.95 | Top-p sampling |
| tokens | 256 | Maximum new tokens |
| sidebarCollapsed | false | Desktop sidebar layout state |
| memoryEnabled | true | Whether saved-memory retrieval is requested |
| memoryReviewedOnly | true | Whether retrieval is limited to reviewed records |
| autoSaveChats | false | Opt-in capture of completed native chat turns |
| autoSaveSearchSources | false | Opt-in capture of eligible search metadata |

The Include extracted attachment text checkbox is intentionally not in the preference object. It is an action-level option read when a memory-save request is submitted and is not restored after page reload.

## Browser persistence

The current SIFO origin uses localStorage:

| Key | Data |
|---|---|
| sifo-webchat-prefs-v1 | Appearance, generation, memory toggles, desktop sidebar state |
| sifo-webchat-v1 | Browser conversation history and UI conversation records |

These are browser-profile values, not a server-wide user profile. Chat export downloads the conversation array as JSON and is not a backup of the SQLite model, attachment, or knowledge-memory stores.

## Appearance implementation

### Theme IDs

The 26 selector values are: midnight, dark, graphite, ocean, forest, sakura, light, system, dracula, nord, one-dark, monokai, github-dark, github-light, catppuccin-mocha, catppuccin-latte, rose-pine, everforest, tokyo-night, gruvbox-dark, gruvbox-light, solarized-dark, solarized-light, kanagawa, ayu-dark, and high-contrast.

The selected value is written to document.documentElement.dataset.theme. Palettes are defined in the webchat stylesheet.

### Accent IDs

The selector values are lime, blue, violet, orange, sky, rose, teal, cyan, pink, red, amber, emerald, and indigo. The selected value is written to document.documentElement.dataset.accent.

### Font endpoint

The browser starts with generic system, serif, and mono options, then requests GET /api/fonts from the same SIFO origin.

The server locates fc-list using PATH and runs:

~~~bash
fc-list --format '%{family}\n'
~~~

The process has a five-second timeout. The implementation splits comma-separated aliases, trims values, filters empty/overlong/unsupported-character names, deduplicates, and sorts case-insensitively. JSON includes available, source, families, and count. If fc-list is missing, fails, times out, or returns a non-zero status, available is false and families is empty. Generic choices remain available. A selected family that is no longer returned falls back to System default.

### Font-size scaling

The slider contract is min=13, max=48, step=1, default=15. Main root font size is set in CSS pixels. UI scale is calculated as:

~~~javascript
Math.min(1.5, Math.max(1, fontSize / 22))
~~~

It remains 1 through 22 px and increases above that, capped at 1.5. This is separate from browser zoom.

## Generation request mapping

For native chat, the browser sends POST /api/chat with:

- memory_enabled
- memory_reviewed_only
- options.temperature
- options.top_p
- options.num_predict

Current bounds:

| Field | Default | Clamp |
|---|---:|---:|
| temperature | 0.7 | 0–2 |
| top_p | 0.95 | 0.01–1 |
| num_predict | 256 | 1–1,024 |

The browser currently fixes its model identifier to sifo/olmo3:stage4. There is no model picker in Settings. The token control limits newly generated tokens; it is not a context-window selector.

For native /api/chat, the browser conversation_id is passed to the executor as a session key. SIFO retains only the exact token prefix already represented in the session KV cache and pre-fills the new suffix. A token mismatch, prompt compaction, missing session, or cache eviction safely falls back to a fresh prefill. The cache is process-local and bounded by SIFO_SESSION_KV_CACHE_MIB (default 256 MiB) and SIFO_SESSION_KV_CACHE_MAX_SESSIONS (default 8). Least-recently-used inactive sessions are evicted first; an active session larger than the byte budget is discarded after the current response. This cache holds transient KV state, not model weights or persistent conversation records.

### Known zero-temperature discrepancy

The request builder uses an expression equivalent to Number(input) || 0.7. Since JavaScript treats numeric zero as falsy, entering 0.0 causes the request to carry 0.7. The HTML input allows zero, but the request path does not preserve it. Fix this with a regression test before documenting exact-zero support as working.

## Knowledge-memory request mapping

| UI control | Request or behavior |
|---|---|
| Use saved knowledge in answers | memory_enabled boolean |
| Use reviewed knowledge only | memory_reviewed_only boolean |
| Auto-save completed AI chats | After a completed native turn, readable chat messages are submitted to the memory remember endpoint |
| Auto-save web, Wikipedia and media search results | Eligible result metadata is submitted to the memory ingest endpoint |
| Include extracted attachment text | Eligible attachment references/text are included in a memory remember action when checked |

Auto-capture options are off by default. Server-side trust rules determine whether new content is unverified and whether it is eligible for reviewed-only retrieval. Saving does not retrain model weights.

Manual saving reads the active conversation and includes readable user/assistant messages. Attachment references are optional based on the action checkbox. Memory search requests up to eight records. Review and delete require browser confirmation.

See [Continuous Learning and Knowledge Memory](CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md) for the full schema, trust rules, and retrieval pipeline.

## Installed service launcher variables

| Variable | Default | Validation/effect |
|---|---|---|
| SIFO_HOST | 127.0.0.1 | Native HTTP bind address |
| SIFO_PORT | 11435 | Native HTTP port |
| SIFO_BACKEND | vulkan | Accepted: vulkan only; `auto` and `cpu` are unsupported for model inference |
| SIFO_START_TIMEOUT | 120 | Positive integer; HTTP readiness wait |
| SIFO_REQUIRE_VULKAN | 0 | Legacy installer preflight flag; it does not enable a CPU inference fallback and must not be used to weaken the Vulkan-required runtime policy |

These settings are independent of browser localStorage. The service binds to loopback by default. Do not enable public-interface binding without a deliberate network-security design.

The packaged start helper uses ~/.local/share/sifo and passes that path to the service. Although the Python CLI derives its default data home from SIFO_HOME, exporting another SIFO_HOME alone does not relocate an installation managed by the packaged helpers.

## Source of truth

- Browser controls, defaults, event handlers, and localStorage keys: src/sifo/runtime/webchat.py
- /api/fonts implementation and route: src/sifo/runtime/ollama_native_bridge.py
- Native service CLI arguments and default data home: src/sifo/cli.py
- Installed service variables/start behavior: packaging/start.sh and packaging/status.sh
- Vulkan installer preflight: packaging/install.sh
