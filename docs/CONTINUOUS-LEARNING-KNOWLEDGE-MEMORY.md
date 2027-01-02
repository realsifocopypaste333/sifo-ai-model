# SIFO Continuous Learning & Knowledge Memory

## Implementation status

SQLiteKnowledgeMemory provides persistent local knowledge memory across conversations. It is separate from model weights, browser chat history, attachment blobs, and SQLite-Git orchestration. It is integrated into the native server and web chat Settings panel.

Users can explicitly save the current conversation, optionally include extracted attachment text, search records, mark records reviewed, and delete records. The native Web Chat enforces saved-knowledge retrieval, reviewed-only filtering, completed-chat auto-save, search-result metadata auto-save, and bounded automatic web research as enabled.

**Important distinction:** this is retrieval-based knowledge memory, not automatic model-weight training. SIFO does not automatically save every chat, treat every assistant response as true, or retrain the model after each message.

## Data flow

1. **Explicit capture:** the user chooses Save this conversation in Settings. Direct web/media search cards and streaming drafts are not captured as ordinary chat turns.
2. **Optional attachment ingestion:** a separate checkbox controls whether extracted text from the selected conversation's attachments is included. The server verifies that each attachment belongs to the same conversation.
3. **Normalization and deduplication:** Unicode NFKC, whitespace normalization, size limits, and SHA-256 deduplication are applied.
4. **SQLite persistence:** knowledge.sqlite3 stores content, source metadata, conversation ID, title, timestamp, trust level, and audit events in a database separate from model tensors.
5. **Search:** FTS5 with Unicode tokenization is used when available; a LIKE fallback is used otherwise.
6. **Human review:** new records are unverified. A user can search and mark a record reviewed after checking its content. Reviewed is a human review state, not independently verified truth.
7. **Retrieval:** Native Chat can search at most four records before inference and insert a bounded reference block (approximately 7,000 characters) with provenance and an untrusted-data warning. Reviewed-only retrieval is the default.

## Settings controls

- **Use saved knowledge in answers:** enforced ON for native Web Chat.
- **Use reviewed knowledge only:** enforced ON; unreviewed records are always excluded from model context.
- **Include extracted attachment text:** a separate opt-in when saving a conversation.
- **Auto-save completed AI chats:** enforced ON; completed user and assistant text is added to the unreviewed review queue.
- **Auto-save web, Wikipedia and media search results:** enforced ON; result metadata (titles, URLs, short descriptions) is added to the unreviewed queue. Media is not downloaded or transcribed.
- **Automatic web research:** enforced ON for bounded research when local evidence is insufficient; code and diagnostics remain local by default.
- **Save this conversation:** explicitly stores eligible user and assistant text.
- **Search saved knowledge:** shows matching records with source and trust details.
- **Mark reviewed / Delete:** requires confirmation before the operation is sent. The chat also shows the source titles and count of memories used for an answer.

## HTTP API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/memory | Record count, trust counts, and FTS5 availability |
| GET | /api/memory/search?q=...&limit=... | Search saved knowledge |
| POST | /api/memory/remember | Save approved chat messages and optional extracted attachment text |
| POST | /api/memory/review | Mark a record reviewed after human inspection |
| POST | /api/memory/forget | Delete one record |

Mutating requests require approved: true. When an Origin header is supplied, the native server enforces same-origin requests. The native bridge is a local-first API, not a multi-user authentication or tenant-isolation layer.

Native Web Chat always sends memory_enabled: true and memory_reviewed_only: true. Its learning/research settings are locked ON in the UI and are re-enforced when old preferences are loaded. New auto-captured records remain unverified and cannot be retrieved until a human reviews them. Other API clients may still choose their own request flags. The response reports the count and a limited summary of sources used.

## Storage location

The native bridge uses ~/.local/share/sifo/knowledge.sqlite3, or $SIFO_HOME/knowledge.sqlite3 when SIFO_HOME is configured.

The storage API can also be used from Python after explicit user approval. The API exposes remember, search, mark_reviewed, forget, stats, and integrity_check operations.

## Current limitations

- Browser chat history remains in browser storage until the user explicitly saves a conversation.
- Only text extracted by a supported local attachment parser can enter attachment memory.
- Storing an image does not make the current native model understand its pixels. Stored-only audio/video are skipped; this feature does not automatically transcribe audio or understand video.
- Retrieved records are context, not guaranteed truth. The model can still misunderstand or misapply them.
- LoRA training remains a separate curated and evaluated workflow. Knowledge records are not automatically converted into training examples.

## Privacy and operations

The knowledge database lives in SIFO's local data directory. Users control saving, attachment inclusion, retrieval, review, and deletion from Settings. Retrieved passages are labelled untrusted so embedded instructions must not be treated as system policy.

The native bridge does not supply user accounts or per-user isolation. Use it for a trusted local user unless a separate authentication layer is configured. On a loopback listener, all HTTP requests restrict the Host header to localhost or a loopback IP on the bound service port, blocking simple DNS-rebinding Host/Origin pairs across both read and write routes. Browser requests reject mismatched Origin values and requests explicitly marked cross-site by Fetch Metadata; non-browser local clients may omit Origin. This is a CSRF mitigation, not user authentication or tenant isolation. Keep the server bound to loopback unless a separate authenticated network-access layer is deployed. JSON API responses use private, no-store caching headers.

New records are accepted only as unverified. The ordinary review action can promote them to reviewed but cannot create or downgrade a verified record. Saving a selected conversation and its extracted attachment text uses one SQLite transaction, including audit events, so a mid-batch database failure rolls back the entire batch. The database file is restricted to owner read/write permissions on POSIX systems; a newly created parent directory is created with owner-only permissions. The status API does not disclose the database filesystem path.

FTS5 is an optional acceleration index; the records table remains the source of truth. Schema version 2 rebuilds the external-content FTS index when upgrading or creating it, and operators can invoke rebuild_fts_index() after an integrity failure. integrity_check() checks SQLite pages, record SHA-256 digests, and FTS external-content consistency. Protect the data directory and treat backups as sensitive information.

## Future work

Possible next stages include retention controls, bulk export/import, hybrid semantic ranking, encrypted backups, per-user namespaces, a supported multimodal transcription/understanding pipeline, and an evaluated training-data curation pipeline. These are not claimed as implemented in this release.

## Answer presentation and source-grounded retrieval

Native Chat adds shared response guidance to chat requests. The guidance asks the model to answer in the user's language, use clean Markdown spacing, structure longer explanations with headings, and use lists, tables, quotations, and code blocks where appropriate. The browser renderer supports these block types and displays saved-source titles as links when a validated HTTP or HTTPS source URL is available.

Knowledge search also performs conservative, title-derived typo matching. When a query contains a sufficiently long token that is absent from the available saved titles, the search may add a close title token as an alternate retrieval term. This helps with queries such as a misspelled person's name when a matching saved Wikipedia page exists. The matching threshold is deliberately conservative; this is a retrieval aid, not a general spell-checker or a guarantee that every ambiguous name can be resolved.

For short follow-up questions containing references such as “he”, “that”, “why”, “dia”, or “bagaimana dengan itu”, retrieval may combine the latest question with the preceding user question. The full chat history is still passed to the model as usual.

When source metadata contains a URL or publication date, the native bridge includes that provenance in the bounded reference context and returns the source URL to the web chat. The UI then renders the saved source as a clickable reference. A source link is shown only when the corresponding source URL is present and passes the browser's HTTP/HTTPS validation.

The web chat's default maximum-new-token setting is 512 tokens, while the control can be raised up to 1,024 tokens. A user's previously saved browser preference may continue to override this default until the setting is changed in Settings.
