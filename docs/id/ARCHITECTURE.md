> **KEBIJAKAN RUNTIME ABSOLUT — SEMUA FASE P0–P6**  
> 1. Jika GPU fisik kompatibel Vulkan tersedia, runtime WAJIB memilih GPU fisik tersebut.  
> 2. Jika tidak ada GPU fisik kompatibel Vulkan, runtime WAJIB otomatis menggunakan Mesa Lavapipe/llvmpipe (Software Vulkan). Ini fallback operasional wajib, bukan opsi khusus CI.  
> 3. Jika kedua jalur Vulkan gagal diinisialisasi atau dieksekusi dengan aman, runtime WAJIB berhenti (fail-closed) dengan error yang jelas dan dapat ditindaklanjuti.  
> 4. Fallback komputasi aritmetika/inferensi model ke CPU DILARANG. CPU hanya untuk tokenisasi, I/O SQLite/bobot dan staging terbatas, scheduling/alur kontrol, API, serta decoding teks.  
> 5. Dilarang diam-diam beralih ke CPU untuk aritmetika model, OpenGL, SwiftShader, atau backend non-Vulkan lain.  
> 6. Aturan ini berlaku tanpa pengecualian pada P0, P1, P2, P3, P4, P5, P6, pengembangan, tes, CI, packaging, installer, dan runtime produksi.  
>
> Aturan ini normatif dan mengesampingkan teks historis atau instruksi fase yang bertentangan. Software Vulkan adalah fallback runtime wajib saat GPU fisik kompatibel tidak tersedia; hasilnya tidak boleh disebut akselerasi GPU fisik.

# Arsitektur — OLMo 3 1B Stage 4 Instruct, SQLite-first

> **Kebijakan backend inferensi wajib:** Utamakan GPU fisik kompatibel Vulkan. Jika tidak tersedia, otomatis gunakan Mesa Lavapipe/llvmpipe (Software Vulkan) sebagai fallback runtime wajib, bukan inferensi CPU. Jika Software Vulkan tidak tersedia atau tidak dapat menjalankan workload dengan aman, hentikan dengan diagnostik jelas. Komputasi aritmetika model di CPU dilarang dalam semua kondisi; CPU hanya menangani I/O SQLite/file, staging RAM host terbatas, tokenisasi/alur kontrol, API, dan tes referensi independen.

Dokumen ini menjelaskan batas tanggung jawab dan jalur referensi native SIFO. Rincian implementasi yang sudah berubah harus diperiksa bersama kode pada branch aktif.

## Pemisahan sumber kebenaran

- **Git:** kode sumber, migrasi skema, revisi upstream OLMo 3 yang dipatok, manifes model, resep impor, workflow, kebijakan, dan skills.
- **SQLite:** chunk tensor OLMo 3 kanonis, metadata tensor, metadata kuantisasi, aset tokenizer/konfigurasi/template chat, checksum, status impor/runtime, peristiwa, dan catatan audit.
- **Filesystem:** direktori staging Hugging Face pilihan pengguna, file basis data SQLite, artefak sementara terbatas, dan ruang kerja pengguna.
- **Ollama:** layanan opsional yang dikelola pengguna. Proyek tidak boleh memasang, memperbarui, memulai ulang, mem-patch, atau mengonfigurasinya ulang.

## Pipeline model kanonis

Checkpoint ArchSpace-Collection/OLMo3-1B-stage4-instruct dengan revisi Hugging Face immutable diproses oleh importer Safetensors terverifikasi, disimpan sebagai chunk tensor SQLite beserta tokenizer/konfigurasi/template chat, dibaca loader OLMo 3 yang dibatasi, dieksekusi oleh runtime native SIFO, lalu disajikan melalui API SIFO.

Checkpoint terpilih adalah artefak SFT OLMo 3 1B Baseline Stage 4 Instruct yang di-host oleh komunitas. Kontrak model menggunakan Olmo3ForCausalLM, bobot Safetensors BF16, kapasitas konteks 65.536 token, sliding window 4.096 token, dan pola attention berulang [SWA, SWA, SWA, Full]. YaRN hanya berlaku pada layer Full-Attention; layer SWA mempertahankan RoPE asli. Konfigurasi dan aset tokenizer yang tepat harus dipertahankan.

## Impor dan penyimpanan

Importer khusus sifo.importers.olmo3_safetensors memvalidasi tipe/arsitektur OLMo 3 dan mengalirkan irisan Safetensors terbatas ke SQLite. Importer ini sengaja terpisah dari importer legacy hf_olmo. CLI menyediakan model-import-olmo3 dan model-info-olmo3.

Impor bukan inferensi. OLMoEngine saat ini khusus arsitektur OLMo 1 yang lebih lama dan tidak boleh digunakan untuk checkpoint ini. Runtime OLMo 3 baru adalah implementasi terpisah dengan gerbang penerimaan tersendiri.

## Eksekusi

Runtime membaca chunk SQLite yang telah diverifikasi ke staging RAM host terbatas, mengunggahnya ke Vulkan, lalu menjalankan aritmetika model melalui graf DeviceTensor-chained Vulkan. Jalur OLMo 3 software-Vulkan yang telah diverifikasi mempertahankan aktivasi tersembunyi, Q/K/V, intermediate attention, intermediate residual/MLP, KV ring cache, hidden state akhir, logits, dan sampling di perangkat di antara operator yang saling bergantung. Bobot model dipertahankan dalam cache Vulkan terbatas jika aman, atau dialirkan dari SQLite dalam tile terbatas. Pekerjaan host tetap dibatasi pada I/O, staging, tokenisasi, alur kontrol, dan API. Aktivasi, scratch attention, KV cache, workspace kuantisasi, cache halaman SQLite, dan alokasi driver Vulkan memerlukan anggaran masing-masing.

Graf OLMo 3 yang tepat harus menerapkan embedding dan proyeksi sesuai konfigurasi; jadwal sliding-window/full-attention 3:1; mask sliding-window lokal 4.096 token; RoPE asli pada layer SWA dan YaRN terkonfigurasi hanya pada layer Full-Attention; semantik normalisasi/MLP tepat; tata letak KV cache dan perhitungan konteks yang benar; serta tokenizer/template chat yang tepat.

## Batas backend Vulkan

Backend Vulkan wajib digunakan pada semua mesin. Utamakan GPU fisik kompatibel Vulkan; jika tidak tersedia, gunakan Mesa Lavapipe/llvmpipe software Vulkan. Jangan pernah menggunakan CPU untuk aritmetika model. Graf OLMo 3 DeviceTensor-chained saat ini dan parity checkpoint penuh melalui software Vulkan tercatat di `VULKAN-SHADER-SPEC.md` sebagai telah diterapkan untuk cakupan P4/P5/P6-SOFTWARE. Hasil tersebut tidak mengualifikasi GPU fisik dan tidak membuktikan performa Vulkan-max. Kualifikasi perangkat fisik dan penerimaan performa tetap merupakan gerbang terpisah. Operator yang belum tersedia, admission memori tidak aman, kegagalan alokasi, atau error runtime Vulkan harus menghentikan inferensi (fail-closed). Graf CPU hanya menjadi oracle kebenaran. Jika tidak ada adapter Vulkan aman, permintaan inferensi harus gagal secara eksplisit.

Permintaan Vulkan eksplisit harus gagal jelas jika tidak tersedia; jangan diam-diam mengganti target Vulkan ke CPU.

**Status implementasi saat ini:** jalur referensi OLMo 3 menggunakan graf DeviceTensor-chained Vulkan. Aktivasi, Q/K/V, intermediate attention dan MLP, KV ring cache, hidden state akhir, logits, dan sampling berada di perangkat di antara operator dependen; bobot model di-cache di Vulkan sesuai anggaran memori atau di-stream dari SQLite dalam tile terbatas. Implementasi dan parity checkpoint melalui Mesa software Vulkan telah diverifikasi untuk cakupan P4/P5/P6-SOFTWARE. Kualifikasi GPU fisik dan penerimaan performa Vulkan-max masih NOT_RUN. GPU fisik tetap diprioritaskan, Mesa software Vulkan menjadi fallback wajib jika GPU fisik kompatibel tidak ada. Jika Vulkan tidak dapat digunakan dengan aman, fail closed; inferensi CPU dilarang.

## Kebijakan sumber daya

Dokumen desain sumber menyebut profil 4 GB RAM sistem + 2 GB VRAM diskret sebagai profil terbatas utama dan 2 GB RAM + 2 GB VRAM sebagai target uji peregangan. UMA berbagi memori fisik dan tidak boleh dihitung ganda. Bobot sumber BF16 tidak boleh diasumsikan muat di memori. Turunan terkuantisasi memerlukan asal-usul, kalibrasi, dan pengukuran kualitas. Panjang konteks, batch, konkurensi, dan cache harus konservatif serta diukur pada perangkat nyata.

Ini bukan jaminan persyaratan minimum universal atau klaim performa.

## Integrasi Ollama dan agent

SQLite bukan format model Ollama. Daemon Ollama standar tidak boleh diasumsikan dapat mengeksekusi tensor BLOB SQLite atau runner Python arbitrer. SIFO tidak mengubah instalasi Ollama pengguna. Batas integrasi jangka panjang yang diinginkan adalah layanan SIFO mandiri yang kompatibel dengan API klien, dengan runtime SQLite/Vulkan di belakangnya. Tool calling memerlukan tes parser, skema, izin, pembatalan, dan keselamatan tersendiri; template chat instruct saja bukan bukti kompatibilitas tool call.

## Perilaku kegagalan

Tolak tipe model salah, ketidakcocokan arsitektur, shard hilang, revisi mutable, metadata tensor tidak valid, checksum tidak cocok, anggaran memori terlampaui, dan operator yang tidak didukung. Jangan diam-diam mengganti OLMo 1, OLMo 2, varian OLMo 3 lain, GGUF, provider lain, atau eksekusi CPU ketika target Vulkan diwajibkan.

