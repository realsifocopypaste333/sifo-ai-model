> **KEBIJAKAN RUNTIME ABSOLUT — SEMUA FASE P0–P6**  
> 1. Jika GPU fisik kompatibel Vulkan tersedia, runtime WAJIB memilih GPU fisik tersebut.  
> 2. Jika tidak ada GPU fisik kompatibel Vulkan, runtime WAJIB otomatis menggunakan Mesa Lavapipe/llvmpipe (Software Vulkan). Ini fallback operasional wajib, bukan opsi khusus CI.  
> 3. Jika kedua jalur Vulkan gagal diinisialisasi atau dieksekusi dengan aman, runtime WAJIB berhenti (fail-closed) dengan error yang jelas dan dapat ditindaklanjuti.  
> 4. Fallback komputasi aritmetika/inferensi model ke CPU DILARANG. CPU hanya untuk tokenisasi, I/O SQLite/bobot dan staging terbatas, scheduling/alur kontrol, API, serta decoding teks.  
> 5. Dilarang diam-diam beralih ke CPU untuk aritmetika model, OpenGL, SwiftShader, atau backend non-Vulkan lain.  
> 6. Aturan ini berlaku tanpa pengecualian pada P0, P1, P2, P3, P4, P5, P6, pengembangan, tes, CI, packaging, installer, dan runtime produksi.  
>
> Aturan ini normatif dan mengesampingkan teks historis atau instruksi fase yang bertentangan. Software Vulkan adalah fallback runtime wajib saat GPU fisik kompatibel tidak tersedia; hasilnya tidak boleh disebut akselerasi GPU fisik.

# Dokumentasi Teknis SIFO — Bahasa Indonesia

Dokumentasi teknis sumber dalam Bahasa Inggris berada di direktori [direktori docs sumber](../../docs). Padanan Bahasa Indonesia ditempatkan di direktori ini agar file sumber tidak tertimpa dan tautan yang sudah ada tetap stabil.

**Pintu masuk:** [Wiki SIFO Bahasa Indonesia](../../wiki/id/Home.md) · [README Bahasa Indonesia](../../README.id.md) · [Wiki Inggris](../../wiki/Home.md) · [README Inggris](../../README.md)

## Referensi teknis

| Dokumen Indonesia | Dokumen sumber Inggris |
|---|---|
| [Arsitektur SQLite-first](ARCHITECTURE.md) | [ARCHITECTURE.md](../ARCHITECTURE.md) |
| [Model data SQLite](DATA-MODEL.md) | [DATA-MODEL.md](../DATA-MODEL.md) |
| [Pencarian langsung web dan media](DIRECT-SEARCH.md) | [DIRECT-SEARCH.md](../DIRECT-SEARCH.md) |
| [Orkestrasi SQLite-Git](SQLITE-GIT-ORCHESTRATION.md) | [SQLITE-GIT-ORCHESTRATION.md](../SQLITE-GIT-ORCHESTRATION.md) |
| [Universal Model Factory](UNIVERSAL-MODEL-FACTORY.md) | [UNIVERSAL-MODEL-FACTORY.md](../UNIVERSAL-MODEL-FACTORY.md) |
| [Orkestrasi terfederasi dan Model Council](FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md) | [FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md](../FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md) |
| [Status runtime inferensi OLMo](OLMO-INFERENCE.md) | [OLMO-INFERENCE.md](../OLMO-INFERENCE.md) |
| [Kontrak pipeline inferensi](INFERENCE-PIPELINE.md) | [INFERENCE-PIPELINE.md](../INFERENCE-PIPELINE.md) |
| [Panduan impor OLMo-1 legacy](IMPORT-OLMO-1B.md) | [IMPORT-OLMO-1B.md](../IMPORT-OLMO-1B.md) |
| [Skema model store SQLite](SQLITE-SCHEMA.md) | [SQLITE-SCHEMA.md](../SQLITE-SCHEMA.md) |
| [Pengendali runtime adaptif](ADAPTIVE-RUNTIME.md) | [ADAPTIVE-RUNTIME.md](../ADAPTIVE-RUNTIME.md) |
| [Anggaran memori adaptif](MEMORY-BUDGET.md) | [MEMORY-BUDGET.md](../MEMORY-BUDGET.md) |
| [Desain pipeline OLMo-1 legacy](OLMO-1B-SQLITE-PIPELINE.md) | [OLMO-1B-SQLITE-PIPELINE.md](../OLMO-1B-SQLITE-PIPELINE.md) |
| [Adapter checkpoint OLMo legacy](SQLITE-OLMO-CHECKPOINT.md) | [SQLITE-OLMO-CHECKPOINT.md](../SQLITE-OLMO-CHECKPOINT.md) |
| [Server SIFO kompatibel Ollama](OLLAMA-COMPATIBILITY.md) | [OLLAMA-COMPATIBILITY.md](../OLLAMA-COMPATIBILITY.md) |
| [Catatan integrasi Ollama legacy](OLLAMA-INTEGRATION.md) | [OLLAMA-INTEGRATION.md](../OLLAMA-INTEGRATION.md) |
| [Format paket model dan bridge](SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md) | [SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md](../SIFO-MODEL-FORMAT-AND-OLLAMA-BRIDGE.md) |
| [Penyimpanan bertingkat dan memori](TIERED-STORAGE-AND-MEMORY.md) | [TIERED-STORAGE-AND-MEMORY.md](../TIERED-STORAGE-AND-MEMORY.md) |
| [Kontrak sistem skill dan plugin](SKILL-PLUGIN-SYSTEM.md) | [SKILL-PLUGIN-SYSTEM.md](../SKILL-PLUGIN-SYSTEM.md) |
| [Spesifikasi shader Vulkan](VULKAN-SHADER-SPEC.md) | [VULKAN-SHADER-SPEC.md](../VULKAN-SHADER-SPEC.md) |
| [Desain runtime Vulkan–SQLite](VULKAN-SQLITE-RUNTIME.md) | [VULKAN-SQLITE-RUNTIME.md](../VULKAN-SQLITE-RUNTIME.md) |
| [Operasional](OPERATIONS.md) | [OPERATIONS.md](../OPERATIONS.md) |
| [Catatan desain LiteSQL-AI](LITESQL-AI-INTEGRATION.md) | [LITESQL-AI-INTEGRATION.md](../LITESQL-AI-INTEGRATION.md) |
| [SIFO Continuous Learning & Knowledge Memory](CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md) | [CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md](../CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md) |
| [Templat WikiPro dan komposisi massal](WIKIPRO-TEMPLATES-AND-BULK-COMPOSITION.md) | [WIKIPRO-TEMPLATES-AND-BULK-COMPOSITION.md](../WIKIPRO-TEMPLATES-AND-BULK-COMPOSITION.md) |
| [Pengaturan Web Chat — referensi implementasi](WEBCHAT-SETTINGS.md) | [WEBCHAT-SETTINGS.md](../WEBCHAT-SETTINGS.md) |
| [Register Lisensi dan Pemberitahuan Pihak Ketiga](LICENSES-AND-THIRD-PARTY-NOTICES.md) | [LICENSES-AND-THIRD-PARTY-NOTICES.md](../LICENSES-AND-THIRD-PARTY-NOTICES.md) |
| [Model OLMo 3 1B Baseline — SIFO native](models/OLMO3-1B-OLLAMA.md) | [models/OLMO3-1B-OLLAMA.md](../models/OLMO3-1B-OLLAMA.md) |

## Aturan sinkronisasi

- File Inggris dipertahankan sebagai sumber; terjemahan Indonesia selalu berada di file terpisah. Untuk halaman pengantar dan kebijakan, lihat [README Indonesia](../../README.id.md), [peta jalan](../../ROADMAP.id.md), [catatan audit](../../AUDIT-FIXES.id.md), dan [kebijakan keamanan](../../SECURITY.id.md).
- Nama API, perintah, parameter, nama tabel, simbol kode, dan jalur file tidak diterjemahkan.
- Perubahan perilaku, konfigurasi, batas, keamanan, dependensi, atau status implementasi harus dipantulkan pada kedua bahasa dalam perubahan yang sama.
- Bedakan kemampuan yang sudah diterapkan, eksperimental, legacy, dan rencana masa depan.
- Dokumen berlabel legacy atau desain historis diterjemahkan dengan penanda status agar tidak disalahartikan sebagai implementasi aktif.
- Manifest docs/i18n-sync.json mencatat fingerprint Git blob sumber Inggris dan pasangan terjemahannya. CI akan gagal bila file sumber berubah tanpa peninjauan/pembaruan fingerprint.
- Pemeriksaan otomatis memastikan pasangan ada dan sumber tidak berubah sejak terjemahan terakhir ditinjau. Pemeriksaan tersebut tidak dapat menjamin kualitas semantik; review manusia tetap diperlukan.
