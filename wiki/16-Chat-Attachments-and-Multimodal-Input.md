# Chat Attachments and Multimodal Input

## Product requirement

**SIFO chat should work with a user's files, not only typed text.**

The intended experience is a conversation where a user can attach one or more files, ask a question about them and keep the relevant file context associated with that conversation. The target includes documents, spreadsheets, images, audio, video, source code and other common data formats.

This is a first-class product requirement for SIFO's future chat experience. It is **not implemented in the current branch yet**: the current browser chat has no file-attachment picker and the server does not currently expose a general upload-and-processing endpoint. Do not describe file uploads as an available feature until the complete workflow has been implemented and tested.

## Intended user experience

The chat should eventually provide:

- A visible **Attach files** control beside the message composer.
- Drag-and-drop support on desktop, plus a normal file picker on desktop and mobile.
- Multiple files attached to one message.
- Clear file names, detected types, sizes and processing states before sending.
- Upload progress, cancellation, retry and removal before submission.
- A preview where safe and useful, such as document pages, image thumbnails, audio controls and video thumbnails.
- A clear indication when a file is uploaded, still being processed, ready for AI analysis or rejected.
- Follow-up questions about the same attachment without requiring the user to upload it again, subject to the user's conversation and retention settings.
- User controls to remove an attachment and delete stored file data.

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

A file extension is not proof of file content. The upload service must inspect file signatures and validate formats rather than trusting the name supplied by the browser.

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

**Planned — not yet implemented in the current branch.**

The current chat does not yet include a general upload interface or attachment-processing API. The current OLMo 3 model is text-focused and does not directly understand raw image, audio or video input. This page defines the product requirement and staged engineering direction; it is not a feature-availability statement.
