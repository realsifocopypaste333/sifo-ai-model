# Peta Jalan Produk dan Rekayasa SIFO Native SQLite-Git

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

> **Status:** arsitektur target yang menjadi acuan arah proyek. Peta jalan ini menjelaskan kemampuan yang direncanakan, bukan klaim bahwa semuanya sudah diterapkan.
> **Prinsip wajib:** SQLite-Git adalah sistem orkestrasi dan kendali eksekusi yang aktif, bukan sekadar format file model. SIFO memiliki inferensi native. Ollama standar dan llama.cpp bukan backend inferensi SIFO.

## 1. Visi produk

Membangun SIFO sebagai platform AI local-first yang terus dapat diperluas:
- **Mesin AI native universal:** impor model pralatih kompatibel dari banyak keluarga arsitektur ke SIFO Model IR dan eksekusi model yang didukung melalui tensor SQLite dengan runtime Vulkan SIFO yang wajib saat GPU fisik kompatibel Vulkan tersedia; inferensi CPU hanya fallback kompatibilitas perangkat keras jika GPU tersebut tidak ada. OLMo 3 Stage 4 adalah adapter referensi pertama, bukan satu-satunya model platform.
- **Tanpa model default wajib:** pengguna memilih di antara model SIFO yang terpasang. Setiap model memiliki asal-usul, lisensi, adapter, dan status kompatibilitas eksplisit. SIFO tidak boleh fallback diam-diam ke runtime/API inferensi eksternal.
- **Orkestrator SQLite-Git aktif:** merencanakan, menjadwalkan, mendistribusikan, mengamati, membuat checkpoint, mengevaluasi, dan memulihkan pekerjaan.
- **Ekosistem skill/plugin komposabel:** menambahkan skill Python, C, C++, Rust, Shell, Git, pengujian, debugging, data, dokumentasi, dan skill masa depan tanpa menulis ulang inti.
- **Pengetahuan dan memori persisten:** menyimpan sesi, status tugas, indeks, metadata skill, asal-usul, dan metadata retrieval di SQLite; memberi versi pada source, kebijakan, manifes, dan rilis skill melalui Git.
- **Chat multimodal yang mengutamakan lampiran:** dokumen, spreadsheet, presentasi, gambar, source code, audio, dan video diproses lokal melalui adapter modalitas yang aman.
- **Ekspansi mandiri yang aman:** SIFO boleh mengusulkan, membuat kerangka, memasang ke workspace terisolasi, menguji, dan melakukan benchmark skill baru; aktivasi tetap melalui kebijakan dan persetujuan.
- **Iterasi cepat:** indexing inkremental, cache content-addressed, pekerjaan paralel sadar-dependensi, task graph yang dapat dipakai ulang, dan rollback otomatis.

Sistem harus menjadi lebih mampu dengan menggabungkan tool/skill di sekitar model nyata, bukan berpura-pura plugin menambah pengetahuan terlatih model atau menggantikan inferensi native.

## 2. Batas tetap

1. Checkpoint referensi pertama: ArchSpace-Collection/OLMo3-1B-stage4-instruct, arsitektur Olmo3ForCausalLM, revisi sumber immutable. Platform harus dapat diperluas ke arsitektur lain.
2. Simpan tensor checkpoint sumber lossless di SQLite. Representasi terkuantisasi adalah turunan terpisah dengan identitas dan checksum sendiri.
3. Runtime Vulkan SIFO adalah backend inferensi produksi yang wajib pada perangkat keras kompatibel Vulkan. Graf CPU dipertahankan untuk tes referensi/parity dan fallback hanya pada mesin tanpa GPU fisik kompatibel Vulkan.
4. Format paket .sifomodel dan bridge Ollama kompatibel merupakan kebutuhan utama. Bridge SIFO menampilkan model terimpor melalui HTTP kompatibel Ollama; daemon Ollama standar tidak membaca .sifomodel secara native dan bukan backend inferensi.
5. Klien Ollama dapat menggunakan SIFO dengan mengganti endpoint server, misalnya OLLAMA_HOST. Dari sisi klien tampak seperti server Ollama, tetapi internalnya adalah SIFO, bukan backend/proxy Ollama.
6. Jangan memasang, menghentikan, memulai ulang, mengubah, atau mengonfigurasi ulang layanan Ollama, stack Vulkan, atau model yang sudah ada milik pengguna. SIFO menggunakan port yang dapat dikonfigurasi secara terpisah.
7. Target minimum validasi perangkat keras adalah RAM sistem 2 GB dan VRAM 2 GB. Ini target penerimaan, bukan jaminan semua konteks/workload muat.
8. Database model besar, bobot unduhan, cache, dan artefak generasi berada di luar Git. Git memberi versi pada kode, manifes, skema, kebijakan, skill, dan metadata yang dapat direproduksi.
9. Tidak ada training dari nol dan tidak ada bobot pengganti acak.
10. Eksekusi plugin menerapkan least privilege, audit, pembatalan, dan batas sumber daya.
11. Instalasi inti tetap ringan; toolchain bahasa, SDK, dan skill opsional dipasang hanya saat diminta/dibutuhkan.
12. Penyimpanan bertingkat dikelola SQLite. Model lengkap tidak boleh diekspansi seluruhnya ke RAM. 7-Zip untuk arsip dingin/backup/transport; inferensi live memakai chunk tensor beralamat independen dan checksum.
13. Setiap cache punya anggaran host-RAM dan device-VRAM, admission/eviction, telemetri, dan backpressure.

## 3. Arsitektur orkestrasi SQLite-Git aktif

### 3.1 SQLite — status operasional langsung

Tabel transaksional yang ditargetkan mencakup tasks, task_steps, dependencies, attempts, events, agents, workspaces, leases, workers, resource budgets, skills, versions, capabilities, dependencies, health, artifacts, chunks, content hashes, provenance, sessions, memory, embeddings, retrieval indexes, policies, approvals, audit events, evaluation runs, manifes model, metadata tensor/tokenizer/config/template chat dan cache inferensi.

Persyaratan: WAL sesuai kebutuhan, foreign key, migrasi, transaksi, busy timeout, pemulihan crash, versioning skema, indeks, retensi terbatas, backup/restore, dan keselamatan pembaca bersamaan. Payload tensor besar tetap ber-chunk dan dimuat saat dibutuhkan; jangan membuat BLOB raksasa di RAM. SQLite mengelola katalog tier, lokasi chunk, codec, ukuran, hash, statistik akses, cache residency, pin, dan eviction. Anggaran page cache DB, tensor cache aplikasi, dan cache GPU dipisahkan.

### 3.2 Git — riwayat perubahan dan reproduktibilitas

Git mengelola source skill/manifes/lockfile, kebijakan orkestrasi/template tugas, skema/migrasi/manifes model/runtime, perubahan kode, laporan tes, definisi build, tag rilis bertanda tangan, dan metadata provenance.

Gunakan worktree atau clone terisolasi untuk agent paralel, branch tugas berumur pendek, commit kecil, checkpoint, deteksi konflik, review gate, integrasi fast-forward bila memungkinkan, dan rollback ke commit yang diketahui baik. Jangan commit API key privat, data pengguna, sesi mentah, bobot model, atau database runtime SQLite.

### 3.3 Loop orkestrasi aktif

Orkestrator harus membaca event permintaan, membangun task graph, memeriksa kebijakan dan kemampuan, mengalokasikan resource budget, memilih worker/skill, menjalankan tugas terbatas, mencatat event, memeriksa hasil, melakukan retry/kompensasi sesuai kebijakan, dan mempertahankan status run untuk pemulihan.

Planner dapat mengusulkan tindakan, tetapi validator deterministik, allowlist, otorisasi, dan persetujuan mengendalikan eksekusi.

## 4. SQLite-Git terfederasi dan Model Council

Desain masa depan memisahkan database kontrol, tugas, model, memori, skill, penyimpanan, telemetry, dan cache serta mengoordinasikan beberapa repositori Git yang dipatok ke commit immutable.

Gunakan transactional outbox/inbox dan event idempoten antar-database; jangan mengklaim transaksi ACID lintas database independen. Workflow multi-layanan memakai saga persisten, kompensasi, retry, deadline, dan rekonsiliasi. Setiap repositori memiliki API, CI, rilis, dan pemilik data yang eksplisit.

Model Council masa depan memilih model SIFO yang sudah terpasang berdasarkan tugas, bahasa, modalitas, kualitas, dan anggaran sumber daya terukur. Model spesialis seperti embedding/reranking/vision/speech bersifat opsional dan harus lulus kompatibilitas. Ini rancangan masa depan, bukan subsistem produksi lengkap saat ini.

## 5. Ekosistem skill dan plugin

Paket skill harus memiliki ID/versi, manifes, input/output schema, capability/permission, batas resource, entrypoint, dependensi, lisensi, hash, dan tes. Default-deny berlaku. Skill eksternal yang tidak tepercaya dijalankan dalam proses/sandbox terbatas, dengan workspace minimal, jaringan ditolak secara default, timeout/memory/output limit, audit, karantina, dan rollback.

Kategori skill awal yang diusulkan: Git, Python, C/C++, Rust, Shell/Linux, SQLite/Data, Web/API, Quality, dan Docs. Toolchain terdeteksi ketika digunakan, bukan menjadi dependensi inti wajib.

## 6. Jalur kritis inferensi AI native

Gerbang pengembangan:
- **A — Kontrak checkpoint dan penyimpanan SQLite:** revisi tetap, importer, pemetaan tensor, hash, aset, dan verifikasi.
- **B — Graf referensi CPU lengkap:** semua operator, attention/positional encoding/cache, parity terhadap implementasi upstream, serta generasi autoregresif.
- **C — Backend Vulkan lengkap:** perangkat, heap, buffer, shader, sinkronisasi, operator parity, dan device-loss handling.
- **D — Runtime memori terbatas dan tier storage:** chunk demand-load, cache berbatas, paging, prefetch, eviction, dan telemetry.
- **E — API native dan kompatibilitas klien:** chat/generate, streaming/cancel, nama model/metadata, error, autentikasi bila diperlukan, serta tes CLI resmi terhadap endpoint SIFO.

Status aktual harus dilihat di Wiki inferensi: CPU OLMo 3 native tersedia; Vulkan saat ini hanya mengakselerasi perkalian matriks padat. Inferensi full-GPU belum selesai.

## 7. Kemampuan agent di atas orkestrasi

Kemampuan yang diusulkan meliputi pemahaman proyek, coding, Git, terminal/OS, browser, database, debug/test, dokumentasi, pencarian, media, workflow dan pengelolaan memori. Setiap kemampuan memerlukan skill kontrak, izin, sandbox, evaluasi, dan audit yang sesuai.

## 8. Ekspansi lanjutan

Memory/RAG, indeks kode, Model Council, federasi, registri model universal, scheduler resource-aware, plugin eksternal, dan integrasi multi-perangkat merupakan modul ekspansi. Modul tersebut tidak boleh menghambat rilis lokal awal, dan tidak boleh dinyatakan tersedia sebelum gerbang penerimaan selesai.

## 9. Urutan pengiriman cepat

Tahapan roadmap sumber: bersihkan kontrak/repositori; MVP orkestrasi aktif; runtime skill yang dapat diperluas; kontrak model dan generasi CPU; Vulkan serta efisiensi memori; platform agent/API; rilis dan ekosistem. Tahapan ini adalah urutan rencana, bukan klaim sprint telah selesai.

## 10. Persyaratan performa dan kecerdasan

Ukur latensi, throughput, penggunaan host/device memory, I/O SQLite, biaya dekompresi, cache hit/miss, kualitas hasil, keberhasilan tes, dan pemulihan. Jangan memasarkan “lebih cepat” atau “lebih ringan” tanpa benchmark yang dapat direproduksi dan pembanding setara.

## 11. Keamanan, keselamatan, pemulihan

Least privilege, default deny, allowlist tindakan, persetujuan tulis, validasi input/output, pembatasan resource, isolasi workspace, penyimpanan rahasia di luar Git, audit append-only, backup, retry idempoten, dan pemulihan crash merupakan persyaratan dasar.

## 12. Definisi selesai

### MVP orkestrasi
Rencana/tugas/event tersimpan, tindakan bertipe, hanya-baca dan write approval terpisah, recovery dan audit diuji.

### Platform skill
Paket skill berversi, validasi manifest/schema, izin, sandbox, batas resource, quarantine, dan rollback teruji.

### Rilis inferensi native
Checkpoint sumber tetap, impor/SQLite terverifikasi, graf CPU dengan parity dan generasi nyata; backend Vulkan hanya diklaim untuk operator yang benar-benar lulus parity; memory budget dan API diuji; installer dan pemulihan divalidasi.

## 13. Kontrak dukungan model universal

Model harus menaiki tingkat inspeksi, importable, storage_verified, cpu_executable, vulkan_executable, api_ready, hingga production_qualified. Setiap tingkat membutuhkan bukti tersendiri. Model tidak boleh diberi label lebih tinggi hanya karena checkpoint berhasil diunduh atau disimpan.

## 14. Paket model SIFO dan bridge Ollama

SIFO mendefinisikan paket .sifomodel sendiri dan mengimpor/mengekspornya melalui SIFO Model IR. Bridge milik SIFO menyajikan subset HTTP kompatibel Ollama untuk klien yang diarahkan ke endpoint SIFO. Daemon Ollama standar tidak membaca paket .sifomodel secara native dan bukan backend inferensi.

## 15. Lampiran chat dan input multimodal

### 15.1 Fondasi yang tersedia
Unggah banyak file, drag-and-drop, API unggah lokal, penyimpanan SQLite terpisah dan ber-chunk, hash, ekstraksi teks dokumen, referensi file ke percakapan, pratinjau media, unduh, dan hapus.

### 15.2 Pengalaman lanjutan
Progres dan pembatalan unggah, preview PDF per halaman, metadata sheet, OCR, manajemen file besar, dan referensi sumber turunan.

### 15.3 Pemrosesan modalitas yang masih perlu dibangun
OCR/visi, transkripsi audio lokal, pemahaman audio, sampling keyframe, ekstraksi track suara, jawaban multimodal bertimestamp, serta adapter model native untuk setiap modalitas.

### 15.4 Arsitektur lampiran SQLite
Database lampiran khusus terpisah dari tensor model; katalog, chunk, hash, asal-usul, status parser, versi parser, retensi, dan relasi file turunan harus dapat diverifikasi. Parsing dalam worker terbatas dan tidak menjalankan makro/script.

### 15.5 Gerbang penerimaan
Uji multi-file upload, cancellation/retry/delete, persistence, file rusak/tidak didukung, parser limit, asal-usul/hash, referensi halaman/sheet, privasi, prompt injection, pemrosesan modalitas hanya jika adapter kompatibel tersedia, serta penghapusan file turunan/cache.

---

**Catatan sinkronisasi:** dokumen ini adalah pasangan Bahasa Indonesia dari ROADMAP.md. Setiap perubahan visi, batas tetap, urutan pengiriman, status implementasi, atau gerbang penerimaan pada sumber Inggris harus dipantulkan di file ini pada commit yang sama.
