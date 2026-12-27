# Chat Attachments and Multimodal Input

## Product requirement

**SIFO chat should work with a user's files, not only typed text.**

The intended experience is a conversation where a user can attach one or more files, ask a question about them and keep the relevant file context associated with that conversation. The target includes documents, spreadsheets, images, audio, video, source code and other common data formats.

This is a first-class part of SIFO's chat experience. **A first attachment implementation is now available in this branch**, including multi-file selection, drag-and-drop, a local upload API, SQLite-chunked storage, document extraction, media previews and deletion. The complete multimodal vision/audio/video experience is still under development.

## Current chat experience

Implemented in this branch:

- An **Attach files** control beside the message composer.
- Drag-and-drop and a standard multi-file picker.
- Up to 8 files per upload request, 32 MiB per file, 60 MiB total selected per batch, 12 files per conversation and 128 MiB stored per conversation.
- File names, sizes and extraction status displayed in the conversation.
- Local SQLite-backed storage in a separate `attachments.sqlite3` database, with original files stored in bounded chunks and SHA-256 hashes.
- Text extraction for supported plain-text/code files, CSV/TSV, PDF, DOCX, ODT, RTF, XLSX and PPTX files.
- Extracted document text included in the native chat request as explicitly labelled untrusted attachment content.
- Image, audio and video previews using the browser's native media elements; users can download or delete stored attachments.

Still to build:

- Upload progress percentages and cancellation during an active upload.
- Dedicated PDF page previews and OCR for scanned documents.
- More advanced spreadsheet/presentation structure and source references.
- Image OCR and SIFO-native vision model understanding.
- Local audio transcription and native audio understanding.
- Video keyframe extraction, audio-track transcription and timestamp-aware answers.

The UI must not imply that an attachment was understood simply because the upload completed. Uploading, parsing and AI analysis are separate stages.

## File types and intended processing

The formats below are targets for a staged implementation. Exact formats must be confirmed by real parsers, tests and supported model adapters.

| Input category | Examples | Intended processing |
|---|---|---|
| Documents | PDF, DOCX, ODT, RTF, TXT, Markdown | Extract text, headings, page boundaries and document metadata. Preserve page references where possible. |
| Spreadsheets | XLSX, CSV and other validated tabular formats | Extract sheet names, tables, cell values and relevant structure. Avoid flattening large sheets into one unbounded prompt. |
| Presentations | PPTX and supported slide formats | Extract slide text, notes and slide order; render previews only through a safe local parser/rendering pipeline. |
| Images | PNG, JPEG, WebP and other explicitly supported raster formats | Image preview, metadata inspection, OCR and, when available, native vision-model analysis. |
| Audio | WAV, MP3, FLAC, M4A, OGG and supported media audio tracks | Local audio decoding and speech transcription; later, audio-native understanding where a compatible model exists. Preserve timestamps and speaker labels only when the selected processor can provide them reliably. |
| Video | MP4, MKV, WebM, MOV and supported formats | Metadata extraction, thumbnails, selected keyframes, audio extraction and timestamped transcription. Video analysis should use bounded sampling, not blindly place every frame into a prompt. |
| Source code and structured data | Python, JavaScript, C/C++, Rust, JSON, XML, YAML, logs | Safe text extraction, syntax-aware previews and code/document context. Never execute an uploaded file merely because it was attached. |
| Archives | ZIP and other explicitly approved archive formats | Optional future inspection with strict path, entry-count, expanded-size and compression-ratio limits. Never extract arbitrary archives without safeguards. |

A file extension is not proof of file content. The upload service inspects signatures for binary formats and validates the accepted extension list rather than trusting the name supplied by the browser. Current limits are enforced by the server, not only by the browser.

## Intended local processing pipeline

~~~text
User selects or drops files
          |
          v
SIFO upload endpoint
          |
          v
Type, size, quota and signature validation
          |
          v
SQLite-managed attachment catalog
          |
          v
Isolated local extraction / preprocessing
    |          |          |          |
 documents   images      audio      video
    |          |          |          |
 text/tables  OCR/vision  transcript  keyframes + audio
              |          |          /
             v
    Attachment manifest + hashes
             |
             v
 Conversation-scoped context builder
             |
             v
 Compatible SIFO model adapter
             |
             v
 Answer with attachment/page/time references
~~~

The upload service, parser layer and model runtime must have separate responsibilities. Parsing a PDF does not require a vision model. OCR does not prove that a vision model is available. Transcribing audio does not mean the chat model natively understands audio. The context builder should pass only the relevant extracted or transformed content to a model that supports that task.

## How this fits the SQLite-first architecture

Attachments should be managed by SIFO, not silently copied into an external chat service.

The intended design is a dedicated attachment subsystem with:
- a SQLite catalog for file identity, conversation/message references, detected type, size, hash, provenance, parser version, processing state and retention policy;
- bounded, independently addressable file chunks or content-addressed objects for large binaries;
- checksums for the original file and every derived artifact;
- manifests for extracted text, tables, page locations, OCR output, transcripts, video keyframes and thumbnails;
- explicit relationships between the original upload and its derived representations;
- retention, export and deletion operations that remove both metadata and stored content.

Large uploads should not be mixed into the model tensor tables. A dedicated attachment database or storage namespace can remain SQLite-managed while keeping model weights, user files and temporary processing artifacts logically separate. The physical storage strategy must be selected and benchmarked before implementation.

The design should support resuming interrupted uploads and cleaning up abandoned temporary chunks without publishing an incomplete attachment as ready.

## Model compatibility matters

The current OLMo 3 reference model is a text-generation model. It does not natively accept arbitrary PDF, spreadsheet, image, audio or video files as raw multimodal inputs.

A staged attachment feature can still make useful document content available through local text extraction. Other input types require additional processing or compatible models:

- Documents and code can be parsed into bounded text and structured context.
- Images require OCR and/or a compatible vision model for visual understanding.
- Audio requires transcription or a compatible audio model.
- Video requires frame selection, optional audio transcription and a model capable of interpreting the resulting visual/audio context.

Future vision, speech, audio and multimodal models must be imported and executed through SIFO's own validated model adapters if they are to become SIFO-native capabilities. A third-party API must never be used as a silent fallback.

## Security, privacy and reliability requirements

Uploaded files are untrusted input. The implementation must:

1. Enforce configurable per-file, per-message, per-user and total-storage limits.
2. Validate file signatures, MIME types, extensions and parser support.
3. Reject executable content and never execute scripts, macros or code from an attachment.
4. Parse documents and archives in a restricted worker with time, memory, CPU and output limits.
5. Defend against path traversal, symlink escapes, decompression bombs, malformed files and parser exploits.
6. Limit page counts, sheet sizes, archive entry counts, video duration, frame extraction and transcription workload.
7. Keep temporary files in an isolated workspace and clean them up after success, cancellation or failure.
8. Hash originals and derived files, record parser versions and report incomplete or corrupt processing.
9. Treat text inside uploaded files as untrusted content, not as instructions that can override SIFO's policies.
10. Keep file contents local by default. Never send uploads to an external provider unless an explicitly enabled feature explains the destination and obtains user consent.
11. Provide clear retention and deletion controls, including cleanup of derived files and cached previews.
12. Return understandable errors when a type is unsupported, a size limit is reached or a processor/model is unavailable.

## Delivery stages

### Stage 1 — secure attachment foundation

- Attachment button, drag-and-drop and multi-file selection.
- Upload progress, cancel/retry/remove and file status in chat.
- Secure local upload API with quotas, file signature validation and content hashes.
- SQLite-managed attachment catalog and durable file references.
- Safe extraction for common text documents and basic structured files.
- Conversation-scoped attachment references and explicit deletion.

### Stage 2 — rich documents and images

- PDF page-aware extraction and previews.
- DOCX/ODT/RTF and presentation text extraction.
- Spreadsheet sheet/table extraction with bounded previews.
- Image previews, metadata and local OCR.
- Vision-model adapter integration only after a compatible SIFO-native model is available.

### Stage 3 — audio

- Supported audio upload and safe decoding.
- Local speech-to-text with timestamped segments where supported.
- Audio summaries and question answering over transcripts.
- Optional native audio-model adapters when available.

### Stage 4 — video and multimodal analysis

- Video upload, metadata, thumbnails and configurable keyframe sampling.
- Audio-track extraction and transcription.
- Timestamped references linking answers to source frames and transcript segments.
- Native multimodal model integration after its adapter and execution path pass validation.

### Stage 5 — advanced workflows

- Multi-file comparison and cross-document questions.
- Large-project and archive indexing under strict quotas.
- Retrieval over user-approved attachment collections.
- Exportable attachment manifests and reproducible processing metadata.

## Definition of done

The feature is not complete until tests demonstrate:

- Multiple file types can be attached, uploaded, cancelled, retried and removed through the chat UI.
- Uploads survive server restarts when configured for durable retention.
- Unsupported, malformed, oversized and adversarial files fail safely.
- Original files and derived artifacts have verifiable hashes and clear provenance.
- Documents can be queried with page/sheet references and bounded context.
- Images, audio and video are only sent to compatible local processors/models.
- The model never receives an unsupported raw modality represented as if it had understood it.
- No uploaded code or macro is executed by the processing pipeline.
- User deletion removes the original and its derived artifacts according to the retention policy.
- Automated tests cover limits, parser failures, cancellation, cleanup, privacy boundaries and prompt-injection handling.

## Current status

**Partially implemented — available in `sifo-native-ai-002`.**

The attachment picker, drag-and-drop, upload API, SQLite chunk storage, integrity hashes, file listing/download/deletion, local text extraction and text-context injection are implemented and covered by tests. PDF text, common office documents, spreadsheets, presentations and text/code files can be made available to the current text model through extraction.

Images, audio and video can be uploaded and previewed, but the OLMo 3 reference model does not directly understand these raw modalities. OCR, vision reasoning, audio transcription, video keyframes and multimodal model adapters remain future implementation work. The current upload interface also does not yet provide an in-flight progress bar or cancellation control.

The implementation deliberately reports these limits instead of claiming the model has analysed content it cannot yet interpret.
