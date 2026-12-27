# Web and Media Search

## Overview

SIFO includes direct search routes in its web chat. Search requests are handled by a deterministic search router and external providers; they are not sent to the model as ordinary chat prompts.

This separation is intentional:
- normal questions and conversation use the local SIFO model path;
- explicit web/news/media search commands use the relevant search route;
- search results are shown as separate chat entries;
- search content is not silently treated as model-generated knowledge.

Search requires outbound internet access. Search quality and availability depend on external providers, network conditions and provider policies.

## Supported search categories

| Category | Current behaviour |
|---|---|
| Web | Multi-angle lookup using subject queries, English Wikipedia, Fandom/Wikia, Grokipedia and official-source searches where results are available. |
| News | Direct news index lookup with publication/source metadata when supplied by the provider. |
| Wikipedia | English or Indonesian MediaWiki search API combined with web search. |
| Images | Download and validate unique public raster images, generate a manifest and build a verified 7z archive. |
| Video | Search for YouTube-oriented results and show official YouTube embeds/watch links. |
| Music and audio | Discover public results from supported providers and embed only approved provider players. |
| Game information | General web research for game titles, guides, release details, reviews and official pages. This is web search, not a dedicated game database. |

## Web and news pagination

Web/news results are presented in batches of up to 12 cards. The chat provides previous/next navigation when more results are available.

The DDGS search path tries its automatic backend first and can use combined Bing, Brave and Google fallbacks where available. Wikipedia lookup also uses the official MediaWiki search API. No provider is guaranteed to return results for every query.

## Wikipedia and page reading

English and Indonesian Wikipedia searches use the public MediaWiki Action API alongside web search. Article URLs are checked against the requested Wikipedia host and article namespace.

Selecting a web result can open a readable source preview inside the chat. The reader supports public HTML and common text/feed formats within response-size and URL restrictions. Where server-side extraction is unavailable, SIFO may offer a sandboxed live website view inside the chat.

SIFO does not bypass:
- sign-in requirements or paywalls;
- a site's access restrictions;
- X-Frame-Options or Content-Security-Policy frame controls;
- browser features unavailable inside a sandbox.

A page may therefore fail to display inline even when its original link is reachable in a normal browser.

## Image search

The current image workflow targets 201 unique original raster files. It validates public HTTPS URLs, redirect destinations, response type and size, deduplicates images with SHA-256 and records source information in a manifest.

The completed archive is not published until it has been extracted to a temporary location and its members have been checked against the original hashes. The gallery uses local media-cache URLs. The displayed gallery is paginated locally in batches of 24; the archive is kept as a complete collection rather than being rebuilt for each gallery page.

The cache is separate from the SQLite model database and expires under the media-cache policy. Image search is not a permanent photo library.

## Video search

Video results are YouTube-oriented. SIFO tries yt-dlp first, then uses independent search/index fallbacks such as DDGS, Invidious and Piped when available.

- Results are displayed in batches of up to 50.
- The current cap is up to 2,000 video results for a query and up to 2,000 video cards per conversation.
- YouTube embeds load when selected; SIFO does not replace the official player with a locally re-hosted video.

Fallback discovery does not mean every video provider is embeddable or every result is guaranteed to play.

## Music and audio search

Audio lookup searches supported public sources including YouTube, Odysee, Bilibili, PeerTube, Vimeo and Dailymotion where compatible results are available. Supported providers may supply their own embeds. Provider restrictions control playback and availability.

Audio results are paginated separately from video results. The current implementation displays 12 results per page and caps the searchable result window at 120.

## Reliability and trust

External providers can rate-limit requests, change response formats, return irrelevant results or become unavailable. A provider failure should be shown as a failure, not disguised as a successful empty search or an AI-invented result.

Search results are leads, not proof. Open the original source and evaluate its accuracy before relying on it. See [Security and Privacy](08-Security-and-Privacy.md) for network and page-reader boundaries.
