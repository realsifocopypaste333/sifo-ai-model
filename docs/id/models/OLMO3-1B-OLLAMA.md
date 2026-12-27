# OLMo 3 1B Baseline — Stage 4 Instruct SFT (SIFO Native)

## Sumber resmi dan kontrak arsitektur

- Repositori Hugging Face: ArchSpace-Collection/OLMo3-1B-stage4-instruct.
- Nama pada model card: OLMo 3 1B Baseline — Stage 4 Instruct SFT.
- Penerbit: ArchSpace-Collection (checkpoint HF yang di-host komunitas; jangan menyebut unggahan ini sebagai repositori milik AllenAI).
- Arsitektur: Olmo3ForCausalLM, dengan implementasi Transformers resmi (kebutuhan versi >=4.57.6,<5).
- Format: Safetensors BF16, sekitar 1B parameter.
- Panjang urutan training: 32.768; konteks maksimum terkonfigurasi: 65.536.
- Jadwal attention: SWA, SWA, SWA, Full, berulang selama 16 layer.
- Sliding window: 4.096 token.
- Vocabulary: 100.278 token nyata; baris output yang dipadding bukan bagian kontrak tensor sumber terbitan.
- SWA menggunakan RoPE asli; YaRN diterapkan hanya pada Full-Attention.
- Q/K RMS normalization mencakup seluruh vektor query dan key yang diproyeksikan.

Contoh yang tertanam di model card memiliki ID repositori yang tidak konsisten. Gunakan ID repositori yang tercantum di atas dan validasi config serta inventaris Safetensors dari sumber itu. Jangan menyalin nama SiameseNorm/DepthAttention alternatif dari snippet tersebut.

## Setup SQLite native

Pasang dependensi impor/runtime dalam lingkungan Python terisolasi:

~~~bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[import,inference]'
~~~

Setup native menyelesaikan branch Hugging Face ke SHA immutable, mengunduh snapshot tepat, lalu mengimpornya ke model store SQLite khusus:

~~~bash
sifo model-setup-native-olmo3
~~~

Default:
- Database SQLite: ~/.local/share/sifo/models/olmo3-native.sqlite3
- ID model: olmo3-1b-stage4-instruct
- Direktori snapshot: ~/.local/share/sifo/downloads/huggingface/models--ArchSpace-Collection--OLMo3-1B-stage4-instruct/snapshots/<commit-sha>

Pin model terverifikasi saat ini: 927c7e727f830e647007195de7c3cdb6508b5d87. Setup menggunakan commit immutable tersebut secara default. Untuk memilih commit terverifikasi lain, berikan revisi 40 karakter secara eksplisit.

~~~bash
sifo model-setup-native-olmo3 --revision <40-character-commit-sha>
~~~

Setup menyelesaikan revisi Hub sebelum unduh dan mengambil commit 40 karakter tersebut ke direktori lokal khusus revisi. Snapshot lokal dipertahankan untuk audit dan resume. Setup tidak menimpa ID model yang sudah ada. Importer manual menyediakan opsi --replace, tetapi hanya boleh digunakan secara eksplisit dan impor staging baru harus lulus verifikasi lengkap sebelum dipromosikan secara atomik.

Periksa checkpoint:

~~~bash
sifo model-info-olmo3
sifo model-verify-olmo3
~~~

Importer mengalirkan payload Safetensors dalam irisan byte terbatas. Payload BF16 tetap sebagai byte little-endian opak di SQLite. Importer mencatat hash file/tensor, aset tokenizer/config/template chat, asal-usul model, dan metadata tensor asli. Sebelum promosi, sistem memverifikasi integritas halaman database, foreign key, checksum tiap tensor/chunk, aset, tokenizer, seluruh layer, nama parameter yang diharapkan, shape tepat, dan tipe bobot BF16 sumber. Checkpoint staging tidak lengkap/tidak kompatibel tidak dapat mengganti model kanonis.

## Status implementasi native

Fondasi yang diimplementasikan:
1. Importer Safetensors streaming-ke-SQLite dengan staging ID unik dan kebijakan penggantian eksplisit.
2. Pemeriksaan halaman SQLite/foreign key, checksum tensor penuh, inventaris aset, dan verifikasi tokenizer.
3. Kontrak nama parameter, shape, dan BF16 native OLMo 3.
4. Pembacaan proyeksi matriks out-of-core dari SQLite dalam tile baris, dibatasi sekitar 8 MiB FP32 terdekode per tile proyeksi.
5. Graf referensi CPU dengan Q/K RMSNorm, GQA, attention kausal SWA/full, pemisahan RoPE/YaRN asli, residual, gated MLP, KV cache, tiling vocabulary, dan sampling.
6. Job CI khusus yang membandingkan setiap hidden state/logits terhadap implementasi Transformers resmi OLMo3ForCausalLM 4.57.6 menggunakan konfigurasi empat layer kecil dan bobot sintetis. Tes parity tersebut membuktikan kebenaran operator pada fixture kecil, bukan checkpoint penuh 1B.
7. Backend perkalian matriks padat Vulkan awal.

Belum terbukti:
- Checkpoint resmi 1B lengkap belum sepenuhnya diunduh/diimpor/diverifikasi dalam database native pada sesi yang didokumentasikan oleh sumber ini.
- Belum ada bukti prompt nyata menghasilkan teks dari checkpoint lengkap melalui graf native SIFO.
- Parity CPU checkpoint penuh belum dibuktikan.
- Graf Vulkan lengkap dan parity CPU/Vulkan tiap operator belum dibuktikan.
- Belum ada pengukuran perangkat AMD Vulkan target untuk peak RSS, VRAM/heap, throughput, atau generasi berkelanjutan.

Target penerimaan perangkat terbatas setidaknya RAM sistem 2 GB dan VRAM 2 GB. Ini target pengukuran, bukan jaminan. KV cache default menggunakan FP16 untuk mengurangi memori; FP32 tersedia untuk parity referensi. Projection tiling dan cache tensor kecil berbatas sudah diterapkan, tetapi hanya pengukuran pada mesin target yang dapat menetapkan total penggunaan memori proses/GPU.

## Generasi native eksperimental

Perintah CPU native membaca database SQLite native:

~~~bash
sifo model-generate-olmo3 \
  --prompt "Explain SQLite-Git orchestration" \
  --max-tokens 64 \
  --context-tokens 2048 \
  --backend cpu
~~~

Perintah ini bersifat eksperimental. Jangan memasarkan sebagai asisten OLMo 3 yang siap pakai atau jalankan terhadap checkpoint yang belum lengkap. Bukti generasi model nyata baru ada setelah snapshot 1B resmi diimpor, diverifikasi, dan menghasilkan output prompt melalui graf SQLite-native milik SIFO.

API kompatibel Ollama opsional adalah adapter protokol milik SIFO dan harus memanggil native executor SIFO secara langsung. Adapter bukan proxy ke Ollama standar dan tidak memasang/memulai/menghentikan/mengonfigurasi layanan atau model store Ollama pengguna. Adapter tetap eksperimental sampai generasi checkpoint nyata terverifikasi.

## Kebijakan pretrained-only

Artefak yang dipilih adalah checkpoint Stage 4 Instruct SFT yang sudah dipralatih. Jalur target hanya menyelesaikan, mengunduh, memvalidasi, mengimpor, dan mengeksekusi bobot tersebut. Training, fine-tuning, dan spesialisasi LoRA bukan bagian dari jalur setup model atau inferensi ini.

## Jalur legacy yang dipensiunkan

Jalur llama.cpp, llama-server, konversi GGUF, virtual-GGUF, mount FUSE, dan pembuatan model Ollama standar sebelumnya dipensiunkan. Perintah CLI dan skrip setup/runner terkait fail-closed. Jalur tersebut bukan alternatif inferensi untuk proyek ini.
