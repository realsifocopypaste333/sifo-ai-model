# Penyimpanan Model dan Paket

## Prinsip: SQLite adalah bagian dari platform model

Di SIFO, SQLite tidak dibatasi untuk riwayat chat, pengaturan, atau log. Model store menggunakan SQLite untuk menyimpan data tensor model terpilih, metadata tensor, aset tokenizer/konfigurasi/template chat, dan catatan integritas.

SQLite menjadi bagian dari fondasi data model SIFO. Platform memiliki tempat terstruktur untuk mengidentifikasi, memverifikasi, dan mengakses data model melalui runtime milik SIFO. SQLite tidak melakukan perhitungan jaringan saraf; komputasi dilakukan runtime native SIFO.

## Mengapa data model tidak disimpan di Git?

Git cocok untuk kode sumber, skema, manifes, kebijakan, dan alur kerja. Bobot model yang besar serta basis data runtime yang sering berubah merupakan jenis data berbeda.

- **Git:** kode sumber, skema, manifes model, kebijakan, dan riwayat rekayasa yang dapat direproduksi.
- **SQLite:** tensor/chunk model, metadata, aset tokenizer/konfigurasi, dan catatan integritas.
- **Filesystem:** berkas basis data, unduhan sementara, log, cache media, dan ruang kerja pengguna.

Pemisahan SQLite-Git menjaga model store tetap terstruktur sekaligus mempertahankan riwayat perangkat lunak dan aturannya agar dapat ditinjau.

## Model terpilih dan asal-usulnya

> **Lisensi:** ketentuan model/checkpoint terpisah dari lisensi software SIFO AGPL. Baca [Register Lisensi dan Pemberitahuan Pihak Ketiga](21-Lisensi-dan-Pemberitahuan-Pihak-Ketiga.md) sebelum mengimpor, memaketkan, atau mendistribusikan ulang model.

Target saat ini adalah checkpoint **OLMo 3 1B Stage 4 Instruct** dari ArchSpace-Collection/OLMo3-1B-stage4-instruct.

Importer referensi membaca aset Safetensors dan menyimpan model ke SQLite model store SIFO. SIFO mencatat identitas model, revisi sumber, metadata tensor, dan aset pendukung. Lisensi serta asal-usul model upstream terpisah dari lisensi perangkat lunak SIFO.

Importer dan runtime memahami arsitektur. OLMo 3 tidak boleh diarahkan ke engine OLMo-1 lama hanya karena kedua nama model mengandung kata OLMo.

## Akses tensor yang dibatasi

SQLite model store membagi payload tensor menjadi chunk yang dapat diakses secara independen. Runtime OLMo 3 native dapat memeriksa metadata sebelum membaca payload, mengalirkan chunk terverifikasi, mengambil baris embedding atau wilayah matriks tertentu, memproses matriks proyeksi besar dalam ubin baris terbatas, dan memakai cache berbatas byte.

Ini adalah rancangan out-of-core: tujuannya menghindari salinan penuh model di RAM sekaligus. Rancangan ini tidak menghilangkan kebutuhan memori untuk aktivasi, workspace attention, KV cache, cache halaman SQLite, atau buffer GPU. Kebutuhan aktual tetap harus diukur pada perangkat keras target.

## Siklus integritas

Model yang didukung tidak boleh diumumkan siap dijalankan hanya karena berkasnya tersedia. Urutan validasi:
1. Identifikasi model dan revisi sumber yang tidak berubah.
2. Validasi arsitektur, konfigurasi, tokenizer, dan aset sumber.
3. Impor tensor ke SQLite.
4. Catat identitas tensor, bentuk, dtype, panjang byte, dan hash.
5. Verifikasi inventaris tersimpan serta integritas basis data.
6. Pastikan adapter eksekusi native yang cocok tersedia.
7. Tandai model tersedia hanya setelah pemeriksaan terkait berhasil.

Impor gagal atau tidak lengkap harus ditolak secara aman (fail closed).

## Paket portabel .sifomodel

Tata letak paket portabel awal berbasis direktori:

~~~text
contoh.sifomodel/
  manifest.json
  tensors/
    shard-00000.sqlite
  integrity/
    SHA256SUMS
~~~

Manifes menjelaskan identitas model, asal-usul upstream, arsitektur, kebutuhan adapter/runtime, inventaris tensor, hash, aset, dan kemampuan yang dinyatakan. Shard SQLite berisi catatan tensor terindeks dan aset model.

Paket adalah format pertukaran/ekspor, bukan keharusan tata letak live setiap instalasi SIFO. Saat impor, SIFO memvalidasi jalur paket, hash, inventaris, dan kebutuhan arsitektur sebelum model tersedia.

Contoh ekspor:

~~~bash
sifo model-export-sifo \
  --db ~/.local/share/sifo/models/olmo3-native.sqlite3 \
  --model-id olmo3-1b-stage4-instruct \
  --output ./olmo3-stage4.sifomodel
~~~

Contoh impor:

~~~bash
sifo model-import-sifo \
  --db ~/.local/share/sifo/models/imported.sqlite3 \
  --package ./olmo3-stage4.sifomodel
~~~

Checksum memverifikasi integritas; checksum tidak membuktikan identitas penerbit paket. Tanda tangan penerbit dan verifikasi keaslian adalah hal terpisah.

## Masa depan: satu siklus hidup untuk banyak keluarga model

Universal Model Factory bertujuan membuat berbagai model mengikuti proses umum: memeriksa sumber dan lisensi, memilih importer, memetakan tensor dan aset, membuat manifes berversi, menyimpan dan memverifikasi data di SQLite, memilih adapter arsitektur native yang kompatibel, lalu memvalidasi keluarannya.

Format sumber dan keluarga model lain merupakan target desain, bukan pernyataan bahwa semua format sudah dapat diimpor. Setiap arsitektur membutuhkan integrasi tokenizer/prosesor, graf dan dukungan operator, uji parity, serta kualifikasi perangkat kerasnya sendiri.

## Kebersihan penyimpanan

Jangan commit basis data model SQLite, bobot model, bagian unduhan rilis, virtual environment, cache model, rahasia, atau sesi privat. Lihat [Instalasi dan Operasional](03-Instalasi-dan-Operasional.md) serta [Keamanan dan Privasi](08-Keamanan-dan-Privasi.md).
