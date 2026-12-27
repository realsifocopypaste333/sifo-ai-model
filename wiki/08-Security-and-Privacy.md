# Security and Privacy

## Local-first does not mean network-free

SIFO's native model inference is designed to run through a local process on your computer. However, several features need internet access:

- installation downloads the repository and the selected release assets;
- web, news and Wikipedia searches contact external search services;
- image, video and audio lookup contact public providers;
- opening an external source preview retrieves content from that public website.

A search query or request sent to an external provider is no longer a local-only operation. Review the relevant provider's terms and privacy policy when deciding whether to search for sensitive information.

## Default network binding

The service defaults to:

`127.0.0.1:11435`

This restricts access to the local machine under the normal loopback networking model. Keep this default for personal use.

The current service does not provide user authentication. Do not expose port 11435 directly to the public internet or an untrusted LAN. Remote access should only be considered behind an authenticated, appropriately secured reverse proxy and after reviewing the application threat model.

## Browser-local conversations and settings

The browser interface stores conversations and display preferences in that browser's local storage.

That means:
- conversations are not automatically synchronized between browsers or computers;
- conversation storage is separate from the SQLite model database;
- hiding a conversation does not delete it;
- a JSON backup can include active and hidden conversations;
- clearing browser site data may delete the locally stored conversations and preferences.

The server does not currently use browser-local conversations as cross-chat AI memory. The local model database stores model data and runtime records; it is not the same thing as browser conversation history.

## Attachments and uploaded content

Uploaded originals are stored locally in a dedicated SQLite attachment database, separate from the model tensor database. Files are stored in bounded chunks and linked to the conversation ID. The browser keeps attachment metadata in the conversation record; the binary file remains in SIFO's local SQLite store.

Supported text/document parsers extract text locally. The attachment content is treated as untrusted input and is included in the model prompt only when its attachment ID is explicitly referenced by the user message. The current text model receives extracted text; it does not automatically receive raw media bytes as a multimodal input.

Files are not sent to a cloud AI provider by the attachment subsystem. Web/media search is a separate feature and sends search queries to external providers when requested.

The browser's **Export chat backup** currently exports conversation data and attachment metadata/references, not the binary contents in `attachments.sqlite3`. Back up `attachments.sqlite3` separately when you need a complete copy of uploaded originals. Clearing browser site data can remove the conversation metadata while leaving the server-side attachment database intact.

The upload route checks the browser Origin when one is present, validates accepted file extensions and binary signatures, enforces request/file/conversation limits and scopes downloads/deletion to a conversation ID. The service still has no user authentication; keep the server bound to localhost and do not expose it directly to an untrusted network.

Uploaded content is untrusted. Do not execute attached programs, macros or scripts. File parsers are not a malware scanner, and accepted files should still be treated cautiously. See [Chat Attachments and Multimodal Input](16-Chat-Attachments-and-Multimodal-Input.md) for parser, quota and modality boundaries.

## Source previews and media

The source reader and media downloader apply URL validation, redirect checks, private/local-network blocking and response-size limits. They do not execute untrusted source-page scripts in the SIFO application itself.

A site can refuse inline display due to its own security headers, authentication, paywall or browser requirements. SIFO does not bypass those restrictions.

Temporary media files live in a separate expiring cache, not in the SQLite model database. The image archive is integrity-checked before it is made available.

## Installer and system boundaries

The documented installer runs as the normal user and installs SIFO in a user-owned environment. SIFO does not need to install, stop, restart or reconfigure an existing Ollama daemon. It also does not automatically alter Vulkan drivers or enable boot/login autostart.

The standard uninstaller preserves the SQLite model database and the separate `attachments.sqlite3` database, including uploaded originals and extracted text. The `--purge` option is destructive: after confirmation it deletes the SIFO data directory, including both databases and all stored attachments. Back up files you need before using purge.

## Reporting a vulnerability

Report security issues privately to the repository owner. Include the affected branch or revision, impact and a minimal reproduction. Do not include access tokens, passwords, private keys or personal data.

See the repository [Security Policy](../SECURITY.md).
