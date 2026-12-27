# Gambaran Umum Proyek

## Apa itu SIFO?

**SIFO adalah platform AI eksperimental dengan pendekatan local-first yang dirancang untuk mengelola siklus hidup model.** SIFO tidak hanya menampilkan antarmuka chat di depan server inferensi terpisah; SIFO membangun penyimpanan model, orkestrasi, dan jalur eksekusi native miliknya sendiri.

Model referensi native saat ini adalah **OLMo 3 1B Stage 4 Instruct**. SIFO mengimpor checkpoint ke SQLite dan mengeksekusinya melalui runtime yang dikelola SIFO. Platform juga mencakup mesin orkestrasi SQLite-Git, chat web lokal, pencarian langsung web/media, dan antarmuka HTTP eksperimental untuk kompatibilitas klien.

SIFO bukan layanan AI cloud, bukan distribusi Ollama yang sekadar diganti namanya, dan bukan klaim bahwa setiap model yang tersedia sudah dapat dijalankan.

## Arsitektur SIFO secara ringkas

~~~text
Checkpoint model
      |
      v
Importer + validasi SIFO
      |
      v
SQLite model store
      |
      v
Runtime model native SIFO
      |
      v
API lokal SIFO + chat browser

Orkestrasi SQLite <----> Git repository
      ^
      |
Permintaan pengguna -> planner bertipe -> validasi dan persetujuan
~~~

SQLite menyediakan penyimpanan data model dan status yang terstruktur. Git memberi versi pada kode serta kontrak rekayasa. Runtime native menjalankan model. Lapisan layanan menghubungkan runtime ke browser dan klien yang kompatibel.

## Komponen utama

1. **SQLite model store** — menyimpan metadata model, tensor yang dipotong menjadi beberapa bagian, aset tokenizer/konfigurasi, dan hash integritas.
2. **Importer checkpoint** — mengimpor checkpoint upstream yang dipatok ke revisi tetap.
3. **Runtime native** — membaca checkpoint SQLite dan menjalankan graf OLMo 3 yang didukung.
4. **Layanan lokal dan browser chat** — menyediakan API HTTP dan antarmuka pengguna.
5. **Orkestrasi SQLite-Git** — menyimpan rencana dan hasil, memvalidasi tindakan, serta meminta persetujuan sebelum perubahan repositori.
6. **Lampiran chat** — menyimpan file pengguna dalam basis data SQLite terpisah dan mengekstrak teks dari format dokumen yang didukung.
7. **Alur pengembang/rilis** — pengujian, validasi, pemaketan, dan installer.

## Status implementasi

| Area | Status saat ini |
|---|---|
| Penyimpanan tensor SQLite | Tersedia untuk jalur model terpilih, termasuk metadata, chunk, dan pemeriksaan integritas. |
| Inferensi OLMo 3 native | Jalur generasi CPU tersedia dengan alur penerimaan checkpoint penuh. |
| Vulkan | Akselerasi perkalian matriks padat; seluruh graf belum dijalankan di GPU. |
| Orkestrasi SQLite-Git | Tindakan repositori bertipe, catatan run/tugas persisten, dan alur persetujuan tersedia. |
| Inferensi native tanpa Ollama | Jalur OLMo 3 native tidak membutuhkan Ollama atau llama.cpp. |
| API kompatibel Ollama | Subset eksperimental yang disajikan oleh layanan SIFO; bukan daemon Ollama standar. |
| Konversi model | Importer referensi dan impor/ekspor paket SIFO awal tersedia; cakupan banyak keluarga masih pekerjaan mendatang. |
| Universal Model Factory | Arah arsitektur; tiap keluarga model masih membutuhkan adapter dan pengujian. |
| Federasi penuh dan Model Council | Rancangan masa depan, belum menjadi subsistem produksi yang selesai. |
| Lampiran | Unggah banyak file, penyimpanan SQLite, ekstraksi teks dokumen, pratinjau media, dan penghapusan tersedia. |
| Pemahaman media mentah | OCR, pemahaman gambar, transkripsi audio, dan analisis video belum tersedia. |

## Mengapa memakai SQLite dan Git bersama?

Git cocok untuk kode sumber, skema, manifes, kebijakan, dan riwayat perubahan yang perlu ditinjau. SQLite cocok untuk data model terstruktur, tensor, status tugas, dan catatan operasional. File basis data, cache, unduhan sementara, dan data pengguna tetap berada di filesystem lokal.

Pemisahan ini membuat data model tidak perlu dimasukkan ke riwayat Git, sementara aturan dan kode yang mengelolanya tetap dapat ditinjau serta diberi versi.

## Batas klaim

Keberhasilan mengunduh checkpoint atau memasukkan tensor ke SQLite tidak otomatis berarti model bisa dijalankan. Setiap model memerlukan importer, pemetaan tensor, tokenizer/prosesor, operator graf, pengujian kesetaraan keluaran, pengukuran sumber daya, dan validasi perangkat keras yang sesuai.

Jangan menyebut SIFO sebagai runtime full-GPU, jangan menganggap API kompatibel Ollama sama dengan daemon Ollama, dan jangan menyatakan seluruh model multimodal telah dipahami hanya karena file dapat diunggah.

## Lampiran file dan arah multimodal

Pengguna dapat melampirkan banyak file, menyeret file ke chat, menyimpan file asli dalam SQLite, mengekstrak teks dari format dokumen yang didukung, melihat pratinjau media, lalu mengunduh atau menghapus lampiran. Konten hasil ekstraksi diperlakukan sebagai data tidak tepercaya dan hanya dimasukkan ke konteks ketika lampiran dirujuk secara eksplisit oleh pesan.

Model OLMo 3 saat ini tetap berfokus pada teks. Gambar, audio, dan video dapat diunggah serta dipratinjau, tetapi OCR, pemahaman visual, transkripsi, ekstraksi keyframe, dan analisis media berbasis waktu masih merupakan pekerjaan mendatang.

## Lanjutkan membaca

- [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md)
- [Penyimpanan Model dan Paket](04-Penyimpanan-Model-dan-Paket.md)
- [Inferensi dan Arsitektur](05-Inferensi-dan-Arsitektur.md)
- [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md)
- [Lampiran Chat dan Input Multimodal](16-Lampiran-Chat-dan-Input-Multimodal.md)
