# Port Native Molmo3-4B — SIFO

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Tujuan

Mengintegrasikan `allenai/Molmo3-4B` ke siklus hidup model berbasis SQLite dan runtime SIFO yang mewajibkan Vulkan (fallback inferensi CPU hanya tanpa GPU Vulkan kompatibel). Ini adalah adapter multimodal baru, bukan sekadar mengganti nama decoder OLMo 3.

## Checkpoint upstream yang dipatok

Revisi Hugging Face yang diperiksa adalah `5df8da1a719944671ebdae201991efdde512662c`. API repository upstream melaporkan 4.876.182.016 parameter F32 dalam empat shard Safetensors dengan total 19.504.884.838 byte. Bobot belum diunduh atau diverifikasi oleh SIFO; angka tersebut adalah metadata upstream, bukan bukti impor lokal.

File `config.json` pada revisi tersebut mencatat:

- **Model bahasa:** turunan Qwen3-4B-Instruct-2507; 36 layer, hidden size 2.560, intermediate size 9.728, 32 attention heads, 8 KV heads, head dimension 128, vocabulary 152.064, maksimum posisi 16.384, RoPE theta 5.000.000, normalisasi QK Qwen3, dan `tie_word_embeddings=false`.
- **Encoder visi:** SigLIP 2 so400m; konfigurasi menyatakan 25 layer, hidden size 1.152, intermediate size 4.304, 16 attention/KV heads, head dimension 72, crop 378×378 dan patch 14×14.
- **Pemilihan fitur visi:** konfigurasi adapter memakai indeks hidden-state absolut `[24, 18]`.
- **Connector:** attention pooling dengan 9 posisi pooling dan proyeksi MLP. Laporan teknis menjelaskan pooling patch gambar 2×2 dan pooling video 3×3.
- **Grounding:** head khusus pointing dan segmentation; keluaran spasial mencakup depth, surface normal, arah gerak dan kotak 3D.

**Perbedaan upstream yang harus tetap terlihat:** `config.json` pada revisi yang dipatok menyatakan `vision_config.num_hidden_layers=25`, sedangkan tabel hyperparameter laporan teknis menyatakan 27 layer visi dan mendeskripsikan fitur terpilih sebagai layer ketiga dan kesembilan dari belakang. Indeks absolut `[24, 18]` dalam konfigurasi tidak langsung cocok dengan jumlah 25 layer. Jangan mengubah jumlah layer atau menerjemahkan indeks ini menjadi offset negatif secara diam-diam. Periksa implementasi resmi dan inventaris tensor, lalu kunci indeks hidden-state yang benar melalui tes sebelum membuat adapter visi.

## Persyaratan software dan lisensi

Dokumentasi upstream saat ini mensyaratkan Python 3.10+, PyTorch 2.10+, torchvision, Transformers 5.26+, NumPy dan Pillow. Input video juga memerlukan torchcodec 0.11+. Paket SIFO sendiri saat ini memerlukan Python 3.11+. Extra `reference` yang sudah ada dipatok ke Transformers di bawah versi 5 untuk OLMo 3 dan tidak cocok untuk validasi Molmo3. Gunakan extra terpisah `molmo3-reference` untuk lingkungan referensi upstream; jangan mengganti atau melonggarkan dependency OLMo 3.

Bobot model berlisensi Apache-2.0, tetapi model card menyatakan sebagian dataset pelatihan pihak ketiga dibatasi untuk riset akademis/non-komersial. Tinjau Ai2 Responsible Use Guidelines dan ketentuan dataset sebelum redistribusi atau penggunaan komersial.

## Isolasi arsitektur

Importer OLMo3, fungsi setup dan graph CPU yang ada bersifat khusus arsitektur. Registry adapter generik sengaja menolak model bila belum ada adapter native yang cocok. Jangan arahkan Molmo3 melalui `olmo3_safetensors.py`, `setup_native_olmo3`, atau `OLMo3CPUReferenceGraph`; jangan menebak nama atau bentuk tensor dari OLMo3. Adapter Molmo3 harus memvalidasi bagian konfigurasi `molmo3`, `molmo3_text`, `molmo3_vision`, dan `molmo3_adapter` secara terpisah.

## Realitas memori dan target

Model card upstream merekomendasikan GPU minimal 16 GiB untuk Molmo3-4B. Checkpoint F32 berukuran sekitar 19,5 GB. Karena itu RAM sistem 4 GiB + VRAM 2 GiB bukan konfigurasi yang didukung upstream.

SIFO menetapkan RAM 4 GiB / VRAM 2 GiB sebagai target eksperimental yang sangat agresif, bukan jaminan. Kebutuhan rekayasanya:

1. Pertahankan checkpoint sumber dan impor secara bertahap ke SQLite; jangan memuat seluruh checkpoint ke RAM.
2. Buat turunan weight-only INT4 groupwise yang reproducible sebagai artefak terpisah. Tensor sumber tetap immutable; catat parameter quantization, hash tensor sumber, metadata kalibrasi dan versi konversi.
3. Jalankan melalui Vulkan setiap kali GPU fisik kompatibel tersedia. Stream tensor dari SQLite melalui staging RAM terbatas dan buffer Vulkan bertile; jangan memindahkan komputasi model ke CPU karena seluruh model tidak muat di VRAM. Inferensi CPU hanya jika GPU fisik kompatibel Vulkan tidak tersedia.
4. Batasi SQLite page cache, tensor LRU, buffer aktivasi, jumlah crop gambar, panjang konteks dan KV cache.
5. Mulai dari generasi teks, lalu QA satu gambar resolusi rendah, kemudian multi-crop dan video.
6. Ukur peak RSS, peak VRAM, throughput, latensi token pertama dan parity numerik/keluaran pada perangkat 4 GiB / 2 GiB yang sebenarnya.

Bobot INT4 untuk 4,876 miliar parameter memiliki batas bawah teoretis sekitar 2,44 GB desimal sebelum scale, metadata, aktivasi visi, KV cache dan overhead runtime. Perhitungan itu saja tidak membuat model otomatis dapat berjalan pada RAM 4 GB.

## Strategi Vulkan

Backend Vulkan SIFO saat ini mempercepat perkalian matriks padat; backend tersebut belum menjalankan seluruh graph transformer maupun visi. Molmo3 membutuhkan operator tambahan:

- Unpack/dequantize INT4 dan penerapan groupwise scale.
- GEMM bertile dengan buffer staging terbatas.
- RMSNorm, RoPE, attention dan operasi GQA/KV cache untuk decoder turunan Qwen3.
- Patch embedding, attention, MLP dan ekstraksi fitur intermediate SigLIP 2.
- Pooling dan operasi connector multimodal.
- Head pointing dan segmentation beserta postprocessing.

Setiap operator memerlukan tes referensi CPU dan tes parity Vulkan. Vulkan wajib untuk inferensi produksi setiap kali hardware fisik kompatibel tersedia. CPU hanya oracle kebenaran dan fallback ketika GPU Vulkan kompatibel tidak ada.

## Tahapan dan kriteria penerimaan

### Fase 0 — Registrasi aman dan penguncian sumber
- Patok commit upstream yang telah diperiksa dan tambahkan manifest serta spesifikasi ini.
- Pertahankan OLMo3 sebagai adapter referensi terpisah.
- Tambahkan tes regresi untuk fakta konfigurasi upstream dan perbedaan config/laporan teknis yang diketahui.
- Aktifkan CI pada branch `sifo-native-ai-003`.
- Jangan mengiklankan inferensi Molmo3 sebagai fitur tersedia.

### Fase 1 — Import dan inspeksi
- Ambil aset metadata kecil terlebih dahulu: config, konfigurasi tokenizer/processor, chat template dan indeks Safetensors.
- Periksa setiap header Safetensors dan bangun inventaris lengkap nama tensor/bentuk/dtype/offset tanpa memuat seluruh payload bobot ke RAM.
- Buat importer streaming khusus Molmo3 dengan validasi arsitektur dan inventaris tensor yang ketat.
- Verifikasi hash upstream yang tersedia dan provenance. Jangan masukkan bobot ke Git.

### Fase 2 — Quantization dan penyimpanan
- Implementasikan konversi weight-only INT4 groupwise yang reproducible sebagai artefak terpisah.
- Pertahankan embedding, parameter normalisasi dan tensor kecil penting pada presisi yang sesuai.
- Validasi error dequantization dan parity tingkat model terhadap referensi resmi.

### Fase 3 — Decoder teks native
- Implementasikan decoder turunan Qwen3 dengan operator referensi CPU SIFO.
- Buktikan parity logits per token sebelum optimasi.
- Tambahkan KV cache terbatas dan batas konteks.

### Fase 4 — Akselerasi Vulkan
- Tambahkan INT4 GEMM/dequantization bertile serta kernel attention/norm yang diperlukan.
- Validasi parity logits dan generasi CPU/Vulkan.
- Pilih Vulkan setiap kali GPU fisik kompatibel tersedia; gunakan CPU hanya jika GPU tersebut tidak ada. Tekanan memori harus mengecilkan tile/cache atau menghasilkan error eksplisit, bukan fallback CPU.

### Fase 5 — Visi dan grounding
- Implementasikan preprocessing SigLIP 2, encoder, connector, input multi-image/video, pointing, segmentation, depth dan keluaran 3D.
- Kunci ketidaksesuaian indeks hidden-state visi terhadap referensi resmi sebelum menulis adapter.
- Uji setiap tugas terhadap implementasi Transformers resmi.

### Fase 6 — Kualifikasi memori rendah
- Jalankan tes end-to-end pada sistem 4 GiB RAM / 2 GiB VRAM yang terdokumentasi.
- Catat penggunaan memori puncak dan kompromi kualitas/latensi.
- Jika target tidak stabil, laporkan kebutuhan hardware minimum berdasarkan pengukuran. Jangan mengorbankan kebenaran atau diam-diam beralih ke engine inferensi eksternal.

## Aturan kompatibilitas dan keamanan

- Jalur inferensi native SIFO tidak boleh mendelegasikan eksekusi ke daemon Ollama, llama.cpp, llama-server atau vLLM.
- API HTTP kompatibel Ollama boleh dipertahankan hanya sebagai protokol klien.
- Jangan menebak arsitektur dari nama model; validasi config yang dipatok dan inventaris tensor aktual.
- Jangan menimpa atau menghapus database maupun implementasi OLMo3.
- Bobot model dan hasil quantization tidak disimpan di Git.
- Jangan mengklaim kualifikasi memori, parity atau dukungan inferensi tanpa tes tercatat pada lingkungan yang disebutkan.

## Referensi upstream

- Model dan model card: https://huggingface.co/allenai/Molmo3-4B
- Config yang dipatok: https://huggingface.co/allenai/Molmo3-4B/blob/5df8da1a719944671ebdae201991efdde512662c/config.json
- Pedoman penggunaan Ai2: https://allenai.org/responsible-use
