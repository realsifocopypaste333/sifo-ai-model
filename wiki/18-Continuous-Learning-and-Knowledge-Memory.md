# Continuous Learning and Knowledge Memory

SIFO's Native Chat can use an explicit, persistent SQLite knowledge memory across conversations. This feature makes previously approved notes and extracted document text available to later questions without modifying model weights.

## What happens

1. The user opens Settings and explicitly saves the current conversation.
2. The user may separately opt in to including extracted text from attachments belonging to that conversation.
3. SIFO normalizes and deduplicates each text record using SHA-256, then stores it in knowledge.sqlite3.
4. New records start as unverified. The user can search the memory and mark a record reviewed after checking it.
5. When memory retrieval is enabled, Native Chat searches saved records before inference. Reviewed-only retrieval is the default. Results are limited and labelled as untrusted reference data.

## Settings controls

- **Use saved knowledge in answers:** enables or disables memory retrieval for chat requests.
- **Use reviewed knowledge only:** checked by default; prevents unreviewed chat and document content from entering the model context.
- **Include extracted attachment text:** separate opt-in when saving a conversation.
- **Save this conversation:** stores eligible user and assistant messages only after a deliberate click.
- **Search saved knowledge:** searches the shared local memory and displays source and trust details.
- **Mark reviewed / Delete:** promotes an item after user confirmation or deletes it after confirmation.

## Native API

| Method | Route | Description |
|---|---|---|
| GET | /api/memory | Memory statistics |
| GET | /api/memory/search?q=... | Search records |
| POST | /api/memory/remember | Save approved chat and optional extracted attachment text |
| POST | /api/memory/review | Mark a record reviewed |
| POST | /api/memory/forget | Delete a record |

Mutating API requests require approved: true. The native bridge uses same-origin checks when an Origin header is present. The bridge is a local-first service, not a multi-user identity system.

The chat API opts into retrieval with memory_enabled: true. The reviewed-only default can be made explicit with memory_reviewed_only: true; setting it to false deliberately includes unreviewed records. The response includes the number and summary of reference sources used.

## What it does not do

- It does not save every chat automatically.
- It does not assume every assistant answer is true.
- It does not understand image pixels, transcribe audio, or interpret video merely because the original files are stored. Only extracted text is eligible for attachment ingestion.
- It does not retrain the native model's weights. LoRA training remains a separate, curated and evaluated process.
- It does not provide multi-user authorization or tenant separation.

See the technical implementation guide in ../docs/CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md for the storage API, bounds, trust model, and operational considerations.
