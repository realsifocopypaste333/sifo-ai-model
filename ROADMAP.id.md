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

## 16. Kontrak wajib proses pengembangan (tidak boleh dilewati atau diubah sepihak)

Bagian ini adalah aturan operasional yang wajib diikuti pada setiap pekerjaan pengembangan SIFO AI di branch kerja yang telah ditetapkan.

### 16.1 Identitas pekerjaan dan batas perubahan
1. Sebelum mulai, verifikasi repository, branch aktif, commit HEAD, status working tree, dan ruang lingkup permintaan.
2. Untuk pekerjaan ini, repository yang benar adalah `realsifocopypaste333/sifo-ai-model` dan branch kerja adalah `sifo-ai-native-004`. Branch `master` harus tetap tidak berubah.
3. Jangan berpindah ke repository atau branch lain. Jangan merge, rebase, reset, force-push, atau mengubah branch master sebagai jalan pintas.
4. Jangan mengubah source code, JavaScript, workflow, test, konfigurasi, arsitektur, atau dependensi di luar ruang lingkup yang secara eksplisit diizinkan.
5. Jangan membuat commit atau push kecuali tindakan tersebut diminta atau diizinkan secara eksplisit. Perubahan dokumentasi yang diminta harus tetap dibatasi pada dokumen terkait.

### 16.2 Urutan kerja wajib
Langkah berikut harus dijalankan berurutan. Dilarang melewati, menukar urutan, mengganti, atau menyatakan selesai tanpa bukti.

1. **Verifikasi konteks:** pastikan repository, branch, HEAD, status Git, dan instruksi kerja.
2. **Baca acuan:** baca roadmap, dokumen arsitektur/kontrak terkait, implementasi yang ada, serta riwayat perubahan yang relevan.
3. **Tetapkan baseline:** jalankan pemeriksaan atau tes yang relevan sebelum perubahan; catat hasil awal dan error yang sudah ada.
4. **Tentukan ruang lingkup:** identifikasi file, komponen, dependensi, perilaku yang diharapkan, risiko, dan kriteria penerimaan. Jangan memperluas ruang lingkup tanpa izin.
5. **Analisis sebelum mengubah:** telusuri alur data, pemanggil, kontrak API, kompatibilitas, state, dan dampak lintas komponen. Buat diagnosis berbasis bukti.
6. **Implementasi terarah:** lakukan perubahan sekecil mungkin yang benar-benar menyelesaikan kebutuhan, dengan mempertahankan kontrak dan arsitektur yang disetujui.
7. **Audit perubahan:** periksa diff, file yang berubah, regresi potensial, keamanan, kompatibilitas, dan konsistensi dokumentasi.
8. **Verifikasi bertingkat:** jalankan tes paling spesifik terlebih dahulu, kemudian tes integrasi, pemeriksaan kualitas, dan suite penuh yang tersedia serta relevan.
9. **Perbaikan dan pengujian ulang:** jika ada kegagalan, kembali ke diagnosis akar masalah dan ulangi siklus perbaikan sampai kriteria penerimaan terpenuhi.
10. **Pemeriksaan akhir:** pastikan tidak ada perubahan di luar ruang lingkup, tidak ada error yang disembunyikan, dan semua hasil memiliki bukti.
11. **Laporan:** sampaikan perubahan, file terdampak, tes yang dijalankan, hasil aktual, keterbatasan yang masih terbuka, serta status Git secara jujur.

### 16.3 Protokol penanganan error sampai tuntas
Setiap error adalah penghalang untuk menyatakan tahap selesai.

1. Tangkap pesan error lengkap, stack trace, log, command, environment, versi dependensi, dan langkah reproduksi.
2. Reproduksi error secara terkontrol. Bedakan error baru dari kegagalan baseline yang sudah ada.
3. Telusuri akar masalah pada sumbernya: pemanggil dan callee, aliran data, state, kontrak, dependensi, konfigurasi, resource, concurrency, serta interaksi antar-komponen sesuai konteks.
4. Susun hipotesis yang dapat diuji dan gunakan pemeriksaan/tes untuk mengonfirmasi atau menolaknya.
5. Perbaiki penyebab utama, bukan hanya gejala. Jangan menutup error dengan mengabaikan exception, menonaktifkan tes, menurunkan kriteria penerimaan, menyembunyikan log, atau menambahkan fallback yang melanggar kontrak.
6. Tambahkan atau perbarui regression test hanya jika perubahan test berada dalam ruang lingkup dan telah diizinkan.
7. Jalankan ulang reproduksi, tes terkait, tes integrasi, dan pemeriksaan regresi.
8. Jika masih gagal, ulangi diagnosis dan perbaikan. Jangan lanjut ke tahap yang bergantung pada hasil tersebut.
9. Jika penyelesaian membutuhkan perubahan arsitektur, workflow, test, dependensi, data pengguna, atau tindakan destruktif yang belum diizinkan, hentikan pada batas aman, jelaskan bukti dan kebutuhan persetujuan. Jangan membuat perubahan sepihak.
10. Error hanya boleh dinyatakan selesai jika reproduksi gagal menghasilkan error setelah perbaikan dan verifikasi yang relevan lulus. Jika lingkungan tidak memungkinkan verifikasi, tandai belum terverifikasi—jangan klaim berhasil.

### 16.4 Larangan dan gerbang kualitas
- Dilarang melewati langkah hanya karena perubahan terlihat kecil atau sederhana.
- Dilarang mengganti urutan roadmap, kontrak, atau kriteria penerimaan tanpa persetujuan eksplisit.
- Dilarang membuat perubahan tidak terkait, refactor massal, atau cleanup destruktif sebagai efek samping.
- Dilarang mengubah workflow atau test sebelum ada izin.
- Dilarang menghapus, menonaktifkan, atau melemahkan pemeriksaan untuk membuat CI terlihat hijau.
- Dilarang mengklaim tes lulus jika tidak benar-benar dijalankan.
- Dilarang melanjutkan tahap dependen ketika tahap sebelumnya masih gagal.
- Setiap tahap harus memiliki bukti: perubahan yang dibuat, perintah pemeriksaan, hasil aktual, dan keputusan lanjut/tahan.

### 16.5 Aturan perubahan terhadap kontrak ini
Kontrak ini bersifat wajib dan tidak boleh diedit, dihapus, dilewati, atau dilonggarkan secara sepihak selama pengembangan. Perubahan hanya dapat dilakukan setelah pengguna memberikan persetujuan eksplisit terhadap perubahan yang dimaksud. Jika instruksi baru bertentangan dengan kontrak atau batas tetap roadmap, hentikan tindakan yang bertentangan dan minta klarifikasi sebelum mengubah arah pekerjaan.

## 17. Tujuan akhir produk dan target penerimaan end-to-end

Tujuan akhir produk adalah menghadirkan sistem chat pengetahuan SIFO AI yang benar-benar dapat digunakan melalui browser. Pengguna harus dapat mengajukan pertanyaan di SIFO Web Chat dan menerima jawaban substantif, terstruktur dengan baik, bergaya ensiklopedia—sebanding dari sisi keluasan dan susunan dengan artikel Wikipedia yang lengkap—berdasarkan inferensi model yang nyata dan sumber pengetahuan yang dapat ditelusuri.

Target penerimaan untuk satu tugas pengetahuan lengkap adalah **kurang dari 15 menit**, dihitung sejak pengguna mengirim permintaan sampai jawaban akhir tersedia di browser. Ini adalah target end-to-end untuk tugas akuisisi pengetahuan dan penyusunan jawaban yang telah didefinisikan; bukan kewajiban bahwa setiap giliran chat biasa harus memakan waktu 15 menit dan bukan jaminan bahwa semua topik dapat dibahas secara menyeluruh dalam waktu tersebut. Sebelum pengukuran, benchmark harus menetapkan topik, cakupan sumber, cakupan jawaban yang diharapkan, rubrik kualitas, perangkat keras, kondisi cache, dan kondisi jaringan.

Alur end-to-end harus bekerja sebagai satu sistem terintegrasi:

1. Pengguna membuka SIFO melalui browser yang didukung dan mengirim pertanyaan.
2. Aplikasi web SIFO meneruskan permintaan ke backend milik SIFO dan runtime model native.
3. Model melakukan inferensi nyata; teks demo/statis dan jawaban rekaan tidak dihitung.
4. Pipeline pengetahuan mencari atau memperoleh materi relevan dari sumber yang dikonfigurasi dan diizinkan, serta mempertahankan URL/identitas sumber, waktu pengambilan, hash konten, dan provenance.
5. Pipeline ingest mem-parsing, membagi menjadi chunk, mengindeks, dan menyimpan materi yang diizinkan ke penyimpanan pengetahuan persisten SIFO.
6. Retrieval mengembalikan bagian tersimpan yang relevan beserta atribusi sumber; orkestrator jawaban menggabungkan bukti yang ditemukan dengan inferensi model.
7. Browser menampilkan jawaban lengkap sesuai cakupan uji, mudah dibaca, terstruktur, dan disertai referensi. Sistem harus menjelaskan secara terbuka jika cakupan parsial atau bukti tidak tersedia.
8. Pertanyaan lanjutan dapat mengambil kembali pengetahuan yang sudah disimpan, sehingga membuktikan persistensi dan bukan hanya mengandalkan konteks prompt sementara.

Satu pengujian penerimaan dinyatakan berhasil hanya jika membuktikan seluruh hal berikut:
- Chat berbasis browser berjalan pada Chromium nyata atau browser nyata lain yang secara eksplisit didukung.
- Model yang dikelola SIFO dan backend inferensi yang dituju benar-benar aktif; jawaban kalengan, model mock, API AI eksternal, atau fallback diam-diam tidak boleh menggantikan inferensi SIFO.
- Akuisisi pengetahuan menggunakan sumber yang dikonfigurasi dan diizinkan serta mencatat provenance; proses wajib menghormati robots, lisensi, kontrol akses, batas laju, dan ketentuan sumber yang berlaku.
- Pengetahuan tersimpan secara persisten, terindeks, dapat diambil kembali, dan dapat digunakan pada giliran atau sesi berikutnya.
- Jawaban lengkap secara material untuk cakupan uji yang ditetapkan, akurat terhadap sumber, tersusun dengan judul dan penjelasan yang berguna, serta menyertakan sitasi/referensi. “Lengkap” berarti memenuhi rubrik uji terdokumentasi, bukan menyalin Wikipedia atau mengklaim mencakup seluruh pengetahuan manusia.
- Seluruh alur tugas pengetahuan yang diukur selesai dalam waktu kurang dari 15 menit pada kondisi pengujian yang dipublikasikan.
- Log, pengukuran waktu, profil model/runtime, manifest sumber, bukti retrieval, transkrip browser, dan laporan pengujian disimpan sebagai artefak yang dapat diverifikasi.
- Kegagalan, timeout, sumber tidak tersedia, retrieval tidak lengkap, dan kondisi model/runtime yang tidak didukung harus dilaporkan secara jujur; semuanya tidak boleh disamarkan sebagai keberhasilan.

Gerbang rilis adalah **penerimaan end-to-end**, bukan sekadar lulus unit test, build berhasil, server menyala, tes software Vulkan, atau antarmuka chat berhasil dirender. Semua komponen kritis—UI browser, API/backend, inferensi native, akuisisi pengetahuan, parsing/indeksasi, penyimpanan persisten, retrieval, orkestrasi jawaban, dan penyajian sumber—harus bekerja bersama dalam skenario penerimaan yang sama. Klaim akselerasi perangkat keras harus didukung bukti dari perangkat target yang sebenarnya; kualifikasi software Vulkan saja tidak membuktikan akselerasi GPU AMD fisik.

Tujuan ini menetapkan arah produk dan hasil penerimaan yang dituju. Bagian ini tidak menyatakan bahwa seluruh kemampuan tersebut sudah diimplementasikan. Batas arsitektur yang sudah ada, persyaratan model/backend, kontrak wajib proses pengembangan, dan gerbang rekayasa yang berurutan tetap berlaku.

## 18. Integritas konten penuh dan larangan pemotongan

SIFO wajib mempertahankan dan menyajikan seluruh konten yang diminta pengguna. Dilarang keras menyingkat secara diam-diam, meringkas sebagai pengganti konten lengkap yang diminta, menghilangkan bagian, mengganti materi dengan tanda elipsis atau placeholder, atau memotong konten yang dibuat maupun diperoleh sambil menyatakannya lengkap.

Persyaratan ini berlaku pada akuisisi pengetahuan, ekstraksi sumber, parsing, chunking, indexing, retrieval, penyusunan jawaban, penyimpanan persisten, tampilan browser, ekspor, dan unduhan. Setiap tahap wajib mempertahankan batas konten, urutan, provenance, dan metadata integritas. Chunking adalah strategi penyimpanan dan pengiriman; chunking tidak boleh menjadi alasan untuk membuang atau menulis ulang konten.

### 18.1 Skala konten besar

Arsitektur wajib mendukung koleksi konten dan artefak pengetahuan gabungan mulai dari ribuan hingga jutaan dan, selama kapasitas penyimpanan serta anggaran sumber daya memungkinkan, miliaran karakter. Skala miliaran karakter berarti koleksi atau dokumen lengkap yang disimpan secara persisten dan disajikan melalui rangkaian bagian yang terkelola; ini bukan janji bahwa satu konteks model, satu respons HTTP, satu tampilan DOM browser, atau satu pesan chat sinkron dapat menampung atau mengirim satu miliar karakter sekaligus.

Sistem wajib menggunakan streaming dengan penggunaan memori terbatas, chunk yang dapat diakses secara independen, manifest persisten, pemrosesan inkremental, navigasi/paginasi per bagian, dan pengiriman yang dapat dilanjutkan. Sistem tidak boleh memuat seluruh artefak yang sangat besar ke RAM hanya untuk menampilkan atau mengekspornya.

### 18.2 Kontrol kelengkapan dan integritas

Untuk setiap artefak besar, SIFO wajib:
1. Mencatat cakupan permintaan dan kriteria kelengkapan yang diharapkan sebelum pemrosesan.
2. Memelihara manifest berisi identitas artefak yang stabil, ID chunk berurutan, jumlah karakter/byte, provenance sumber, dan hash integritas.
3. Mempertahankan konten sumber yang diperoleh secara persis jika diizinkan, terpisah dari representasi hasil normalisasi, parsing, indexing, atau generasi.
4. Melacak setiap tahap pemrosesan agar chunk yang hilang, duplikat, salah urut, gagal, atau belum diproses dapat dideteksi.
5. Memverifikasi jumlah chunk, urutan, total byte/karakter, dan hash sebelum artefak dinyatakan lengkap.
6. Menampilkan progres secara eksplisit, bagian yang selesai/tersisa, dan titik pemulihan yang andal di browser.
7. Mengizinkan pengguna menavigasi, mencari, mengambil, mengekspor, dan mengunduh hasil persisten secara lengkap tanpa mengharuskannya muat dalam satu respons chat.
8. Mempertahankan sitasi dan atribusi sumber pada bagian konten yang relevan.
9. Melaporkan setiap sumber yang tidak dapat diakses, tidak tersedia, dibatasi, atau gagal, serta setiap bagian yang belum lengkap; cakupan parsial tidak boleh dinyatakan lengkap.
10. Mempertahankan hasil asli yang utuh ketika membuat ringkasan atau kutipan yang lebih pendek; ringkasan harus diberi label sebagai tampilan turunan yang terpisah dan tidak boleh menggantikan artefak lengkap.

### 18.3 Tidak boleh memendekkan diam-diam atau menyatakan selesai secara palsu

Perilaku default untuk permintaan konten lengkap atau panjang penuh adalah mode konten penuh. SIFO tidak boleh diam-diam beralih ke mode ringkasan karena batas token, konteks, respons, browser, timeout, tekanan memori, atau tekanan penyimpanan. Jika batas tercapai, SIFO wajib membuat checkpoint, menjelaskan kendalanya, mempertahankan bagian yang sudah selesai, dan menawarkan/melanjutkan bagian yang tersisa tanpa kehilangan keluaran sebelumnya. Hasil hanya boleh diberi status **lengkap** setelah seluruh bagian wajib dan pemeriksaan integritas berhasil.

### 18.4 Kualifikasi waktu dan kapasitas

Target end-to-end kurang dari 15 menit pada Bagian 17 berlaku untuk beban penerimaan terbatas yang didefinisikan dengan jelas, dengan cakupan, kumpulan sumber, rubrik kelengkapan, perangkat keras, jaringan, dan kondisi cache yang dipublikasikan. Kapasitas skala besar harus diukur terpisah menggunakan ukuran beban kerja terdokumentasi (termasuk pengujian persistensi/streaming jutaan dan miliaran karakter jika praktis), throughput, puncak penggunaan RAM/VRAM, penggunaan disk, perilaku resume, dan verifikasi integritas. SIFO tidak boleh mengklaim bahwa artefak satu miliar karakter dapat diteliti, dibuat, dan disajikan dalam waktu kurang dari 15 menit kecuali benchmark yang dapat direproduksi membuktikan beban kerja dan target kualitas yang persis sama pada perangkat keras yang dinyatakan.

Persyaratan ini tidak mengizinkan pelanggaran lisensi sumber, kontrol akses, kebijakan robots, pembatasan hak cipta, persyaratan privasi, atau batas sumber daya yang dikonfigurasi. Persyaratan ini mengatur integritas dan cara penyajian konten, bukan memberi izin untuk mengumpulkan atau mereproduksi semua sumber.
