# SIFO Universal Model Factory dan Runtime Native

## Aturan produk

SIFO adalah platform model, bukan runtime khusus OLMo. OLMo 3 Stage 4 merupakan implementasi referensi dan fixture kompatibilitas pertama. Siklus impor, penyimpanan, orkestrasi, eksekusi, API, pemaketan, dan pengelolaan yang dimiliki SIFO dirancang untuk mendukung keluarga model pralatih tambahan melalui adapter arsitektur eksplisit.

Tidak ada model stok/default yang wajib. Instalasi dapat berisi nol, satu, atau banyak model hasil konversi SIFO. Pengguna memilih model; SIFO tidak boleh diam-diam mengganti model atau memanggil server/API inferensi eksternal.

## Pipeline universal

Checkpoint sumber -> inspeksi -> identifikasi arsitektur -> validasi lisensi/asal-usul -> resolusi adapter -> pemetaan tensor/aset -> SIFO Model IR -> penyimpanan SQLite-Git ber-chunk -> eksekusi CPU/Vulkan native -> API SIFO.

Kontainer sumber hanyalah format input. Safetensors, PyTorch state dictionaries, GGUF, ONNX, dan format lain tidak menjadi dependensi runtime atau mesin inferensi. Importer mendekodenya ke representasi internal SIFO. Sumber asli dan hash tetap dapat dilacak; tensor terkuantisasi merupakan turunan berversi.

## SIFO Model IR

Setiap model yang diimpor memperoleh manifes berversi yang berisi:
- identitas model, repositori upstream dan revisi immutable, lisensi, asal-usul;
- keluarga model, ID/revisi arsitektur, tugas, modalitas;
- nama tensor, shape, dtype, layout, aturan tied-weight, hash chunk;
- tokenizer, vocabulary, merges, special tokens, template chat/prompt jika relevan;
- konfigurasi prosesor gambar/audio/video bila relevan;
- kebutuhan graf/operator, positional encoding, attention mask, semantik cache, output head;
- resep kuantisasi, asal-usul kalibrasi, dan pemetaan tensor sumber-ke-turunan;
- versi adapter, minimum runtime ABI, perangkat didukung, fitur yang tidak didukung.

IR netral arsitektur untuk metadata, penyimpanan, dan orkestrasi. IR tidak berpura-pura bahwa semua arsitektur memakai satu graf transformer. Eksekusi dipilih melalui adapter arsitektur/tugas berversi yang menerjemahkan kontrak tervalidasi ke graf native SIFO.

## Keluarga adapter arsitektur

Implementasikan bertahap, masing-masing dengan validasi konfigurasi, pemetaan tensor, integrasi tokenizer/prosesor, graf referensi CPU, kernel Vulkan, fixture parity, dan batas terdokumentasi:

1. Decoder-only causal language model.
2. Encoder-only untuk bahasa, embedding, dan reranking.
3. Encoder-decoder sequence-to-sequence.
4. Vision encoder dan vision-language.
5. Audio encoder, pengenalan ucapan, dan generasi suara.
6. Diffusion serta graf non-autoregresif lain jika kebutuhan operator/memori diimplementasikan.

Nama keluarga hanyalah contoh target potensial, bukan klaim dukungan. Setiap revisi model/config nyata harus melewati gerbang kompatibilitas. Arsitektur tak dikenal, operator hilang, tokenizer tidak didukung, atau layout tensor tidak cocok harus gagal secara aman dengan laporan tepat.

## SIFO Model Council

Council mengarahkan permintaan ke model yang sudah dipasang dan terdaftar sebagai model SIFO. Komponen masa depan ini dapat memilih model reasoning, embedding, reranker, classifier, visi, atau ucapan berdasarkan tugas, bahasa, modalitas, kualitas, dan anggaran sumber daya yang terukur. Model spesialis bersifat opsional; tidak ada fallback eksternal tersembunyi.

Model spesialis dapat berasal dari checkpoint upstream pralatih. Setelah diimpor, model dikelola SIFO melalui manifes, adapter, penyimpanan tensor, versi, eksekusi native, dan evaluasi sendiri. Asal-usul dan lisensi tetap terlihat; SIFO tidak boleh mengklaim bobot upstream dilatih oleh SIFO. Istilah model SIFO berarti model dikelola/dijalankan melalui format/runtime SIFO, bukan selalu dilatih dari nol oleh SIFO.

## Invariant penyimpanan dan eksekusi

- Katalog SQLite-Git terfederasi mengelola manifes, chunk tensor, asal-usul, cache, status tugas, dan evaluasi.
- Git menyimpan source, skema, kode adapter, kebijakan, dan manifes; jangan commit bobot atau database runtime.
- Tensor live berupa chunk teralamat dan checksum; 7-Zip hanya untuk arsip dingin/transport.
- Operator referensi CPU mendefinisikan kebenaran. Implementasi Vulkan harus lulus parity sebelum diaktifkan.
- Batasi RAM, VRAM, page cache, cache tensor terdekode, aktivasi, dan cache KV/state secara terpisah.
- Tidak ada keharusan memuat seluruh model sekaligus. Streaming, demand paging, prefetch, dan eviction dikendalikan anggaran terukur.
- Target 2 GB RAM + 2 GB VRAM adalah target validasi perangkat terbatas, bukan jaminan universal.
- SIFO menyediakan API sendiri. Protokol kompatibel Ollama/OpenAI hanyalah antarmuka klien; inferensi tidak didelegasikan ke Ollama, llama.cpp, atau server AI pihak ketiga.

## Tingkat kompatibilitas

Setiap model diberi label secara terpisah:
- inspected: konfigurasi, lisensi, dan file telah diparse;
- importable: tensor/aset sumber tervalidasi dan dikonversi;
- storage_verified: inventaris serta hash terverifikasi setelah impor/pemulihan;
- cpu_executable: graf CPU native lulus parity referensi;
- vulkan_executable: graf Vulkan native lulus parity pada kelas perangkat yang dinyatakan;
- api_ready: prompt/tugas nyata menghasilkan keluaran benar melalui API SIFO;
- production_qualified: gerbang memori, latensi, pembatalan, pemulihan, keamanan, dan paket lulus.

Jangan menyimpulkan tingkat lebih tinggi dari tingkat lebih rendah. Matriks kompatibilitas harus dihasilkan dari tes adapter dan evaluasi perangkat keras nyata, bukan label pemasaran.

## Urutan implementasi

1. Stabilkan Model IR berversi dan registry adapter; pertahankan OLMo 3 sebagai adapter pertama.
2. Selesaikan satu graf decoder-only native end-to-end, termasuk tokenizer, prefill/decode, dan parity Vulkan.
3. Tambahkan adapter keluarga satu per satu, dimulai dari model encoder/embedding dan reranker ringkas.
4. Tambahkan graf encoder-decoder, visi, audio, dan multimodal dengan prosesor/kernel khusus.
5. Perluas Council dan matriks kompatibilitas hanya setelah implementasi lulus gerbang penerimaan.

Factory dan registry dirancang dapat diperluas; dukungan universal adalah sasaran jangka panjang, bukan klaim bahwa setiap model internet sudah dapat dijalankan.
