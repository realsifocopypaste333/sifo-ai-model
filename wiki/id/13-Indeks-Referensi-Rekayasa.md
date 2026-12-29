# Indeks Referensi Rekayasa

- [Membangun SIFO dari Nol](17-Membangun-SIFO-dari-Nol.md) — panduan pengembang yang dapat direproduksi untuk implementasi saat ini, batas subsistem, perintah, pengujian, dan urutan perluasan.

Untuk alasan arsitektur platform, model orkestrasi, dan alur lampiran, mulai dari:
- [Lampiran Chat dan Input Multimodal](16-Lampiran-Chat-dan-Input-Multimodal.md)
- [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md)
- [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md)

Halaman Wiki menjelaskan perilaku SIFO dengan urutan yang mudah dinavigasi. Indeks ini menghubungkan pembaca ke kontrak rekayasa dan catatan implementasi yang lebih mendalam di repositori.

File asli di docs/ dipertahankan agar tautan dan referensi sumber yang telah ada tetap stabil. Dokumen tersebut adalah referensi teknis, bukan halaman orientasi pemula. Perlakukan dokumen yang berorientasi masa depan sebagai kontrak desain, kecuali implementasi dan pengujiannya membuktikan fitur tersebut.

## Runtime, model, dan arsitektur

- [Architecture](../../docs/ARCHITECTURE.md)
- [Status inferensi OLMo](../../docs/OLMO-INFERENCE.md)
- [Pipeline inferensi](../../docs/INFERENCE-PIPELINE.md)
- [Impor OLMo 1B](../../docs/IMPORT-OLMO-1B.md)
- [Pipeline OLMo 1B SQLite](../../docs/OLMO-1B-SQLITE-PIPELINE.md)
- [Checkpoint OLMo SQLite](../../docs/SQLITE-OLMO-CHECKPOINT.md)
- [Runtime adaptif](../../docs/ADAPTIVE-RUNTIME.md)
- [Anggaran memori](../../docs/MEMORY-BUDGET.md)

## Penyimpanan, data, dan paket model

- [Model data](../../docs/DATA-MODEL.md)
- [Skema SQLite](../../docs/SQLITE-SCHEMA.md)
- [Orkestrasi SQLite-Git](../../docs/SQLITE-GIT-ORCHESTRATION.md)
- [Penyimpanan bertingkat dan memori](../../docs/TIERED-STORAGE-AND-MEMORY.md)
- [Format model SIFO dan jembatan Ollama](../../docs/SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md)
- [Integrasi LiteSQL AI](../../docs/LITESQL-AI-INTEGRATION.md)

## Pencarian, API, dan integrasi

- [Pencarian langsung](../../docs/DIRECT-SEARCH.md)
- [Kompatibilitas Ollama](../../docs/OLLAMA-COMPATIBILITY.md)
- [Integrasi Ollama](../../docs/OLLAMA-INTEGRATION.md)
- [Catatan model OLMo 3](../../docs/models/OLMO3-1B-OLLAMA.md)

## Ekstensibilitas dan arsitektur masa depan

- [Universal Model Factory](../../docs/UNIVERSAL-MODEL-FACTORY.md)
- [Orkestrasi terfederasi dan Model Council](../../docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)
- [Sistem skill dan plugin](../../docs/SKILL-PLUGIN-SYSTEM.md)

Dokumen ini menjelaskan kontrak arsitektur dan arah masa depan. Jangan gunakan sebagai bukti bahwa semua subsistem yang dijelaskan sudah diimplementasikan.

## Rekayasa Vulkan dan GPU

- [Spesifikasi shader Vulkan](../../docs/VULKAN-SHADER-SPEC.md)
- [Runtime Vulkan–SQLite](../../docs/VULKAN-SQLITE-RUNTIME.md)

## Operasional dan pelacakan proyek

- [Catatan operasional](../../docs/OPERATIONS.md)
- [Perbaikan audit](../../AUDIT-FIXES.md)
- [Peta jalan proyek](../../ROADMAP.md)
- [Kebijakan keamanan](../../SECURITY.md)

## Urutan membaca

1. [Gambaran Umum Proyek](01-Gambaran-Umum-Proyek.md)
2. [Mulai Menggunakan SIFO](02-Mulai-Menggunakan-SIFO.md)
3. [Inferensi dan Arsitektur](05-Inferensi-dan-Arsitektur.md)
4. [Penyimpanan Model dan Paket](04-Penyimpanan-Model-dan-Paket.md)
5. Catatan rekayasa khusus yang diperlukan dari daftar di atas.
