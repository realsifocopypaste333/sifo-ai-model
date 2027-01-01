# Legacy: Rencana Pipeline OLMo-1B Out-of-Core SQLite

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

> **Dokumen desain historis.** Pipeline ini membahas AllenAI OLMo-1B / OLMoForCausalLM, bukan model referensi native saat ini, yaitu OLMo 3 1B Stage 4 Instruct. Jangan gunakan angka, pemetaan tensor, atau asumsi arsitektur di sini untuk mengimpor OLMo 3.

## 1. Model pralatih yang dipilih dalam desain lama

Rencana ini memilih checkpoint AllenAI OLMo-1B beserta tokenizer/konfigurasinya. Nilai konfigurasi historis mencakup 16 layer transformer, hidden dimension 2048, 16 attention heads, panjang urutan maksimum 2048, dan vocab/embedding sesuai konfigurasi rilis tersebut. Nilai tersebut bukan konstanta universal; tiap rilis dapat berbeda.

## 2. Desain eksekusi SQLite sebagai penyimpanan kanonis

Checkpoint yang dipatok -> importer resumable terverifikasi checksum -> kuantisasi blok opsional -> chunk tensor SQLite pada SSD/HDD -> cache RAM/Vulkan terbatas -> pemuatan layer/batch adaptif -> generasi token + KV cache.

SQLite adalah penyimpanan tensor lokal kanonis. Importer membaca tensor bertahap dan tidak boleh mematerialisasi seluruh checkpoint di RAM. Chunk tensor diperiksa secara independen dan dapat dikompresi. Saat inferensi, muat hanya tensor untuk layer aktif atau batch kecil, jalankan, lalu evict sesuai anggaran. Prefetch hanya jika memori memungkinkan. Aktivasi dan KV cache memiliki anggaran terpisah.

## 3. Perhitungan ukuran dan memori

Untuk model nominal satu miliar parameter, estimasi payload bobot mentah:
- FP32: sekitar 4,0 GB desimal.
- FP16/BF16: sekitar 2,0 GB.
- INT8: sekitar 1,0 GB.
- INT4: sekitar 0,5 GB.

Angka tersebut hanya bobot parameter dan tidak mencakup metadata kuantisasi, alignment, embedding, overhead SQLite, aktivasi, atau KV cache. Distribusi parameter tidak merata; embedding/output dan proyeksi MLP dapat jauh lebih besar dari tensor normalisasi. Hitung byte nyata dari manifes checkpoint dan ukur staging peak.

Konfigurasi RAM 2 GB + VRAM/UMA 2 GB adalah salah satu konfigurasi benchmark perangkat rendah yang pernah diuji, bukan persyaratan minimum VRAM atau jaminan model 1B berjalan lancar. UMA adalah memori fisik bersama, bukan dua pool yang dapat dijumlahkan.

## 4. Tata letak SQLite

Implementasi awal model store mencakup tabel models, tensors, tensor_chunks, dan model_store_meta. Penyimpanan mendukung penyisipan streaming, chunk terbatas, kompresi, pembacaan berurutan, rekonstruksi, serta verifikasi integritas.

Rencana perluasan historis meliputi metadata kuantisasi, aset tokenizer, job impor resumable, metrik runtime/cache/I/O, dan provenance checkpoint.

## 5. Importer checkpoint

Urutan desain: pilih ID/revisi eksplisit; pin commit model; periksa config/tokenizer/lisensi/index bobot; unduh resumable; baca Safetensors secara terbatas; validasi pemetaan nama tensor sesuai checkpoint; pertahankan shape/dtype; catat transformasi; kuantisasi blok opsional; tulis transaksi terbatas; verifikasi hash chunk dan tensor; simpan data besar di luar Git.

## 6. Kontrak kuantisasi

Rencana lama menyarankan INT8 terlebih dahulu kemudian INT4. Kuantisasi perlu algoritma/versi, granularity, skala, zero-point, packing nibble, padding, kebijakan rounding/clipping, dan pengujian dekuantisasi. Pertahankan jalur impor lossless sebagai referensi. Jangan mengkuantisasi tensor embedding/norm/output secara buta.

## 7. Loader dan cache

Loader yang dirancang harus mengkueri model/layer/tensor melalui indeks SQLite, mengalirkan chunk ke buffer terbatas, memverifikasi sebelum penggunaan, memakai LRU berbasis byte, melakukan evict setelah pemakaian terakhir, menyediakan unload, mengukur hit/miss/eviction, serta prefetch asinkron dengan backpressure.

## 8. Eksekusi inferensi yang sebenarnya

SQLite adalah penyimpanan, bukan compute engine. Inferensi membutuhkan embedding token, normalisasi, proyeksi attention, RoPE, causal attention, residual, SwiGLU, proyeksi akhir, sampling, dan KV cache yang benar untuk checkpoint tertentu. Pemuatan per layer harus mempertahankan hanya aktivasi/KV yang diperlukan.

## 9. Batas Ollama

Instalasi Ollama/Vulkan milik pengguna harus tetap tidak tersentuh. Ollama tidak mengeksekusi BLOB tensor SQLite secara langsung. Jalur SQLite-native SIFO berdiri sendiri. Ekspor opsional dapat dipertimbangkan hanya bila diminta secara eksplisit; bukan jalur default.

## 10. Status historis

Daftar yang pernah menjadi fondasi tersedia: katalog model SQLite, tabel tensor/chunk, penyisipan stream, kompresi zlib opsional, checksum per chunk/tensor, pembacaan berurutan, rekonstruksi, dan tes integritas.

Rencana lama juga mencatat bagian yang belum selesai pada saat penulisannya: importer OLMo 1 lengkap/resume, kuantisasi, tokenizer, LRU adaptif, inferensi OLMo 1 dari SQLite, dan benchmark 2 GB. Rencana tersebut tidak menggambarkan kemajuan runtime OLMo 3 yang lebih baru.

