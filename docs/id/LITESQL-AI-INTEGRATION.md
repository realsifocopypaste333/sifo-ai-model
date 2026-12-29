# Desain Integrasi LiteSQL-AI

> **Catatan desain historis.** Dokumen ini memetakan proposal compiler/runtime generik ke pipeline SQLite-first OLMo awal. Pernyataan status di dalam dokumen sumber berasal dari tahap pengembangan sebelumnya dan tidak boleh dipakai untuk menggambarkan seluruh runtime OLMo 3 pada branch saat ini.

## 1. Pemetaan komponen

| Proposal LiteSQL | Implementasi/arah di SIFO |
|---|---|
| compiler.py membaca Safetensors | Importer model khusus di paket sifo.importers |
| Indeks model | Tabel models dan tensors |
| File BLOB .data eksternal | BLOB chunk tensor_chunks.payload di SQLite |
| Tensor Zstandard | Codec per chunk pada SQLiteModelStore |
| runtime.py membaca bobot | Loader chunk/layer berbatas dan runtime native |
| main.py untuk chat | CLI tokenizer/generasi dan layanan chat SIFO |

SIFO mempertahankan SQLite sebagai penyimpanan tensor kanonis. Sidecar .data kedua akan membuat dua sumber kebenaran dan mempersulit update atomik, backup, pemeriksaan integritas, dan pemulihan. Karena itu, pendekatan mmap proposal tidak disalin secara literal. SQLite mengembalikan satu chunk BLOB terbatas; runtime men-stage hanya chunk yang dibutuhkan layer aktif.

## 2. Kontrak impor dan penyimpanan

- Pin snapshot sumber dan revisi model.
- Pertahankan dtype, shape, nama tensor, dan byte tensor asli.
- Baca Safetensors melalui irisan yang dibatasi.
- Pecah stream menjadi chunk SQLite terbatas.
- Kompres tiap chunk secara independen dan catat codec, panjang mentah, serta checksum SHA-256.
- Simpan aset config/tokenizer sebagai entri tensor khusus __asset__/...
- Jangan menghapus database/checkpoint yang sudah ada saat impor.
- Penggantian tensor harus transaksional; resume tingkat job perlu dicatat secara eksplisit.

Importer adalah tahap ingest, bukan compiler model executable. Importer tidak otomatis melakukan kuantisasi, tokenisasi prompt, atau inferensi.

## 3. Kontrak kuantisasi

Jangan menggunakan satu skala global untuk seluruh tensor sebagai format produksi. Gunakan transformasi berversi dengan algoritma, granularity, skala, zero-point, dtype/shape asli, kebijakan rounding/clipping, metrik error/kalibrasi, dan checksum tensor sumber.

Untuk INT8 simetris, skala blok dapat dihitung dari nilai absolut maksimum dibagi 127, lalu nilai dibulatkan/dibatasi pada rentang -127 hingga 127. Blok bernilai nol memerlukan skala yang terdefinisi. Pertahankan tensor lossless sampai hasil kuantisasi lulus tes rekonstruksi/error. Proses per blok terbatas, jangan mematerialisasi tensor besar penuh.

## 4. Kontrak runtime

Runtime nyata harus:
1. Memuat dan memvalidasi konfigurasi/tokenizer checkpoint.
2. Melakukan tokenisasi prompt pengguna.
3. Menyelesaikan nama tensor tepat dari manifes checkpoint.
4. Memuat chunk layer aktif ke staging host berbatas.
5. Mendekompresi/dekuantisasi bobot layer aktif.
6. Menjalankan operasi model yang benar: normalisasi, attention, residual, MLP, proyeksi akhir.
7. Memelihara anggaran KV cache dan aktivasi terpisah.
8. Sampling token berikutnya dan berhenti pada EOS/batas.
9. Evict bobot layer serta buffer sementara setelah tidak dibutuhkan.

Memory-mapped file bukan inferensi zero-copy. Dekompresi, konversi dtype, perkalian matriks, aktivasi, dan KV cache tetap memakai memori. Chunk BLOB SQLite adalah antarmuka penyimpanan; compute backend merupakan adapter terpisah.

## 5. Kebijakan sumber daya dan backend

Target benchmark 2 GB RAM sistem + 2 GB VRAM/UMA bukan jaminan semua konfigurasi/konteks muat. Mulai dari backend referensi kecil dan batas memori terukur. Tambahkan Vulkan setelah operator, layout, dan jalur presisi OLMo tervalidasi. Instalasi Ollama/Vulkan pengguna tidak boleh diubah atau dijadikan dependensi tersembunyi. Ekspor GGUF tidak wajib.

## 6. Tes penerimaan

Impor snapshot OLMo yang dipatok dan verifikasi semua checksum tensor; ukur RSS saat impor/pemuatan layer; uji round-trip lossless; uji error kuantisasi; deteksi chunk rusak; bandingkan output tiap layer terhadap referensi; bandingkan logits dan generasi greedy; ukur RSS/VRAM/UMA/KV/buffer; dan jalankan prompt-to-text dari bobot di SQLite.

Sebelum gerbang tersebut lulus, jangan menyebut proposal LiteSQL sebagai bukti implementasi runtime baru.
