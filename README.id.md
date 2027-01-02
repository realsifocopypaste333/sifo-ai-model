> **KEBIJAKAN INFERENSI ABSOLUT — VULKAN WAJIB (NORMATIF, SEMUA FASE P0–P6)**  
> 1. Semua perintah inferensi model SIFO, installer, dan native server WAJIB menggunakan backend Vulkan secara default. `SIFO_BACKEND` default-nya `vulkan`; mode inferensi `auto` dan `cpu` tidak didukung.  
> 2. Utamakan GPU fisik kompatibel Vulkan. Jika tidak tersedia, gunakan Mesa Lavapipe/llvmpipe (software Vulkan). Keduanya tetap menggunakan API komputasi Vulkan.  
> 3. Jika GPU fisik maupun Mesa software Vulkan tidak dapat diinisialisasi, atau operasi/alokasi/dispatch Vulkan wajib gagal, hentikan proses dengan error yang jelas. Jangan lanjutkan instalasi atau inferensi dengan CPU.  
> 4. Komputasi aritmetika model dan inferensi CPU DILARANG. CPU hanya boleh menangani I/O SQLite/file/bobot model, staging RAM host terbatas, tokenisasi, penjadwalan/alur kontrol, HTTP/API, dan decoding teks.  
> 5. Jangan pernah beralih diam-diam ke inferensi NumPy CPU, OpenGL, SwiftShader, atau backend komputasi non-Vulkan lainnya.  
> 6. Kebijakan ini berlaku untuk development, tes, CI, packaging, installer, launcher, dan runtime produksi pada semua fase P0–P6. Runner CI software-only bukan bukti akselerasi GPU fisik.  
> 7. **Isolasi New Chat wajib:** tombol New Chat HARUS selalu membuat percakapan terpisah, termasuk ketika respons lain sedang streaming. Respons yang lama tetap terikat pada percakapan asal; pesan baru masuk ke antrean percakapan yang dipilih. ID percakapan, prompt, lampiran, riwayat, output streaming, indikator status, dan tombol Stop DILARANG bocor atau tercampur antarpercakapan. Ini adalah invariant wajib sebelum rilis dan memiliki tes regresi browser nyata.  
>
> Blok ini berwenang dan menggantikan semua pernyataan lama yang bertentangan. Vulkan wajib; Mesa software Vulkan adalah satu-satunya fallback komputasi, bukan inferensi CPU.

[Alur Pengujian Wajib Software Vulkan — semua branch](docs/REQUIRED-SOFTWARE-VULKAN-TESTING.md)

# SIFO — Platform AI Native Berbasis SQLite

> **Kebijakan backend inferensi wajib:** Utamakan GPU fisik kompatibel Vulkan. Hanya jika GPU fisik kompatibel Vulkan tidak tersedia, gunakan Mesa Vulkan software (Lavapipe/llvmpipe). Vulkan tetap menjadi API komputasi pada kedua kondisi. Jangan pindahkan komputasi model ke CPU biasa, OpenGL, SwiftShader, atau backend lain. Jika Mesa Vulkan tidak tersedia atau operasi Vulkan wajib gagal, hentikan dengan diagnostik jelas. CPU boleh menangani I/O SQLite/file, staging RAM host terbatas, tokenisasi/alur kontrol, dan pengujian referensi independen.

<p align="center"><strong>Satu platform. Penyimpanan model berbasis SQLite. Runtime inferensi milik SIFO sendiri.</strong></p>
<p align="center"><em>Kelola, periksa, dan jalankan model AI di komputer sendiri—tanpa menjadikan Ollama atau llama.cpp sebagai mesin inferensi di baliknya.</em></p>

**SIFO** adalah platform AI eksperimental dengan pendekatan local-first. Gagasan utamanya: **platform AI seharusnya mengelola seluruh siklus hidup model, bukan sekadar menyediakan jendela chat di depan runtime milik proyek lain.**

SIFO menggabungkan penyimpanan model berbasis SQLite, orkestrasi SQLite-Git yang persisten, jalur inferensi native SIFO, serta antarmuka web lokal dengan pencarian web dan media langsung. Arah jangka panjangnya adalah menyediakan fondasi bersama untuk mengimpor, memvalidasi, mengelola, dan menjalankan berbagai keluarga model AI melalui satu platform yang konsisten.

> **Status saat ini (branch `sifo-ai-native-004`):** runtime referensi OLMo 3 1B Stage 4 Instruct menggunakan graf DeviceTensor-chained Vulkan yang mempertahankan aktivasi tersembunyi, Q/K/V, intermediate attention dan residual/MLP, KV ring cache, hidden state akhir, logits, serta sampling di perangkat di antara operator dependen. Bobot model menggunakan cache Vulkan terbatas jika aman, atau streaming tile terbatas dari SQLite. Implementasi P4/P5/P6-SOFTWARE dan parity checkpoint penuh Mesa Vulkan tercatat sebagai terverifikasi pada spesifikasi shader. Kualifikasi GPU fisik dan penerimaan performa Vulkan-max tetap terpisah dan berstatus NOT_RUN. Inferensi model wajib Vulkan pada semua mesin: utamakan GPU fisik kompatibel, lalu Mesa Lavapipe/llvmpipe jika GPU fisik tidak tersedia. Jika kedua jalur tidak dapat digunakan, hentikan dengan error; inferensi model CPU dilarang. Lihat [spesifikasi shader Vulkan](docs/VULKAN-SHADER-SPEC.md) untuk detail implementasi dan gerbang penerimaan tersisa.

<p align="center">
  <a href="wiki/id/Home.md"><strong>Wiki Bahasa Indonesia</strong></a> ·
  <a href="README.md"><strong>English README</strong></a> ·
  <a href="wiki/id/14-Mengapa-SIFO-Berbeda.md"><strong>Mengapa SIFO Berbeda</strong></a> ·
  <a href="wiki/id/02-Mulai-Menggunakan-SIFO.md"><strong>Mulai Menggunakan SIFO</strong></a> ·
  <a href="https://github.com/realsifocopypaste333/sifo-ai-model/issues"><strong>Kontribusi / Laporkan Masalah</strong></a>
</p>

---

## Gagasan di balik SIFO

Banyak penerapan AI bergantung pada server inferensi terpisah untuk memuat dan menjalankan model. SIFO mengeksplorasi pendekatan yang lebih terpadu: **data model, identitas model, orkestrasi, dan eksekusi dikelola sebagai bagian dari satu sistem yang dimiliki SIFO.**

SQLite bukan hanya tempat menyimpan riwayat percakapan. SIFO menggunakannya sebagai fondasi data model yang terstruktur. Tensor model dan aset pendukung dapat disimpan di SQLite, diverifikasi dengan metadata integritas, lalu dibaca runtime native dalam potongan yang terukur. Mesin orkestrasi terpisah yang juga menggunakan SQLite menyimpan rencana, status tugas, hasil, dan catatan audit. Git memberi versi pada kode, skema, manifes, serta kebijakan yang menentukan perilaku sistem.

Hasilnya bukan sekadar antarmuka baru untuk server model yang sudah ada. SIFO mengembangkan arsitektur yang berbeda untuk membangun dan mengoperasikan platform AI lokal.

## Apa yang membedakan SIFO?

### 1. SQLite menjadi bagian dari arsitektur model

SQLite di SIFO bukan hanya basis data percakapan. Model store menyimpan tensor, metadata tensor, aset tokenizer/konfigurasi/template chat, dan informasi integritas.

Runtime native dapat membaca potongan tensor dan ubin matriks tertentu dari SQLite tanpa harus memuat seluruh model sekaligus ke memori. Ini menjadi fondasi untuk akses data bertahap, terukur, dan dapat diverifikasi.

### 2. Inferensi native—bukan pembungkus Ollama atau llama.cpp

Backend inferensi produksi SIFO WAJIB menggunakan Vulkan pada setiap mesin. Utamakan GPU fisik yang kompatibel; gunakan Mesa software Vulkan hanya jika GPU fisik tidak tersedia. Operator model yang sudah didukung graf Vulkan harus berjalan di GPU; operator yang belum tersedia atau alokasi perangkat yang gagal harus menghasilkan error eksplisit, bukan dijalankan di CPU. Inferensi model CPU-only dilarang pada semua mesin; jika GPU fisik kompatibel tidak tersedia, gunakan Mesa software Vulkan. Jika kedua adapter Vulkan tidak dapat digunakan, inferensi harus gagal. CPU tetap menangani I/O SQLite/file, staging RAM host terbatas, tokenisasi/alur kontrol, dan tes referensi.

**Jalur inferensi native ini tidak membutuhkan daemon Ollama standar, perintah ollama serve, llama.cpp, atau llama-server.** SIFO juga menyediakan antarmuka HTTP yang kompatibel dengan sebagian protokol Ollama agar aplikasi klien yang sesuai dapat terhubung. Adapter protokol itu hanyalah pintu komunikasi ke SIFO, bukan mesin yang menjalankan model.

### 3. Orkestrasi SQLite-Git

SIFO menggunakan SQLite untuk menyimpan catatan orkestrasi yang persisten: repositori terdaftar, rencana, status tugas, hasil, dan peristiwa audit. Git menjalankan operasi repositori yang ruang lingkupnya dibatasi.

Lapisan orkestrasi memvalidasi tindakan bertipe, bukan memberikan akses shell tanpa batas kepada model. Pemeriksaan hanya-baca dipisahkan dari perubahan yang memerlukan persetujuan eksplisit. Ini menjadi fondasi alur kerja berbantuan AI yang transparan, dapat dipulihkan, dan dapat ditinjau.

### 4. Jalan menuju banyak keluarga model

OLMo 3 adalah implementasi referensi saat ini, bukan batas akhir SIFO. Rancangan jangka panjang Universal Model Factory bertujuan membawa berbagai model pralatih ke siklus hidup yang dikelola SIFO: memeriksa sumber, memvalidasi asal-usul dan lisensi, mengimpor tensor serta aset, memilih adapter arsitektur, memverifikasi model tersimpan, lalu menjalankannya melalui runtime native SIFO.

Cakupan yang dituju meliputi model bahasa, embedding, reranking, visi, ucapan, audio, dan multimodal. Setiap keluarga memerlukan importer, dukungan tokenizer atau prosesor, operator native, dan pengujian kompatibilitasnya sendiri. **Ini adalah arah pengembangan; dukungan universal untuk semua model belum tersedia.**

### 5. Satu platform dengan batas tanggung jawab yang jelas

| Komponen | Tanggung jawab SIFO |
|---|---|
| SQLite model store | Tensor model, metadata, aset, dan catatan integritas. |
| SQLite orchestration | Rencana, status tugas, hasil, dan riwayat audit. |
| Git | Kode sumber, skema, manifes, kebijakan, dan alur kerja berversi. |
| Runtime native | Menjalankan model yang didukung tanpa menyerahkan inferensi ke Ollama atau llama.cpp. |
| Layanan dan UI SIFO | Chat lokal, akses API, dan hasil pencarian langsung yang terpisah. |

Pemisahan ini disengaja: bobot model tidak disimpan di Git, dan runtime native tidak disamakan dengan protokol kompatibilitas klien.

## Yang dapat dicoba sekarang

- **Chat AI lokal** melalui antarmuka browser SIFO.
- **Kontrol generasi yang dapat diatur**, termasuk temperature, top-p, dan panjang jawaban hingga 1.024 token baru per respons.
- **Inferensi OLMo 3 berbasis SQLite** melalui runtime native SIFO.
- **Inferensi model wajib Vulkan** pada semua mesin: jalur referensi OLMo 3 saat ini menggunakan graf DeviceTensor-chained Vulkan dengan aktivasi, KV cache, logits, dan sampling resident di perangkat. Bobot SQLite menggunakan cache resident terbatas atau streaming tile. Kualifikasi software Vulkan berbeda dari kualifikasi GPU fisik; inferensi model CPU dilarang.
- **Pencarian langsung** untuk web, berita, dan Wikipedia dari antarmuka chat.
- **Penelusuran gambar, video, musik, dan audio** dengan tampilan hasil serta paginasi terpisah.
- **Layanan HTTP milik SIFO** dengan subset kompatibilitas Ollama eksperimental untuk aplikasi klien.
- **Impor/ekspor paket model .sifomodel** yang dikelola SIFO.

Inferensi lokal SIFO dirancang berjalan di komputer pengguna. Pencarian web/media, pratinjau sumber, unduhan installer, dan pengambilan model membutuhkan koneksi internet.

**Invariant isolasi New Chat:** membuat percakapan baru tidak boleh terhalang oleh respons yang sedang berjalan. Respons lama berlanjut di chat asal, sedangkan pesan pada chat baru masuk antrean terpisah dengan riwayat dan lampirannya sendiri. Indikator streaming dan tombol Stop hanya berlaku pada percakapan yang memiliki request aktif.

## Unggah file dan chat multimodal

Chat SIFO dirancang sebagai ruang kerja untuk **file pengguna sekaligus pertanyaan mereka**. Pengguna dapat melampirkan dokumen, PDF, spreadsheet, presentasi, gambar, kode sumber, audio, dan video langsung ke percakapan.

**Lampiran file sudah tersedia.** Gunakan tombol Lampirkan File atau seret file ke area penulisan pesan. Beberapa file dapat ditambahkan sekaligus, statusnya ditampilkan, media yang didukung dapat dipratinjau, dan lampiran dapat diunduh atau dihapus dari percakapan.

Implementasi saat ini menerima PDF umum, DOCX/ODT/RTF, TXT/Markdown, CSV/TSV, XLSX, PPTX, kode sumber, gambar, audio, dan video. File asli dialirkan ke basis data lampiran SQLite lokal yang terpisah dalam potongan terbatas, disertai hash file dan referensi yang terikat ke percakapan. SIFO tidak menetapkan kuota byte tetap per file, per batch, atau per percakapan; kapasitas praktis bergantung pada ruang penyimpanan yang tersedia. Antarmuka saat ini menerima hingga 8 file per permintaan unggah dan 12 file per percakapan. Teks dari dokumen yang didukung diekstrak secara lokal dan dapat dimasukkan ke konteks chat.

**Batas kemampuan modalitas:** model referensi OLMo 3 berfokus pada teks. Gambar, audio, dan video saat ini dapat diunggah serta dipratinjau, tetapi pemahaman langsung atas data visual/audio/video, OCR, transkripsi, dan analisis video berbasis timestamp belum diimplementasikan. PDF hasil pemindaian juga memerlukan OCR sebelum gambar halamannya dapat dipahami. File asli berukuran besar tetap disimpan secara utuh; ekstraksi teks otomatis memiliki jendela input parser tersendiri sebesar 64 MiB, dan ekspansi dokumen terkompresi juga dibatasi. File yang melampaui jendela parser tetap dapat diunduh, tetapi tidak otomatis diekstrak ke konteks chat. Baca spesifikasi [Lampiran Chat dan Input Multimodal](wiki/id/16-Lampiran-Chat-dan-Input-Multimodal.md) untuk format, batas, dan tahapan berikutnya.

## Mencoba SIFO di Linux

Installer saat ini menargetkan Linux berbasis Debian 64-bit dan membutuhkan Python 3.11 atau lebih baru. Installer memeriksa ruang disk yang diperlukan sebelum memasang dependensi atau mengunduh basis data model.

~~~bash
git clone --branch sifo-ai-native-004 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
./install.sh
~~~

Installer default menggunakan `SIFO_BACKEND=vulkan`, menguji compute Vulkan, dan berhenti jika GPU fisik maupun Mesa software Vulkan tidak dapat diinisialisasi. Inferensi CPU tidak pernah diaktifkan. Setelah verifikasi model berhasil, installer menjalankan SIFO dan meminta browser bawaan desktop untuk membuka:

**http://127.0.0.1:11435/**

Perintah sehari-hari:

~~~bash
sifo-start
sifo-status
sifo-logs
sifo-stop
~~~

Installer menjalankan SIFO satu kali setelah instalasi. Installer tidak mengatur startup otomatis saat login atau boot. Pada komputer tanpa desktop grafis, URL akan ditampilkan agar dapat dibuka secara manual.

Mulailah dari [Panduan Memulai](wiki/id/02-Mulai-Menggunakan-SIFO.md), lalu baca [Instalasi dan Operasional](wiki/id/03-Instalasi-dan-Operasional.md).

## Kemampuan saat ini dan batas yang perlu diketahui

Target referensi native SIFO saat ini adalah **OLMo 3 1B Stage 4 Instruct**. Graf CPU dipertahankan hanya sebagai oracle referensi/kebenaran. Runtime mengutamakan GPU fisik kompatibel Vulkan dan menggunakan Mesa Lavapipe/llvmpipe hanya jika GPU fisik tidak tersedia; jika Vulkan tidak tersedia atau gagal, inferensi berhenti.

Graf CPU dipertahankan sebagai oracle referensi kebenaran, bukan fallback inferensi. Runtime mengutamakan GPU fisik kompatibel Vulkan; hanya jika tidak tersedia, runtime menggunakan Mesa Vulkan software (Lavapipe/llvmpipe). Jika keduanya tidak tersedia atau operasi Vulkan wajib gagal, inferensi berhenti dengan diagnostik yang jelas. CPU tetap menangani I/O SQLite/file, staging RAM host terbatas, pengambilan embedding, tokenisasi, dan alur kontrol. Aktivasi OLMo 3, intermediate attention/MLP, KV-cache, logits, dan sampling tersambung di Vulkan; bobot model di-cache jika memenuhi anggaran memori aman, atau dialirkan dari SQLite dalam tile terbatas. P5 dan P6-SOFTWARE telah diverifikasi; kualifikasi GPU fisik tetap merupakan pengujian terpisah dan berstatus NOT_RUN. Lihat [gerbang penerimaan Vulkan GPU-resident end-to-end](docs/VULKAN-SHADER-SPEC.md#end-to-end-olmo-3-gpu-resident-execution-gate).

Mesin orkestrasi SQLite-Git menyimpan dan memvalidasi tindakan alur kerja. Jalur perencanaan deterministik tidak membutuhkan model eksternal; adapter perencanaan model opsional yang terpisah dapat menggunakan endpoint kompatibel Ollama jika dipilih secara eksplisit. Integrasi opsional itu berbeda dari dan tidak diperlukan oleh inferensi OLMo native SIFO.

Antarmuka kompatibilitas Ollama saat ini merupakan subset protokol eksperimental. Ini tidak berarti daemon Ollama standar menjalankan model SIFO atau semua endpoint API Ollama didukung.

Lihat [Mengapa SIFO Berbeda](wiki/id/14-Mengapa-SIFO-Berbeda.md) dan [Gambaran Umum Proyek](wiki/id/01-Gambaran-Umum-Proyek.md) untuk rincian kemampuan.

## Masa depan: rumah bersama untuk banyak model AI

Tujuan jangka panjang SIFO adalah membuat konversi dan eksekusi model lebih sistematis. Alih-alih membuat tumpukan penyimpanan dan orkestrasi yang sepenuhnya terpisah untuk setiap model, SIFO ingin menyediakan manifes model umum, adapter impor, adapter arsitektur, fondasi SQLite-Git bersama, dan backend eksekusi native yang divalidasi terhadap keluaran referensi serta perangkat keras nyata.

Pada akhirnya, cakupan tersebut dapat melampaui chat teks: embedding, reranking, visi, ucapan, audio, dan multimodal merupakan keluarga adapter potensial. Chat juga ditujukan untuk menerima dokumen dan media sebagai lampiran utama, diproses secara lokal dan diarahkan hanya ke model yang kompatibel. SIFO hanya akan menyatakan suatu model didukung setelah importer, jalur eksekusi, dan pengujiannya membuktikan hal tersebut.

Baca [Rancangan Masa Depan dan Peta Jalan](wiki/id/10-Rancangan-Masa-Depan-dan-Peta-Jalan.md) serta referensi [Universal Model Factory](docs/UNIVERSAL-MODEL-FACTORY.md).

## Dokumentasi

- [Branch, Sinkronisasi Bersih, dan Instalasi Lokal](wiki/id/19-Branch-dan-Sinkronisasi-Bersih.md)
- [Pengaturan dan Konfigurasi](wiki/id/20-Pengaturan-dan-Konfigurasi.md) — preferensi browser, kontrol generasi, knowledge memory, privasi, dan konfigurasi layanan Linux.
- [Panduan teknis branch dan instalasi](docs/id/BRANCHING-AND-CLEAN-SYNC.md)
- [Wiki Bahasa Indonesia](wiki/id/Home.md) · [Wiki Bahasa Inggris](wiki/Home.md)
- [Mengapa SIFO Berbeda](wiki/id/14-Mengapa-SIFO-Berbeda.md)
- [Orkestrasi SQLite-Git](wiki/id/15-Orkestrasi-SQLite-Git.md)
- [Lampiran Chat dan Input Multimodal](wiki/id/16-Lampiran-Chat-dan-Input-Multimodal.md)
- [Membangun SIFO dari Nol](wiki/id/17-Membangun-SIFO-dari-Nol.md)
- [Indeks referensi teknis Bahasa Indonesia](docs/id/README.md)

## Pembelajaran Berkelanjutan & Memori Pengetahuan

Native Chat mendukung memori pengetahuan SQLite lintas percakapan yang bersifat opt-in. Pengguna secara eksplisit menyimpan percakapan, dapat menyetujui teks hasil ekstraksi lampiran secara terpisah, meninjau record, mencarinya kembali, dan memilih apakah hanya pengetahuan reviewed yang boleh menjadi rujukan jawaban native berikutnya. Memori retrieval ini tidak otomatis melatih ulang bobot model. Baca [panduan teknis](docs/id/CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md) dan [bab Wiki](wiki/id/18-Pembelajaran-Berkelanjutan-dan-Memori-Pengetahuan.md).

## Kontribusi

SIFO adalah proyek rekayasa open-source yang terus berkembang. Laporan bug yang dapat direproduksi, pengujian, perbaikan dokumentasi, dan kontribusi kode yang ditinjau dengan baik sangat dihargai. Sertakan sistem operasi, versi Python, perintah yang dijalankan, dan keluaran kesalahan yang relevan. Jangan pernah menyertakan kata sandi, token akses, kunci privat, atau data pribadi.

Baca [Kebijakan Keamanan](SECURITY.md) untuk pelaporan kerentanan secara bertanggung jawab.

## Lisensi

Metadata proyek menyatakan **AGPL-3.0-or-later**. Namun, pohon repository saat ini belum memiliki teks berkas root \`LICENSE\` maupun paket pemberitahuan pihak ketiga yang terpusat. Ini merupakan kekurangan dokumentasi/distribusi yang perlu dibereskan sebelum menyiapkan rilis. Baca [Register Lisensi](wiki/id/21-Lisensi-dan-Pemberitahuan-Pihak-Ketiga.md) dan [referensi kepatuhan teknis](docs/id/LICENSES-AND-THIRD-PARTY-NOTICES.md).

Lisensi software SIFO tidak melisensikan ulang checkpoint model, dataset pelatihan, dependensi Python, paket sistem operasi, font, konten web/media, atau unggahan pengguna. Manifest checkpoint OLMo 3 Stage 4 saat ini menandai lisensinya belum terverifikasi, sedangkan manifest Molmo3-4B mencatat Apache-2.0 tetapi peninjauan dataset/ketentuan penggunaan masih terbuka. Periksa ketentuan setiap artefak sebelum redistribusi atau penggunaan komersial.

---

**Kebijakan bahasa:** dokumen Inggris dipertahankan sebagai pasangan sumber. Versi Indonesia disimpan terpisah dan harus diperbarui dalam perubahan yang sama setiap kali sumber Inggris berubah. Perbedaan status implementasi, perintah, parameter, batas, atau tautan dianggap sebagai kesalahan dokumentasi.
