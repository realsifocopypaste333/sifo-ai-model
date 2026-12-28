# Port Native Molmo3-4B — SIFO

## Tujuan

Mengintegrasikan `allenai/Molmo3-4B` ke siklus hidup model berbasis SQLite dan runtime CPU/Vulkan milik SIFO. Ini adalah adapter arsitektur multimodal baru, bukan sekadar mengganti nama decoder OLMo 3 yang sekarang.

## Fakta arsitektur

Molmo3-4B terdiri dari:
- Model bahasa turunan Qwen3-4B-Instruct-2507: 36 layer, hidden size 2.560, intermediate size 9.728, 32 attention heads dan 8 KV heads.
- Encoder visi SigLIP 2 so400m: sekitar 380 juta parameter, 27 layer, lebar 1.152, 16 attention heads, crop 378px dan patch 14px.
- Connector multimodal untuk pooling fitur visi dan proyeksi ke model bahasa.
- Head khusus pointing dan segmentation, serta keluaran depth, surface normal, motion dan kotak 3D.

Arsitektur ini berbeda secara mendasar dari importer dan graph OLMo3 yang tersedia. Pemeriksaan nama tensor atau implementasi attention OLMo3 tidak boleh digunakan ulang secara langsung. Adapter harus menolak checkpoint yang belum didukung.

## Realitas memori dan target

Model card resmi merekomendasikan GPU minimal 16 GiB untuk Molmo3-4B. Checkpoint fp32 berukuran sekitar 20 GB di disk. Karena itu RAM sistem 4 GiB + VRAM 2 GiB bukan konfigurasi resmi yang didukung.

SIFO menetapkan RAM 4 GiB / VRAM 2 GiB sebagai target eksperimental yang sangat agresif, bukan jaminan. Target ini membutuhkan:
1. Import checkpoint ke SQLite secara bertahap; jangan memuat checkpoint penuh ke RAM.
2. Membuat turunan quantization INT4 groupwise khusus bobot yang dapat direproduksi. Tensor sumber tetap immutable; catat parameter quantization, hash tensor sumber, metadata kalibrasi, dan versi konversi.
3. Eksekusi CPU-first dengan working set Vulkan terbatas. Upload Vulkan harus berbentuk tile dan mematuhi batas buffer perangkat.
4. Membatasi SQLite page cache, tensor LRU, buffer aktivasi, jumlah crop gambar, panjang konteks, dan KV cache.
5. Memulai dari generasi teks, lalu QA satu gambar resolusi rendah, kemudian multi-crop dan video.
6. Mengukur peak RSS, peak VRAM, throughput, latensi token pertama, dan parity keluaran pada perangkat 4 GiB / 2 GiB yang benar-benar diuji.

Bobot INT4 untuk empat miliar parameter memiliki batas bawah teoretis sekitar 2 GB desimal, belum termasuk scale, metadata, bobot visi, KV cache, dan overhead runtime. Perhitungan itu saja tidak membuat model otomatis dapat berjalan pada RAM 4 GB.

## Strategi Vulkan

Backend Vulkan SIFO saat ini mempercepat perkalian matriks padat; backend tersebut belum menjalankan seluruh graph transformer maupun visi. Molmo3 membutuhkan kernel dan operasi tambahan:
- Unpack/dequantize INT4 dan penerapan groupwise scale.
- GEMM bertile dengan buffer staging terbatas.
- RMSNorm, RoPE, attention dan operasi KV cache/GQA untuk decoder Qwen3.
- Patch embedding, attention, MLP, dan ekstraksi fitur intermediate SigLIP 2.
- Pooling dan connector multimodal.
- Head pointing/segmentation Molmo3 dan postprocessing.

Setiap operator memerlukan tes referensi CPU dan tes parity Vulkan. Vulkan adalah akselerator opsional; fallback CPU harus tetap benar.

## Tahapan dan kriteria penerimaan

### Fase 0 — Registrasi model yang aman (perubahan ini)
- Tambahkan manifest Molmo3 dan dokumen porting ini.
- Pertahankan implementasi OLMo3 sebagai adapter referensi terpisah.
- Jangan mengiklankan inferensi Molmo3 sebagai fitur tersedia.

### Fase 1 — Import dan inspeksi
- Resolusi branch Hugging Face `main` menjadi commit SHA immutable.
- Periksa `config.json`, aset tokenizer/processor, indeks safetensors, dan header tensor asli.
- Buat importer safetensors khusus Molmo3 dengan streaming dan validasi arsitektur/inventaris tensor yang ketat.
- Verifikasi checksum dan metadata lisensi; bobot model tidak boleh masuk Git.

### Fase 2 — Quantization dan penyimpanan
- Implementasikan konversi weight-only INT4 groupwise yang reproducible sebagai artefak terpisah.
- Pertahankan embedding, parameter normalisasi, dan tensor kecil penting pada presisi yang sesuai.
- Validasi error dequantization dan parity tingkat model terhadap implementasi referensi resmi.

### Fase 3 — Decoder teks native
- Implementasikan decoder 4B turunan Qwen3 dengan operator referensi CPU SIFO.
- Buktikan parity logits per token sebelum optimasi.
- Tambahkan KV cache terbatas dan batas konteks.

### Fase 4 — Akselerasi Vulkan
- Tambahkan INT4 GEMM/dequantization bertile serta kernel attention/norm yang diperlukan.
- Validasi parity logits dan generasi CPU/Vulkan.
- Pilih CPU atau Vulkan secara adaptif berdasarkan memori bebas dan batas perangkat yang terukur.

### Fase 5 — Visi dan grounding
- Implementasikan preprocessing SigLIP 2, encoder, connector, input multi-image/video, pointing, segmentation, depth, dan head 3D.
- Uji setiap tugas terhadap implementasi Transformers resmi.

### Fase 6 — Kualifikasi memori rendah
- Jalankan pengujian end-to-end pada sistem 4 GiB RAM / 2 GiB VRAM yang terdokumentasi.
- Catat penggunaan memori puncak dan kompromi kualitas/latensi.
- Jika target tidak stabil, laporkan kebutuhan hardware minimum berdasarkan pengukuran. Jangan mengorbankan kebenaran atau diam-diam beralih ke engine inferensi eksternal.

## Aturan kompatibilitas dan keamanan

- Jalur inferensi native SIFO tidak boleh mendelegasikan eksekusi ke daemon Ollama, llama.cpp, llama-server, atau vLLM.
- API HTTP kompatibel Ollama boleh dipertahankan hanya sebagai protokol klien.
- Jangan menebak arsitektur hanya dari nama model; validasi config dan inventaris tensor asli.
- Jangan menimpa atau menghapus database model OLMo3 selama migrasi.
- Bobot model dan hasil quantization tidak disimpan di Git.
- Tinjau Ai2 Responsible Use Guidelines dan ketentuan dataset pihak ketiga sebelum redistribusi atau penggunaan komersial.

## Referensi upstream

- Model: https://huggingface.co/allenai/Molmo3-4B
- Model card dan spesifikasi teknis: https://huggingface.co/allenai/Molmo3-4B
- Pedoman penggunaan Ai2: https://allenai.org/responsible-use
