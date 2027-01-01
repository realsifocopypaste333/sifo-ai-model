# Wiki SIFO — Bahasa Indonesia

Selamat datang di dokumentasi **SIFO — platform AI native berbasis SQLite**.

Gagasan utama SIFO adalah mengelola siklus hidup model sendiri: mengimpor dan memverifikasi model yang didukung, menyimpan data model di SQLite, menyimpan orkestrasi secara persisten di SQLite, memberi versi pada platform melalui Git, serta mengeksekusi model yang didukung lewat runtime native SIFO.

Implementasi saat ini merupakan jalur referensi eksperimental untuk OLMo 3. Visi jangka panjangnya adalah fondasi bersama bagi banyak keluarga model, masing-masing ditambahkan melalui importer dan adapter arsitektur yang telah divalidasi.

**Bahasa:** [Indonesia](Home.md) · [English](../Home.md) · [README Indonesia](../../README.id.md) · [English README](../../README.md)

## Mulai dari sini

- [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md) — arsitektur, keunggulan, batas implementasi, dan visi jangka panjang.
- [Gambaran Umum Proyek](01-Gambaran-Umum-Proyek.md) — fitur tersedia, batasan dan status eksperimental.
- [Mulai Menggunakan SIFO](02-Mulai-Menggunakan-SIFO.md)
- [Pengaturan dan Konfigurasi](20-Pengaturan-dan-Konfigurasi.md)
- [Lisensi dan Pemberitahuan Pihak Ketiga](21-Lisensi-dan-Pemberitahuan-Pihak-Ketiga.md)
- [Membangun SIFO dari Nol](17-Membangun-SIFO-dari-Nol.md)
- [Pembelajaran Berkelanjutan dan Memori Pengetahuan](18-Pembelajaran-Berkelanjutan-dan-Memori-Pengetahuan.md)
- [Instalasi dan Operasional](03-Instalasi-dan-Operasional.md)
- [Branch dan Sinkronisasi Bersih](19-Branch-dan-Sinkronisasi-Bersih.md) — branch integrasi aktif `sifo-ai-native-004`, verifikasi MATCH dan pembaruan aman.

## Cara kerja SIFO

- [Penyimpanan Model dan Paket](04-Penyimpanan-Model-dan-Paket.md)
- [Inferensi dan Arsitektur](05-Inferensi-dan-Arsitektur.md)
- [Inferensi Vulkan GPU-Resident](23-Inferensi-Vulkan-GPU-Resident.md) — definisi GPU-resident, status, streaming SQLite, KV-cache dan gerbang penerimaan.
- [P6-SOFTWARE: Kualifikasi Mesa Vulkan](24-P6-Software-Vulkan-Mesa.md) — kebijakan GPU fisik lalu Lavapipe/llvmpipe, bukti kualifikasi dan gerbang tersisa.
- [Runner Chat OLMo 3 Asli — Tes Vulkan Software](25-Runner-Chat-OLMo3-Asli.md) — tes integrasi bobot model asli, konfigurasi runner, artefak output dan kriteria kelulusan.
- [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md)
- [Orkestrasi Jawaban dan WikiPro](22-Orkestrasi-Jawaban.md) — jawaban langsung yang cepat, artikel referensi profesional, kebijakan bukti, dan evaluasi kualitas respons.
- [Lampiran Chat dan Input Multimodal](16-Lampiran-Chat-dan-Input-Multimodal.md)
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

Referensi native saat ini adalah OLMo 3 1B Stage 4 Instruct, disimpan di SQLite dan dieksekusi oleh runtime native SIFO. Runtime memprioritaskan GPU komputasi Vulkan fisik yang kompatibel; jika tidak tersedia, runtime memilih Mesa Lavapipe/llvmpipe sebagai Vulkan software. Runtime tidak diam-diam beralih ke komputasi model CPU. CPU tetap boleh digunakan untuk membaca tensor SQLite, staging RAM host yang terbatas, tokenisasi/alur kontrol, dan pengujian referensi independen. Graf DeviceTensor OLMo 3 saat ini mempertahankan aktivasi, intermediate attention/MLP, KV-cache, logits, dan sampling di perangkat di antara operator dependen untuk cakupan software Vulkan yang didokumentasikan. Kualifikasi GPU fisik dan penerimaan performa Vulkan-max tetap merupakan gerbang terbuka yang terpisah. Baca [kontrak penerimaan GPU-resident](../../docs/id/VULKAN-GPU-RESIDENT-ACCEPTANCE.md) sebelum menyatakan milestone Vulkan selesai.

Dukungan berbagai model bahasa, visi, audio dan multimodal merupakan tujuan arsitektur jangka panjang. Setiap keluarga model membutuhkan importer, tokenizer/prosesor, operator native dan pengujian kompatibilitasnya sendiri. Chat mendukung unggah file, penyimpanan SQLite, ekstraksi dokumen dan pratinjau media; pemahaman penuh gambar/audio/video memerlukan prosesor lokal dan model kompatibel.

Halaman Wiki Inggris dipertahankan di direktori wiki utama sebagai pasangan sumber. Terjemahan Indonesia berada di direktori id. Jika fitur, perintah, parameter, batas atau status berubah, kedua halaman harus diperbarui dalam perubahan yang sama. Terjemahan yang belum diverifikasi tidak boleh dinyatakan sinkron.
