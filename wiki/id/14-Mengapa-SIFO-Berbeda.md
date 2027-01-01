# Mengapa SIFO Berbeda

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Gagasan utama

**SIFO tidak dirancang menjadi antarmuka chat lain yang hanya meneruskan prompt ke server model milik pihak lain. SIFO dirancang menjadi platform yang mengelola siklus hidup model.**

Artinya, SIFO bertanggung jawab atas cara model yang didukung diimpor, diidentifikasi, divalidasi, disimpan, diorkestrasi, dieksekusi, dan disediakan untuk aplikasi. SQLite merupakan bagian inti arsitektur tersebut; Git menyediakan kontrol berversi dan riwayat rekayasa; runtime native SIFO menjalankan inferensi.

Implementasi saat ini adalah langkah eksperimental pertama yang berpusat pada OLMo 3 1B Stage 4 Instruct. Arsitektur yang lebih luas ditujukan untuk berkembang melampaui satu checkpoint tersebut.

## 1. SQLite lebih dari sekadar tempat menyimpan riwayat chat

Di banyak aplikasi, SQLite atau basis data lain hanya digunakan untuk pengaturan, log, atau riwayat percakapan. SIFO mengambil pendekatan berbeda.

Model store SIFO menggunakan SQLite untuk menyimpan:
- data tensor model dan chunk yang dapat diakses secara independen;
- nama tensor, bentuk, dtype, dan metadata;
- aset tokenizer, konfigurasi, dan template chat;
- identitas model, asal-usul, dan informasi integritas.

Runtime native membaca checkpoint tersimpan melalui lapisan penyimpanan SQLite SIFO. Matriks proyeksi besar dapat dibaca dalam ubin baris terbatas, sementara cache berbatas byte menyimpan hanya data yang diperlukan.

Ini membuat SQLite menjadi bagian dari arsitektur data model, bukan sekadar basis data pendukung chat. SQLite tetap merupakan lapisan penyimpanan: perhitungan jaringan saraf dilakukan runtime native.

## 2. Inferensi native milik SIFO

Jalur referensi OLMo 3 dibaca dan dieksekusi melalui komponen runtime SIFO. Jalur inferensi ini tidak membutuhkan daemon Ollama standar, perintah ollama serve, llama.cpp, atau server inferensi AI jarak jauh.

Perbedaan ini penting:
- SIFO memiliki jalur eksekusi model native untuk model yang telah didukung.
- API yang kompatibel Ollama hanyalah adapter protokol klien.
- Klien yang kompatibel dapat mengirim permintaan ke layanan SIFO, tetapi daemon Ollama standar bukan mesin yang menjalankan model SIFO.
- Tidak semua endpoint atau fitur Ollama diklaim kompatibel.

Jalur native saat ini berpusat pada OLMo 3 1B Stage 4 Instruct. Dukungan untuk model lain memerlukan adapter arsitektur, importer, tokenizer/prosesor, operator, dan pengujian yang sesuai.

## 3. SQLite-Git: penyimpanan runtime dan versioning rekayasa

SIFO memisahkan data runtime yang berubah dari sumber kebenaran rekayasa yang perlu ditinjau:

| Teknologi | Peran |
|---|---|
| SQLite | Tensor model, metadata, status orkestrasi, tugas, hasil, dan audit. |
| Git | Kode, skema, manifes, kebijakan, tes, dan riwayat perubahan. |
| Filesystem | File basis data, cache, unduhan sementara, dan data pengguna. |

Model tidak perlu ditambahkan ke riwayat Git hanya agar dapat dikelola. Sebaliknya, kode serta kebijakan yang menentukan cara model digunakan tetap bisa ditinjau dan dipulihkan melalui Git.

Mesin orkestrasi memvalidasi tindakan bertipe dan tidak memberikan shell bebas kepada model. Perubahan repositori memerlukan persetujuan eksplisit.

## 4. Satu fondasi untuk berbagai keluarga model

OLMo 3 merupakan implementasi referensi pertama, bukan satu-satunya model yang boleh dikelola SIFO. Visi Universal Model Factory adalah menyediakan siklus umum:
1. Memeriksa sumber, lisensi, dan revisi model yang tetap.
2. Memilih importer yang sesuai.
3. Memvalidasi tensor, konfigurasi, tokenizer/prosesor, dan aset pendukung.
4. Menyimpan data dalam format/manifes SIFO dan SQLite.
5. Memverifikasi hash, inventaris, serta integritas.
6. Memilih adapter arsitektur dan tugas yang sesuai.
7. Memvalidasi eksekusi Vulkan wajib terhadap referensi kebenaran CPU.
8. Menyatakan tingkat kompatibilitas berdasarkan bukti.

Keluarga potensial mencakup model bahasa decoder-only, encoder/embedding, reranker, encoder-decoder, vision encoder, vision-language, pengenalan ucapan, audio, multimodal, dan model diffusion. Ini adalah sasaran adapter masa depan, bukan daftar dukungan yang sudah tersedia.

## 5. Mengapa arsitektur ini berpotensi bernilai

Manfaat potensialnya bersifat arsitektural, bukan klaim benchmark yang belum terbukti:

- **Ketergantungan lebih kecil pada daemon inferensi terpisah:** jalur model native yang didukung dimiliki SIFO.
- **Data model dapat diperiksa:** metadata tensor, aset, dan informasi integritas berada di penyimpanan terstruktur.
- **Akses data terbatas:** runtime dapat meminta chunk/ubin tensor alih-alih memuat seluruh model sekaligus.
- **Orkestrasi persisten:** rencana, progres tugas, dan audit bertahan melewati satu permintaan dalam memori.
- **Perubahan dapat ditinjau:** operasi Git dibatasi dan aksi tulis membutuhkan persetujuan eksplisit.
- **Jalan menuju beragam model:** adapter impor/arsitektur memungkinkan keluarga baru ditambahkan tanpa mengganti prinsip penyimpanan inti.
- **Satu platform lokal:** manajemen model, inferensi, API, dan alur pengguna berkembang bersama.

Prinsip tersebut tidak otomatis membuat SIFO lebih cepat, lebih kecil, atau lebih akurat daripada runtime lain. Performa dan memori harus diukur dengan model, kuantisasi, panjang konteks, dan perangkat keras yang sebanding.

## 6. Implementasi saat ini dan ambisi masa depan

| Area | Posisi saat ini |
|---|---|
| SQLite tensor store | Diimplementasikan untuk jalur model terpilih, dengan metadata, chunk, dan pemeriksaan integritas. |
| Inferensi OLMo 3 native | Inferensi Vulkan wajib pada GPU kompatibel; graf CPU dipertahankan sebagai referensi dan fallback perangkat keras jika GPU kompatibel tidak ada. |
| Inferensi Vulkan | Komputasi Vulkan untuk operator graf yang didukung; residensi perangkat penuh dan penghapusan transfer masih menjadi pekerjaan rekayasa. |
| Orkestrasi SQLite-Git | Tindakan repositori bertipe, catatan run/tugas persisten, dan alur persetujuan tersedia. |
| Inferensi native tanpa Ollama | Jalur OLMo 3 native saat ini tidak membutuhkan Ollama atau llama.cpp. |
| API klien kompatibel Ollama | Subset eksperimental yang disajikan SIFO; bukan daemon Ollama standar. |
| Konversi model | Importer referensi serta impor/ekspor paket SIFO awal tersedia; cakupan keluarga luas masih pekerjaan masa depan. |
| Universal Model Factory | Arah arsitektur; setiap keluarga masih memerlukan adapter dan pengujian. |
| Model Council terfederasi penuh | Rancangan masa depan, belum menjadi subsistem produksi lengkap. |

## Chat yang dapat bekerja dengan file Anda

Visi produk SIFO melampaui prompt teks. Pengguna harus dapat melampirkan dokumen, spreadsheet, presentasi, gambar, kode sumber, audio, dan video ke percakapan. Fondasi unggah multi-file, penyimpanan SQLite, ekstraksi teks dokumen, pratinjau media, serta penghapusan telah tersedia.

Model OLMo 3 saat ini tetap berfokus pada teks. Gambar/audio/video dapat diunggah dan dipratinjau, tetapi pemahaman visual, OCR, transkripsi audio, ekstraksi keyframe, dan analisis video belum tersedia. SIFO tidak boleh mengklaim memahami format mentah hanya karena proses unggah berhasil.

Baca [Lampiran Chat dan Input Multimodal](16-Lampiran-Chat-dan-Input-Multimodal.md) untuk rincian dan tahapan.

## Lanjutkan membaca

- [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md)
- [Penyimpanan Model dan Paket](04-Penyimpanan-Model-dan-Paket.md)
- [Inferensi dan Arsitektur](05-Inferensi-dan-Arsitektur.md)
- [Rancangan Masa Depan dan Peta Jalan](10-Rancangan-Masa-Depan-dan-Peta-Jalan.md)
- [Referensi rekayasa Universal Model Factory](../../docs/UNIVERSAL-MODEL-FACTORY.md)
