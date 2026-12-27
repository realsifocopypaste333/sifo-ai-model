# Orkestrasi SQLite-Git Terfederasi dan Universal Model Council

## Tujuan

SIFO dirancang sebagai sistem terkoordinasi yang dapat mencakup beberapa basis data SQLite, beberapa repositori Git, dan beberapa model spesialis yang dikelola serta dieksekusi sebagai model SIFO. Model dapat berasal dari checkpoint upstream pralatih, tetapi harus diimpor, divalidasi, diberi versi, dan dijalankan melalui penyimpanan serta adapter arsitektur native milik SIFO. Tidak ada model default wajib dan tidak ada fallback inferensi eksternal.

**Status penting:** dokumen ini adalah arsitektur target. Repositori saat ini masih satu repositori bootstrap dan belum menerapkan koordinator federasi multi-database/multi-repositori atau Model Council produksi secara penuh.

## 1. Topologi SQLite terfederasi

Gunakan file basis data terpisah dengan kepemilikan jelas. Topologi logis awal:

| Basis data | Kepemilikan |
|---|---|
| control/sifo_core.db | ID global, konfigurasi, registry layanan/database/repositori, health, lease koordinasi |
| orchestration/sifo_tasks.db | DAG tugas, dependensi, prioritas, percobaan, lease worker, pembatalan, status tugas |
| models/sifo_models.db | Manifes model, revisi sumber, metadata tokenizer/template, katalog tensor/chunk, ketersediaan |
| memory/sifo_memory.db | Referensi sesi, catatan memori, metadata retrieval, kebijakan retensi |
| skills/sifo_skills.db | Manifes skill, versi, kemampuan, dependensi, trust, persetujuan, health |
| storage/sifo_storage.db | Lokasi chunk, codec, hash, inventaris arsip, migrasi tier, cache, pekerjaan integritas |
| telemetry/sifo_events.db | Riwayat event append, referensi audit, agregat metrik, diagnostik |
| cache/sifo_cache.db | Indeks cache, residency, statistik hit/miss/eviction, keputusan admission |

Topologi dapat dikonfigurasi. Pada mesin kecil, beberapa basis data logis dapat digabung dalam satu file SQLite dengan attached schema jika isolasi operasional tidak dibutuhkan. Topologi produksi bawaan memisahkan file yang dimiliki layanan berbeda. Jangan membuat database per tensor atau tugas kecil.

## Kepemilikan dan konsistensi

- Setiap database memiliki satu pemilik layanan logis. Layanan lain menggunakan API berversi atau perintah append, bukan menulis tabel layanan lain sembarangan.
- Setiap entitas memiliki ID global (UUID/ULID) dan penanda asal/pemilik.
- Setiap database memiliki versi skema, riwayat migrasi, kebijakan WAL, busy timeout, jadwal backup, dan pemeriksaan integritas sendiri.
- Gunakan transaksi ACID lokal. Jangan mengklaim SQLite memberi satu transaksi atomik lintas file atau host independen.
- Gunakan transactional outbox pada database sumber dan inbox/offset idempoten pada tujuan. Event membawa event_id, aggregate_id, aggregate_version, source_db, schema_version, occurred_at, dan correlation_id.
- Workflow multi-database memakai saga/state machine persisten dengan aksi kompensasi, retry, deadline, dan rekonsiliasi.
- ATTACH DATABASE hanya untuk pemeliharaan/pembacaan lokal terbatas, bukan protokol koordinasi terdistribusi.
- WAL berlaku per database; tentukan kebijakan checkpoint dan backup. Jangan menyalin database WAL aktif seolah-olah backup konsisten.
- Konsistensi eventual harus eksplisit: setiap proyeksi melaporkan versi sumber dan event terakhir yang diterapkan; rekonsiliasi mendeteksi celah dan duplikasi.
- Rahasia dan bobot model tidak disimpan di Git. Payload tensor besar tinggal di lapisan penyimpanan bertingkat dan dirujuk melalui hash konten.

## 2. Beberapa repositori Git

Repositori Git merupakan unit berversi independen, didaftarkan dalam control database dan dipatok dengan commit immutable. Pemisahan logis yang direkomendasikan:

| Repositori | Tanggung jawab |
|---|---|
| sifo-core | CLI, konfigurasi, lifecycle, kontrak publik, tipe bersama |
| sifo-orchestrator | scheduler, DAG, relay event, saga coordinator, protokol worker |
| sifo-storage | katalog SQLite, chunk tensor, kompresi, arsip 7-Zip, cache |
| sifo-native-runtime | graph IR, graf CPU per keluarga, kernel Vulkan, prosesor, scheduler |
| sifo-model-registry | Manifes, lisensi/asal-usul, deklarasi kompatibilitas |
| sifo-skills | Skill Python, Git, Shell, C/C++, Rust, data, dan kualitas |
| sifo-security | Kebijakan izin, sandbox, tanda tangan, audit, threat model |
| sifo-api | Adapter protokol SIFO kompatibel Ollama/OpenAI |
| sifo-integration | Fixture end-to-end, matriks kompatibilitas, rilis, penerimaan sistem |

Ini adalah batas repositori target, bukan klaim bahwa semua repositori sudah dibuat. Mulai dengan repositori saat ini sebagai bootstrap/umbrella, lalu pecah hanya setelah API dan CI tiap komponen stabil.

### Aturan federasi Git

- Manifes workspace root mematok URL, SHA commit, rentang kompatibilitas API, lisensi, dan digest tiap komponen.
- Gunakan submodule Git atau workspace lockfile SIFO; lockfile menjadi sumber kebenaran build yang dapat direproduksi.
- Setiap tugas menggunakan worktree/branch terisolasi pada repositori pemiliknya.
- Tugas lintas repositori mencatat change-set multi-repo dengan seluruh SHA dasar dan hasil.
- Orkestrator integrasi memvalidasi kompatibilitas dependensi, membangun/menguji repositori terdampak, lalu membuat checkpoint integrasi.
- Git menyimpan source, skema, kebijakan, kode skill, dan manifes. Database runtime, bobot, cache, data pengguna, rahasia, dan artefak besar tidak masuk Git.
- Operasi Git diserialisasi per repositori; repositori independen dapat bekerja paralel.
- Promosi lintas repo yang gagal mengembalikan lockfile workspace sebelumnya tanpa menghapus commit diagnostik.

## 3. Model Council dan asal model pralatih

Python adalah bahasa integrasi/perkakas, bukan model AI. SIFO dapat mengimpor beberapa checkpoint pralatih dari keluarga upstream berbeda. Setelah konversi, setiap model menjadi model terkelola SIFO dengan manifes, adapter, penyimpanan tensor, graf native, evaluasi, dan lifecycle sendiri. OLMo 3 Stage 4 adalah model referensi pertama, bukan model utama permanen.

Kandidat peran meliputi embedding, reranking, klasifikasi intent/routing, code embedding, OCR/ekstraksi dokumen, speech recognition, dan retrieval multibahasa. Nama keluarga/model pada dokumen desain hanyalah contoh kandidat, bukan dependensi tetap atau bukti kompatibilitas teruji.

## 4. Routing model dan skill

Model Council pusat kelak merutekan permintaan berdasarkan tugas:
1. Periksa maksud, bahasa, modalitas, sensitivitas, dan format output.
2. Ambil kemampuan model/skill yang memenuhi syarat dari registry SQLite.
3. Saring berdasarkan lisensi, trust, hardware, anggaran memori, latensi, dan ketersediaan.
4. Perkirakan RAM, VRAM, CPU, disk I/O, konteks, dan KV.
5. Pilih model SIFO terkecil yang memadai berdasarkan evaluasi eksplisit.
6. Jalankan retrieval/reranking hanya bila bermanfaat.
7. Muat sesuai kebutuhan, terapkan anggaran sumber daya global, lalu evict saat idle.
8. Catat keputusan, revisi, biaya terukur, kualitas hasil, dan alasan fallback.
9. Bandingkan hasil dengan set evaluasi; ubah bobot routing hanya melalui kebijakan berversi.

Untuk target 2 GB RAM + 2 GB VRAM, model spesialis harus kecil/terkuantisasi dan dimuat bergantian. Jangan menahan banyak model besar di RAM/VRAM secara default. Jika permintaan tidak muat, pilih model kompatibel lebih kecil, kurangi beban dengan pemberitahuan, atau tolak; jangan berpura-pura permintaan telah dijalankan.

## 5. Evaluasi dan tata kelola

- Pertahankan set evaluasi tugas untuk retrieval Bahasa Indonesia/Inggris, pencarian kode, akurasi routing, kualitas reranking, dan generasi.
- Ukur waktu load/unload, peak RSS, peak VRAM, pembacaan disk, cache hit, latensi, dan kualitas.
- Patok model dengan revisi sumber dan digest immutable; catat lisensi serta batas redistribusi.
- Jangan unduh/aktifkan model baru otomatis tanpa pemeriksaan kebijakan dan persetujuan bila diperlukan.
- Model spesialis pralatih bersifat read-only secara default. Fine-tuning opsional berada di luar jalur rilis inferensi.
- Model tambahan boleh merekomendasikan tindakan, tetapi tidak dapat memberi izin, mengubah kebijakan, atau menjalankan alat tanpa otorisasi orkestrator.

## 6. Urutan pengiriman dan status

1. Terapkan registry database, kepemilikan, migrasi, outbox/inbox, pemulihan saga, dan rekonsiliasi.
2. Terapkan workspace manifest dan koordinator multi-repo dengan SHA immutable.
3. Terapkan kontrak registry model/skill dan satu Model Council sadar-sumber-daya.
4. Tambahkan adapter embedding kecil dan reranker sebagai paket opsional; benchmark sebelum memperluas.
5. Integrasikan spesialis lain hanya jika evaluasi membuktikan manfaat terukur dan anggaran perangkat keras memungkinkan.
6. Pecah repositori bootstrap setelah kontrak komponen dan CI stabil.

Dokumen ini merupakan arsitektur target. Saat ini proyek masih satu repositori Git bootstrap dan belum mengimplementasikan koordinator federasi lengkap atau Model Council produksi. Registry adapter universal awal tersedia, tetapi importer keluarga dan adapter eksekusi native masih belum lengkap. Jangan menyatakan federasi atau keluarga model operasional sampai kode, tes parity/pemulihan, dan benchmark sumber daya lulus.
