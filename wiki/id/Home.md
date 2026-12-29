# Wiki SIFO — Bahasa Indonesia

Selamat datang di dokumentasi **SIFO — platform AI native berbasis SQLite**.

Gagasan utama SIFO adalah mengelola siklus hidup model sendiri: mengimpor dan memverifikasi model yang didukung, menyimpan data model di SQLite, menyimpan orkestrasi secara persisten di SQLite, memberi versi pada platform melalui Git, serta mengeksekusi model yang didukung lewat runtime native SIFO.

Implementasi saat ini merupakan jalur referensi eksperimental untuk OLMo 3. Visi jangka panjangnya adalah fondasi bersama bagi banyak keluarga model, masing-masing ditambahkan melalui importer dan adapter arsitektur yang telah divalidasi.

**Bahasa:** [Indonesia](Home.md) · [English](../Home.md) · [README Indonesia](../../README.id.md) · [English README](../../README.md)

## Mulai dari sini

- [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md) — arsitektur, keunggulan, batas implementasi, dan visi konversi model jangka panjang.
- [Gambaran Umum Proyek](01-Gambaran-Umum-Proyek.md) — fitur yang telah tersedia, batasan, dan status eksperimental.
- [Mulai Menggunakan SIFO](02-Mulai-Menggunakan-SIFO.md) — instalasi lokal pertama dan cara membuka chat.
- [Pengaturan dan Konfigurasi](20-Pengaturan-dan-Konfigurasi.md) — tampilan, generasi, memori, privasi, dan pengaturan launcher Linux.
- [Lisensi dan Pemberitahuan Pihak Ketiga](21-Lisensi-dan-Pemberitahuan-Pihak-Ketiga.md) — AGPL, dependensi Python, lisensi model, paket sistem, dan kekurangan kepatuhan.
- [Membangun SIFO dari Nol](17-Membangun-SIFO-dari-Nol.md) — panduan teknis dari checkout bersih hingga penyimpanan SQLite, impor model, inferensi native, orkestrasi, chat, pengujian, dan paket rilis.
- [Pembelajaran Berkelanjutan dan Memori Pengetahuan](18-Pembelajaran-Berkelanjutan-dan-Memori-Pengetahuan.md) — memori SQLite opt-in, peninjauan manusia, dan retrieval lintas percakapan.
- [Instalasi dan Operasional](03-Instalasi-dan-Operasional.md) — prasyarat, pemeriksaan ruang disk, perintah layanan, dan pencopotan.
- [Branch dan Sinkronisasi Bersih](19-Branch-dan-Sinkronisasi-Bersih.md) — branch integrasi aktif `sifo-ai-native-004`, verifikasi MATCH lokal, pembaruan aman, dan instalasi dari checkout yang sudah ada.

## Cara kerja SIFO

- [Penyimpanan Model dan Paket](04-Penyimpanan-Model-dan-Paket.md)
- [Inferensi dan Arsitektur](05-Inferensi-dan-Arsitektur.md)
- [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md)
- [Lampiran Chat dan Input Multimodal](16-Lampiran-Chat-dan-Input-Multimodal.md)
- [Pembelajaran Berkelanjutan dan Memori Pengetahuan](18-Pembelajaran-Berkelanjutan-dan-Memori-Pengetahuan.md)
- [Pencarian Web dan Media](06-Pencarian-Web-dan-Media.md)
- [API HTTP dan Kompatibilitas Klien](07-API-HTTP-dan-Kompatibilitas-Klien.md)

## Untuk pengembang dan operator

- [Keamanan dan Privasi](08-Keamanan-dan-Privasi.md)
- [Panduan Pengembang](09-Panduan-Pengembang.md)
- [Rancangan Masa Depan dan Peta Jalan](10-Rancangan-Masa-Depan-dan-Peta-Jalan.md)
- [Pemecahan Masalah](11-Pemecahan-Masalah.md)
- [Glosarium](12-Glosarium.md)
- [Indeks Referensi Rekayasa](13-Indeks-Referensi-Rekayasa.md)

## Mana yang sudah tersedia dan mana yang masih direncanakan?

Referensi native saat ini adalah OLMo 3 1B Stage 4 Instruct, disimpan di SQLite dan dieksekusi oleh runtime native SIFO. Pada GPU fisik kompatibel Vulkan, Vulkan wajib menjalankan seluruh komputasi model; inferensi model melalui CPU hanya diizinkan jika GPU fisik kompatibel Vulkan tidak tersedia. Pembacaan tensor SQLite dan staging RAM host terbatas boleh menggunakan CPU, tetapi staging RAM hanya jalur transfer ke Vulkan, bukan inferensi CPU. Tensor/KV-cache yang sepenuhnya resident di perangkat serta attention/MLP/logits end-to-end melalui Vulkan masih merupakan pekerjaan acceptance yang belum selesai. Mesin orkestrasi SQLite-Git menyediakan tindakan deterministik tanpa model, serta konektor perencana opsional yang kompatibel dengan Ollama. Inferensi OLMo native tidak membutuhkan daemon Ollama standar atau llama.cpp.

Ambisi untuk mengonversi dan menjalankan berbagai model bahasa, visi, audio, dan multimodal merupakan tujuan arsitektur jangka panjang. Setiap keluarga model membutuhkan importer, dukungan tokenizer/prosesor, operator native, dan pengujian kompatibilitasnya sendiri. Chat saat ini mendukung unggah beberapa file, penyimpanan berbasis SQLite, ekstraksi dokumen, dan pratinjau media. Pemahaman penuh atas gambar, audio, dan video masih memerlukan prosesor lokal serta model yang kompatibel.

Baca [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md) untuk penjelasan lengkap.

## Versi dan sinkronisasi dokumen

Halaman Wiki Inggris dipertahankan di direktori wiki utama sebagai pasangan sumber. Terjemahan Indonesia berada di direktori id dengan nama berpadanan. Jika fitur, perintah, parameter, batas, atau status berubah, kedua halaman harus diperbarui dalam perubahan yang sama. Terjemahan yang belum diverifikasi tidak boleh disamarkan sebagai sudah sinkron.
