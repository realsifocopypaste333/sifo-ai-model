# Settings and Configuration

> **Mandatory inference backend policy:** Prefer a compatible physical Vulkan GPU whenever one is available. If no compatible physical Vulkan GPU is available, automatically use Mesa Lavapipe/llvmpipe (software Vulkan) as the required runtime fallback. If neither physical Vulkan nor Mesa software Vulkan can initialize or execute safely, fail closed with a clear actionable error. CPU model arithmetic/inference is forbidden; CPU may perform SQLite/file I/O, bounded host-RAM staging, tokenization/control flow, API handling, and independent reference tests. Low VRAM, cache admission failure, allocation failure, unsupported operators, benchmark results, or runtime errors are not reasons to silently switch model arithmetic to CPU.

This chapter documents settings available in the current SIFO browser chat and environment variables read by the installed Linux service launcher. It describes shipped behavior and known limits, not planned features.

## Opening Settings

Start SIFO and open the local chat URL. Select the gear icon in the upper-right chat header. The Settings panel opens on the right; on narrow screens, scroll inside it to reach lower sections. Changes apply immediately; there is no Save button. Close the panel with × or by selecting the shaded backdrop.

The panel contains Appearance, AI Generation, and Continuous Learning & Knowledge Memory. A Privacy & Data note explains capture and review defaults.

## 1. Appearance

### Theme

Theme applies a full palette to the chat: background, sidebar, panels, borders, text, muted text, input surfaces, and theme accent. There are 26 themes:

| Group | Themes |
|---|---|
| SIFO classics | Midnight (default), Classic dark, Graphite, Ocean, Forest, Sakura, Light, Follow system |
| Popular editor themes | Dracula, Nord, One Dark, Monokai, GitHub Dark, GitHub Light |
| Pastel and nature | Catppuccin Mocha, Catppuccin Latte, Rosé Pine, Everforest |
| Night, retro and classic palettes | Tokyo Night, Gruvbox Dark, Gruvbox Light, Solarized Dark, Solarized Light, Kanagawa, Ayu Dark, High Contrast Black |

Follow system follows the browser/operating-system color-scheme preference. Light palettes suit bright environments; dark palettes are often more comfortable in low light. A SIFO theme does not change the GNU/Linux desktop theme or other applications.

### Accent color

Accent color changes highlights such as selected controls, focus outlines, buttons, and activity indicators. It is independent from the main theme palette. Choices: Lime (default), Blue, Violet, Orange, Sky, Rose, Teal, Cyan, Pink, Red, Amber, Emerald, and Indigo. The accent control overrides a theme's accent without replacing its background and text palette.

### Font family

Initial generic choices are System default (GNU/Linux), Generic serif, and Generic monospace. SIFO then calls the same-origin /api/fonts endpoint. On GNU/Linux the server runs fontconfig's fc-list command and returns installed font-family names. The list can include distribution, desktop-environment, and user-installed fonts; these are not fonts bundled with SIFO.

The selected family applies to the chat UI through CSS. It does not install fonts or change system-wide font configuration.

If fonts are missing, check:

~~~bash
command -v fc-list
fc-list --format '%{family}\n' | sort -u | head -30
~~~

On Debian, install fontconfig if needed:

~~~bash
sudo apt update
sudo apt install -y fontconfig
~~~

Refresh the SIFO tab after installing fonts. The list is requested again when the page loads. If fontconfig is unavailable, the three generic choices remain usable.

### Font size

The slider runs from 13 px to 48 px in 1 px steps; default is 15 px. It sets the main conversation font size. Smaller UI labels and controls also scale when the selected size rises above 22 px, up to 1.5×. It does not change browser zoom, screen resolution, or GNU/Linux desktop font size.

A useful starting range is 15–18 px. Very large text reduces words per line and increases scrolling.

### Sidebar and layout

The menu button collapses or restores the desktop sidebar. Desktop collapsed state is saved in browser preferences. On narrow screens the sidebar opens as a temporary overlay. Chat width is responsive and internally capped; there is no user-facing content-width slider.

## 2. AI Generation

These controls are sent with new native chat requests. They do not modify model weights, fine-tune the model, or rewrite an existing answer.

| Control | Default | UI range | Step |
|---|---:|---:|---:|
| Temperature | 0.7 | 0.0–2.0 | 0.1 |
| Maximum new tokens | 256 | 1–1,024 | 16 |
| Top-p | 0.95 | 0.01–1.00 | 0.05 |

**Temperature** influences sampling variation. Lower values generally make token selection more conservative; higher values generally allow more variation. It is not a correctness guarantee or a general quality control.

**Known implementation caveat:** the browser request builder uses a JavaScript truthy fallback. Numeric zero is falsy, so entering exactly 0.0 currently sends the default 0.7. Until the request handling is corrected, use a small positive value for low temperature. The UI still displays 0.0 as its lower bound.

**Maximum new tokens** limits newly generated tokens for one answer. It is not the total prompt-plus-answer context window and does not change model context capacity. The UI maximum is 1,024. Larger values can allow longer answers and take more time; runtime or end-of-turn conditions can still stop output earlier.

**Top-p** limits the sampling candidate set by cumulative probability. Lower values narrow the candidate set; values closer to 1.0 retain more candidates.

Start with defaults and change one setting at a time. For more consistent wording, try a lower positive temperature. For more varied brainstorming, increase it gradually. For longer explanations, increase Maximum new tokens while remembering the 1,024-token cap.

The browser currently identifies the native model as sifo/olmo3:stage4. There is no model selector in this Settings panel.

## 3. Continuous Learning & Knowledge Memory

Knowledge Memory is a local SQLite retrieval store shared across Native Chat conversations. It is not automatic weight training: saving a record does not fine-tune OLMo 3 or update model parameters.

| Control | Default | Effect |
|---|---|---|
| Use saved knowledge in answers | On | Retrieves matching saved notes as reference context before native inference. Off disables retrieval for new requests; it does not delete records. |
| Use reviewed knowledge only | On | Restricts eligible retrieval to records marked reviewed. Off may allow unreviewed records to be considered. |
| Auto-save completed AI chats | Off | Adds completed native chat text to the unreviewed memory queue after a turn finishes. |
| Auto-save web, Wikipedia and media search results | Off | Queues eligible metadata such as titles, URLs, and short descriptions. It does not download or transcribe video/audio. |
| Include extracted attachment text | Off | Includes readable extracted attachment text when a conversation is saved. |

Use saved knowledge in answers is enabled by default. Disable it to stop retrieval for new requests; stored records remain. Use reviewed knowledge only is also enabled by default and is the safer setting: only records that passed review can be retrieved. Turning it off can allow unreviewed, inaccurate, incomplete, outdated, or adversarial material to be considered.

Both auto-save options are off by default. Enabling them is an explicit choice to capture information into the local review queue; newly captured content is not automatically trusted. Auto-save for web/Wikipedia/media stores eligible result metadata only, not downloaded or transcribed media.

Include extracted attachment text is an action-level checkbox, not a persistent preference. It is not restored after page reload. It includes only readable text already extracted by an existing parser; it does not enable OCR, image understanding, audio transcription, or video understanding.

Available actions:
- **Save this conversation to shared memory** saves readable user/assistant messages from the active conversation. Extracted attachment text can be included with the checkbox above.
- **Search saved knowledge** searches local SQLite memory and shows up to eight matching records.
- **Mark reviewed** asks for confirmation before changing an unreviewed record to reviewed.
- **Delete this memory** asks for confirmation and removes that record. The UI cannot undo this deletion.

The status line shows total saved records, records awaiting review, the active search backend (FTS5 or SQLite fallback), and local SQLite storage. A conservative configuration is to keep retrieval and reviewed-only enabled and leave both auto-save options off until automatic capture is intentionally needed. See [Continuous Learning and Knowledge Memory](18-Continuous-Learning-and-Knowledge-Memory.md) for the full consent and trust lifecycle.

## 4. Browser storage and privacy

The UI stores two separate values in browser localStorage:

| Key | Contents |
|---|---|
| sifo-webchat-prefs-v1 | Appearance, generation, memory toggles, and desktop sidebar state |
| sifo-webchat-v1 | Browser conversation history and UI conversation records |

These values belong to the current browser profile and SIFO origin. They are not synchronized automatically to another browser or computer. Clearing site data can remove preferences and local conversation history.

**Export chats** downloads browser conversations as JSON. It is not a complete SIFO backup and does not replace backups of the SQLite model, attachment, or knowledge-memory databases.

To reset only preferences, open the browser developer console on the SIFO page and run:

~~~javascript
localStorage.removeItem("sifo-webchat-prefs-v1");
location.reload();
~~~

Do not remove sifo-webchat-v1 unless you intentionally want to delete that browser's local chat history. Resetting preferences does not delete records already stored in SIFO SQLite memory.

Preferences are stored in localStorage and are not encrypted by this UI layer. Protect your Linux account and browser profile; avoid untrusted shared browser profiles for private conversations.

## 5. Linux service launcher settings

These environment variables are separate from browser Settings. Installed helpers read:

| Variable | Default | Purpose |
|---|---|---|
| SIFO_HOST | 127.0.0.1 | HTTP bind address |
| SIFO_PORT | 11435 | HTTP port |
| SIFO_BACKEND | vulkan | Required model-inference backend. `auto` and `cpu` are unsupported; physical Vulkan GPU first, Mesa software Vulkan only when no compatible physical GPU exists. |
| SIFO_START_TIMEOUT | 120 | Positive integer seconds to wait for HTTP readiness |
| SIFO_REQUIRE_VULKAN | 0 | Legacy installer preflight flag. It does not authorize CPU inference or override the mandatory Vulkan policy. |

Examples:

~~~bash
SIFO_PORT=11436 sifo-start
SIFO_REQUIRE_VULKAN=1 ./install.sh
~~~

Backend meaning: **vulkan** is the only supported model-inference backend. SIFO prefers a compatible physical Vulkan GPU and uses Mesa Lavapipe/llvmpipe only when no compatible physical GPU exists. If neither Vulkan path can safely execute the workload, inference fails closed. `auto` and `cpu` are unsupported and must not be used as inference selectors.

The service binds to 127.0.0.1 by default. Do not bind to 0.0.0.0 or another externally reachable interface without deliberately configuring authentication, firewalling, TLS, or a protected reverse proxy. SIFO is primarily designed for local use.

SIFO_START_TIMEOUT changes how long the helper waits, not model speed or generation limits. If SIFO is already running, sifo-start may report the existing process. Stop it before restarting with another host, port, or backend.

### Data directory caveat

The packaged installer and installed service helper currently use:

~~~text
~/.local/share/sifo
~~~

The Python CLI derives its default data home from SIFO_HOME, but the installed sifo-start helper passes the installer's default directory explicitly. Exporting a different SIFO_HOME alone therefore does not relocate an already-installed packaged service or its model database. Do not move the data directory manually without coordinating the launcher, database path, PID/log paths, and permissions.

## 6. Troubleshooting

**Theme/font changes do not appear:** confirm the change was made on the SIFO page, refresh the tab, and check that the selected font is still installed.

**System fonts are missing:**

~~~bash
command -v fc-list
fc-list --format '%{family}\n' | sort -u | head -30
curl -fsS http://127.0.0.1:11435/api/fonts
~~~

Use your configured port if it is not 11435.

**Browser storage is full:** use Export chats to save a JSON copy. Browser localStorage is finite and separate from SQLite attachment and knowledge-memory storage.

**Service does not start after changing variables:** check variable spelling, ensure the port is free, stop the old process, then inspect:

~~~bash
sifo-status
sifo-logs --lines 200
~~~

See [Installation and Operations](03-Installation-and-Operations.md) and [Troubleshooting](11-Troubleshooting.md) for service diagnostics.
