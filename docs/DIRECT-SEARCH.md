# Direct web and media search — SIFO Native

Explicit search commands are handled by SIFO's deterministic search router and
the native HTTP search endpoints. These requests do not enter the OLMo model
prompt or call the native inference executor. Normal conversation and
explanation questions still use the AI chat path.


## Installation of search components

Run the repository's top-level `./install.sh`; it delegates to
`packaging/install.sh`, which installs the `websearch` extra into SIFO's
private virtual environment and checks the required packages before finishing.
The extra includes DDGS, `yt-dlp[default,deno]`, requests, and py7zr.
The yt-dlp default extra supplies `yt-dlp-ejs`; its Deno extra supplies the
JavaScript runtime required for current YouTube extraction. The installer
checks DDGS, yt-dlp, yt-dlp-ejs, Deno, requests, and py7zr explicitly.

## Supported direct search types

| Request | Route | Providers / behavior |
|---|---|---|
| Web search | \`/api/web-search?type=web\` | Five parallel angles: exact subject, English Wikipedia, Fandom/Wikia, Grokipedia, and official sources; each uses DDGS automatic backend then Bing/Brave/Google combined fallback |
| News | \`/api/web-search?type=news\` | DDGS news index with published/source metadata when available |
| Wikipedia (English/Indonesian) | \`/api/web-search\` with a fixed \`site:*.wikipedia.org\` query | Official MediaWiki search API plus DDGS in parallel; either can supply results |
| Fandom/Wikia, Grokipedia, official references | \`/api/web-search\` with site/source filters | Independent web index results; a source may be unavailable or return no match |
| Images | \`/api/media-search?type=image\` | Validated public image downloads; target 201 unique files; 7z archive is verified before publication |
| Music/audio/podcasts | \`/api/media-search?type=audio\` | YouTube, Odysee, Bilibili, PeerTube, Vimeo and Dailymotion discovery with supported official players |
| Video | \`/api/media-search?type=video\` | YouTube-only result cards; yt-dlp primary, DDGS/Invidious/Piped discovery fallback; official YouTube embed and watch links |
| Game information | \`/api/web-search?type=web\` | General web research for game names, guides, release information, reviews and official pages; no special game database is claimed |

## Wikipedia source retrieval

Wikipedia search uses the fixed English or Indonesian MediaWiki Action API
endpoint in parallel with the metasearch index. Returned article URLs are
accepted only from the exact requested Wikipedia host and article namespace.
The Read Page action first attempts to fetch the public page; if that fails,
SIFO may request the rendered article fragment from MediaWiki's official
\`action=parse\` API. API-rendered text is identified as such and is not claimed
to be byte-for-byte original page HTML or the complete Wikipedia site chrome.

## Inline source reading and fallback

Clicking a web-search result title or its **Show article in chat** control
loads the readable page into the current SIFO conversation; it does not open
a new browser tab. Original-source links inside the sanitized reader are routed
through the same inline reader.

The reader uses browser-compatible request headers and supports HTML, XHTML,
plain text, JSON, XML, RSS and Atom responses within the existing response-size
limits. If server-side extraction is denied, returns no text, or the page
requires client-side JavaScript, the chat offers **Try live website inside
chat**. That view is a sandboxed browser frame and remains inside the chat.

A website may still refuse to render in an embedded frame through
X-Frame-Options or Content-Security-Policy frame-ancestors, require
sign-in/cookies, use a paywall, or depend on browser features unavailable in
a sandbox. SIFO does not bypass those site controls or execute untrusted page
scripts in the SIFO application itself. Such sources cannot be guaranteed to
open inline.

## Media result behavior

- Image search stores validated temporary copies under SIFO's media-search
  cache. The current gallery target is 201 unique images, each with bounded
  download size; the 7z archive must pass content verification. Collections
  are temporary and expire under the existing cache policy (approximately
  24 hours).
- Video search intentionally displays YouTube-only cards. Discovery fallbacks
  may find YouTube IDs but do not replace YouTube's official player. Pages hold
  up to 50 results and the existing conversation cap is 2,000 cards.
- Audio search is separate from video search and can display supported player
  sources from the providers listed above. Platform availability and embed
  restrictions remain controlled by those services.

## Reliability and safety

External search needs outbound network access. Providers may be unavailable,
rate-limit requests, change their response shape, or return no relevant
results. Direct search never silently falls back to model-generated search
results. Search failures are surfaced as errors so that a provider failure is
not misrepresented as a successful empty answer.

Page previews and downloaded media are subject to URL validation, redirect
checks, response-size limits, private-network blocking and cache limits.
Search results are leads; check the linked source before relying on a claim.


## Server-side enforcement for stale and third-party clients

The direct-search router is enforced twice. The browser routes searches to the
dedicated web/media endpoints for rich cards. As a second, authoritative guard,
the Ollama-compatible backend inspects only the newest user turn before model
resolution. Explicit search commands are dispatched to external providers even
when a client incorrectly posts them to \`/api/chat\` or \`/api/generate\`.
Direct search responses carry \`sifo.route=direct-search\` and
\`sifo.model_invoked=false\`. If a provider fails, the backend returns an
explicit HTTP error; it never retries the request through the native model.
This also protects stale browser bundles and third-party Ollama-compatible
clients. Ordinary questions and conversational statements remain on the AI
path.
