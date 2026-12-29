# Desain Runtime Vulkan–SQLite (Vulkan wajib pada GPU kompatibel)

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

Dokumen ini menjelaskan kontrak desain untuk pendekatan paging Vulkan pada runtime OLMo berbasis SQLite. Dokumen sumber adalah spesifikasi rekayasa; status runtime yang benar-benar tersedia harus dibaca bersama Wiki dan kode branch aktif.

## 1. Jalur data end-to-end

Checkpoint OLMo yang dipatok -> importer terbatas -> katalog tensor SQLite dan chunk terkompresi ber-checksum -> pembaca chunk RAM/LRU terbatas -> dekuantisasi blok opsional -> staging ring host-visible Vulkan -> buffer bobot aktif device-local -> compute pipeline -> buffer aktivasi/KV -> logits -> sampler -> tokenizer -> teks hasil generasi.

SQLite tetap menjadi penyimpanan model kanonis. Jangan membuat sidecar .data kedua yang menjadi sumber kebenaran. Ekspor/cache opsional di masa depan hanya boleh berupa artefak yang dapat dibuang dan dibangun ulang dengan asal-usul eksplisit.

## 2. Kepemilikan dan anggaran memori

### Penyimpanan SSD/HDD
Memuat tensor model lengkap yang terkompresi, metadata, tokenizer, dan konfigurasi. Pembacaan dilakukan dalam chunk dengan checksum. Halaman SQLite dan cache halaman OS dihitung sebagai penggunaan memori host saat diukur.

### RAM sistem
Memuat buffer baca/dekompresi SQLite terbatas, LRU chunk terdekode, scratch kuantisasi/dekuantisasi, staging unggah Vulkan, aktivasi yang sengaja dipertahankan pada host. Hindari rekonstruksi tensor penuh kecuali untuk tes kebenaran berukuran kecil.

### Memori perangkat Vulkan
Memuat buffer device-local yang dapat digunakan ulang untuk bobot layer aktif/intermediate, buffer aktivasi, KV cache dengan anggaran terpisah, descriptor set, pipeline, dan metadata kecil. Hindari alokasi per token/layer ketika kapasitas reusable tersedia. Evict atau gunakan ulang area bobot hanya setelah pekerjaan GPU terkait selesai (fence/timeline semaphore), bukan segera setelah queue submit.

Anggaran memori adalah kebijakan admission-control keras, bukan sekadar target. Hitung overhead driver, alignment, descriptor/pipeline, staging, tile matriks sementara, aktivasi, dan KV cache. Pada UMA, host dan device memakai memori fisik yang sama; jangan menghitungnya sebagai dua pool 2 GB terpisah.

## 3. Inisialisasi perangkat Vulkan

Backend produksi harus membuat instance Vulkan, menginventarisasi perangkat fisik, membaca properti/limit/extension/feature/heap, memilih queue family yang mendukung compute (bukan mengasumsikan indeks 0), memilih perangkat berdasarkan kapabilitas dan kebijakan memori, membaca VkMemoryRequirements setiap buffer, memilih memoryTypeBits yang cocok, lalu memeriksa setiap hasil Vulkan.

Jangan hard-code memoryTypeIndex=0 atau mengalokasikan size_bytes tanpa membaca ukuran/alignment/memoryTypeBits yang diwajibkan. Memori device-local diutamakan untuk bobot komputasi, tetapi unggah biasanya membutuhkan staging host-visible. Memori host-visible dan device-local dapat tersedia bersamaan, tetapi tidak dijamin. Flush/invalidate rentang mapped non-coherent sesuai kebutuhan.

## 4. Unggah, dispatch, sinkronisasi, dan penggunaan ulang

Gunakan staging ring host-visible terbatas. Untuk setiap layer aktif:
1. Baca chunk terkompresi terbatas dari SQLite.
2. Verifikasi checksum dan dekompresi ke staging host.
3. Dekuantisasi/konversi hanya tile atau wilayah layer yang dibutuhkan.
4. Salin staging ke buffer bobot device-local yang dapat digunakan ulang.
5. Catat dependensi transfer-ke-compute dan access mask/pipeline stage yang tepat.
6. Bind descriptor set dan dispatch compute dengan pemeriksaan batas.
7. Sinkronkan komputasi dengan consumer komputasi/host berikutnya.
8. Gunakan ulang atau timpa memori setelah fence/timeline semaphore menyatakan pekerjaan sebelumnya selesai.

Pointer hasil mapping Vulkan tidak otomatis menjadi buffer NumPy yang kompatibel. PyVulkan pointer wrapper dan mapping host membutuhkan marshalling eksplisit serta teruji. Jangan mengasumsikan np.frombuffer pada vkMapMemory bekerja lintas binding/driver. Pertimbangkan extension native kecil atau lapisan binding yang teruji.

## 5. Kebutuhan compute shader

Kernel matmul sekali jalan 2048x2048 hanya sketsa. Kernel produksi wajib memakai dimensi runtime M/N/K, pemeriksaan batas, dan mendukung layout/transposisi/stride/dtype checkpoint yang sebenarnya. Kernel dot-product skalar naif dapat lambat dan melampaui register/memori. Mulai dari kebenaran, lalu optimasi tile/shared-memory setelah dibandingkan dengan referensi CPU.

Cakupan operator graf OLMo meliputi embedding lookup; RMSNorm/LayerNorm sesuai checkpoint; proyeksi Q/K/V dan attention score/value; causal masking dan positional behavior; proyeksi output dan residual; aktivasi/proyeksi MLP; normalisasi akhir dan vocabulary/logit projection; operasi baca/tulis KV cache.

Jangan menebak detail arsitektur dari deskripsi generik OLMo. Baca config dan implementasi upstream yang dipatok, lalu uji nama/shape tensor, normalisasi, attention, dan aktivasi.

Kompilasi GLSL ke SPIR-V secara reproduksibel (misalnya glslangValidator atau shaderc), catat versi compiler serta hash shader, validasi SPIR-V, dan simpan biner hasil sebagai build artifact, bukan source yang diedit manual. Backend harus gagal jelas jika shader/operator wajib hilang.

## 6. KV cache dan kebijakan konteks

Untuk layout multi-head attention konvensional dengan 16 layer, hidden width 2048, batch 1, panjang urutan 2048, dan K/V FP16, estimasi sederhana:

2 (K,V) × 16 layer × 2048 token × 2048 nilai × 2 byte = 256 MiB.

Ini hanya estimasi berdasarkan layout tersebut, bukan pengganti pemeriksaan implementasi attention model yang dipatok. KV cache terkuantisasi atau konteks lebih pendek dapat mengurangi memori, tetapi membutuhkan tes akurasi/kebenaran sendiri. Sisihkan memori untuk aktivasi, logits, buffer sementara, dan runtime; jangan menghabiskan seluruh VRAM untuk KV cache.

## 7. Kebijakan benchmark RAM 2 GB + VRAM 2 GB

Ini target minimum untuk diukur, bukan konfigurasi OLMo-1B yang dijamin. Mulai dari batch 1, konteks pendek, bobot INT8 blok, staging ring kecil, dan batas KV cache konservatif. Ukur peak RSS, cache halaman SQLite/OS, penggunaan Vulkan heap, UMA, bandwidth unggah, latensi layer, token/detik, dan kebenaran output.

Pada UMA, laporkan satu anggaran memori fisik bersama dan pembagiannya sejauh dapat diamati. Jangan menjumlahkan RAM 2 GB + VRAM 2 GB seolah pool terpisah.

Backend hanya diterima setelah generasi prompt-ke-teks lengkap dari bobot SQLite berjalan dalam batas yang dinyatakan. Paging disk mengurangi memori bobot resident, tetapi tidak menghilangkan kebutuhan komputasi, aktivasi, KV cache, atau driver.

## 8. Mengapa tidak otomatis lebih ringan dari Ollama?

Runtime SQLite yang memuat layer per layer dapat menurunkan bobot resident pada workload tertentu, tetapi dapat menambah pembacaan disk, dekompresi, transfer CPU/GPU, dan overhead sinkronisasi. Ollama/llama.cpp juga mendukung offload dan eksekusi terkuantisasi. Karena itu tidak ada klaim umum lebih cepat/lebih hemat memori tanpa benchmark pada perangkat, model, kuantisasi, dan konteks yang sama.

Alasan jalur ini adalah arsitektur penyimpanan/eksekusi SQLite-Git yang transparan, bukan klaim tak terverifikasi bahwa SIFO selalu lebih cepat atau ringan.

## 9. Gerbang penerimaan

Uji pemilihan perangkat dan memory type; alokasi buffer sesuai requirement/alignment/heap/budget; staging/barrier/fence/timeline dan penggunaan ulang aman; shader dengan bounds check dan parity operator; output layer/logits OLMo terhadap referensi; KV cache saat prefill dan decode; generasi prompt-to-text dari bobot SQLite; dan pengukuran host/device/UMA pada target 2 GB.

## 10. Tinjauan prototipe Python empat file

Prototipe compiler.py, vulkan_engine.py, runtime.py, dan main.py berguna sebagai sketsa, bukan implementasi produksi. Perbaikannya:
- Jangan hapus database/sidecar lama sebelum impor; gunakan model store SQLite transaksional dan resume.
- Jangan membuat format .db + .data paralel; SQLite harus tetap kanonis.
- Jangan memuat seluruh tensor via get_tensor; gunakan slice/stream terbatas.
- Jangan menggunakan satu skala untuk seluruh tensor; impor lossless dahulu lalu kuantisasi blok berversi dengan metadata dan tes error.
- Simpan shape sebagai JSON terstruktur, bukan teks tuple Python.
- Jangan memilih perangkat, queue, atau memory type dengan indeks 0; kueri kemampuan, queue compute, heap, kebutuhan buffer, alignment, dan memoryTypeBits.
- Kelola lifecycle instance/device/queue/pool/buffer, staging host, buffer device-local, flush/invalidate, descriptor, pipeline, dispatch, fence, device-loss, error alokasi, dan reuse aman.
- Jangan menganggap pointer Vulkan mendukung Python buffer protocol.
- Runtime membaca chunk dari SQLiteModelStore, bukan sidecar mmap kedua.
- Jangan memakai eval(shape); gunakan metadata JSON tervalidasi.
- Hindari query SQL LIKE lebar untuk setiap layer dan jangan menebak prefix tensor.
- Mengunggah bobot bukan berarti layer sudah dihitung; jalankan seluruh graf checkpoint, prefill, decode, KV, logits, sampling, EOS, stop, dan tokenizer.
- Batasi queue staging, buffer dekompresi/aktivasi, KV cache, logits, dan prefetch dengan backpressure.
- Tes referensi/kebenaran CPU tetap harus berjalan tanpa Vulkan; inferensi produksi pada mesin dengan GPU fisik kompatibel Vulkan wajib menggunakan Vulkan. Inferensi CPU hanya fallback jika GPU kompatibel tidak tersedia.
- Kompilasi GLSL secara reproduksibel; headless compute tidak membutuhkan swapchain.
- Jangan memasang ulang atau mengubah instalasi Ollama/Vulkan pengguna.

## Status

Dokumen ini adalah desain teknis. Backend Vulkan adalah backend inferensi wajib pada mesin dengan GPU fisik kompatibel Vulkan. Operator yang belum tersedia harus dilaporkan sebagai penghambat dan tidak boleh dialihkan ke CPU. Jangan menyatakan keseluruhan graf OLMo berjalan di Vulkan sebelum semua operator, parity, sinkronisasi, memori, dan penerimaan perangkat nyata berhasil.


## Jalur eksekusi Vulkan saat ini dan efisiensi GPU

Backend opsional memakai wgpu-native melalui backend Vulkan. Pemilihan perangkat meminta preferensi adapter berkinerja tinggi dan mencatat informasi adapter serta limit perangkat WebGPU. Backend tidak mengganti driver vendor dan tidak mengklaim memiliki kueri portable untuk budget VRAM yang tersedia secara real-time.

Jalur proyeksi dense kini memiliki:
- **Bobot BF16 dengan presisi sumber.** Tile checkpoint OLMo native tetap berupa word BF16 mentah 16-bit dalam cache proyeksi host. Saat upload Vulkan, dua nilai BF16 dikemas menjadi satu word 32-bit lalu dikembangkan ke FP32 di shader; perkalian matriks tetap mengakumulasi dan menghasilkan FP32. Ini mengurangi setengah byte cache dan upload bobot BF16 tanpa mengubah format presisi sumber checkpoint. Input matriks FP32 generik tetap didukung.
- **Admission cache seluruh working set.** OLMo melaporkan ukuran working set proyeksi dense dalam FP32 dan BF16. Cache host dan cache bobot GPU hanya mempertahankan satu set proyeksi jika seluruh working set representasi terkait muat dalam anggaran. LRU autoregresif parsial akan mengusir layer awal sebelum token berikutnya memakainya lagi, sehingga set yang terlalu besar melewati cache daripada mengalami churn.
- **Buffer bobot/input/output/parameter yang dapat digunakan ulang.** Model yang tidak muat di cache bobot GPU dialirkan melalui satu buffer scratch bobot yang reusable. Buffer scratch perangkat hanya tumbuh ketika tile yang lebih besar memerlukannya.
- **Cache bind-group terbatas.** Hingga 256 bind-group dapat digunakan ulang jika identitas buffer GPU dan rentang binding tidak berubah. Cache dibersihkan ketika scratch buffer tumbuh atau buffer bobot cache di-evict, sehingga binding lama tidak digunakan kembali.
- **Shader matrix-vector khusus batch-1.** Inferensi autoregresif memproses satu token per langkah, sehingga setiap invocation menghitung satu neuron output, bukan membuang sebagian besar lane pada kernel matriks 16×16.
- **Shader matrix/matrix bertile** untuk M yang lebih besar, dengan ukuran binding dan dimensi dispatch dibatasi oleh limit wgpu aktual.
- **Proyeksi vocabulary BF16.** Bila checkpoint menyediakan bobot output BF16, tile vocabulary dapat menggunakan jalur Vulkan BF16 terkemas yang sama dan kunci admission cache seluruh vocabulary yang terpisah.
- **Telemetri dispatch.** Statistik backend menyediakan hit/miss/eviction cache, admission/bypass cache model, upload bobot, pembuatan scratch buffer, hit/miss bind-group, dispatch, byte readback dan byte resident. Batas cache bobot default adalah 1.280 MiB untuk adapter diskret, 384 MiB untuk adapter hardware terintegrasi/tidak terklasifikasi, dan nol untuk adapter software/CPU. Atur dengan `SIFO_VULKAN_WEIGHT_CACHE_MIB`; `SIFO_VULKAN_MAX_BINDING_MIB` membatasi setiap storage binding.

Graf CPU OLMo juga mengurangi overhead host: prefill prompt hanya menghitung logits vocabulary untuk token prompt terakhir; KV sliding-window menyediakan span ring kronologis tanpa menggabungkan seluruh array K/V; attention menggunakan online softmax bertile 256 token dengan akumulasi FP32; sampling Top-K memadatkan kandidat terpilih; decoding stop-string dilewati ketika tidak ada stop-string; dan repetition penalty hanya menyalin ekor riwayat yang diminta.

**Batas eksekusi penting:** embedding, RMSNorm, RoPE, attention, operasi KV cache, SiLU/gating, residual connection, sampling, dan tokenisasi masih berjalan di CPU. Proyeksi matriks dense dan tile vocabulary yang didukung memakai Vulkan, dan setiap hasil proyeksi Vulkan tetap dibaca kembali ke CPU untuk operator CPU berikutnya. Prefill juga masih memproses token secara berurutan. Implementasi ini tetap hybrid Vulkan + CPU, bukan transformer full-GPU. Menghapus readback per proyeksi serta memindahkan operator yang tersisa ke GPU memerlukan graf GPU-resident tervalidasi, termasuk attention dan KV cache.


### Kebijakan default GPU-first, installer, dan driver

Saat ini `packaging/install.sh` dan `packaging/start.sh` menetapkan `SIFO_BACKEND=vulkan` sebagai default. Mode eksplisit `--backend vulkan` gagal secara tegas: server tidak berjalan dan tidak boleh diam-diam beralih ke CPU ketika adapter hardware tidak tersedia/tidak aman, seluruh working set proyeksi transformer plus vocabulary tidak dapat dipertahankan di VRAM, dispatch wajib gagal, atau smoke test startup tidak menghasilkan dispatch GPU maupun bobot model yang resident. `SIFO_BACKEND=auto` adalah mode adaptif opsional; mode ini dapat memilih CPU setelah benchmark workload dengan pemeriksaan kebenaran atau ketika Vulkan tidak dapat diinisialisasi dengan aman. `SIFO_BACKEND=cpu` tetap menjadi override manual. `SIFO_REQUIRE_VULKAN=1` juga membuat mode auto gagal secara tegas ketika Vulkan tidak memenuhi syarat.

Installer memasang paket Python wgpu, lalu menguji apakah adapter Vulkan perangkat keras benar-benar dapat diinisialisasi. Adapter Vulkan software/CPU ditolak secara default; atur `SIFO_VULKAN_ALLOW_SOFTWARE=1` hanya untuk debugging. Probe melaporkan informasi adapter dan limit perangkat. Installer tidak memasang paket dengan sudo, mengganti driver NVIDIA/AMD/Intel, mengubah file Vulkan ICD, atau memodifikasi modul kernel. Pada Debian/Ubuntu, installer menampilkan petunjuk paket loader Vulkan/Mesa yang relevan jika pemeriksaan gagal. Atur `SIFO_REQUIRE_VULKAN=1` agar adapter perangkat keras yang tidak tersedia menjadi kegagalan instalasi.

**Cakupan GPU tetap hybrid:** kebijakan ini memprioritaskan Vulkan untuk operasi proyeksi dense yang sudah diimplementasikan. Embedding, normalisasi, RoPE, attention, KV cache, aktivasi/gating, residual, dan sampling merupakan kesenjangan implementasi sampai kernel Vulkan masing-masing tersedia dan tervalidasi; operator tersebut tidak boleh diam-diam dijalankan sebagai komputasi model CPU pada mesin dengan GPU Vulkan. Tokenisasi dan alur kontrol boleh tetap di CPU. Pemilihan GPU-first tidak berarti seluruh transformer berjalan di GPU atau utilisasi maksimum terjamin.

### Penerimaan

Jalankan pada perangkat target dan bandingkan CPU dengan Vulkan untuk matriks identik serta output model lengkap. Catat model GPU/driver, tipe adapter, limit wgpu, hit rate cache bobot, MiB upload, MiB readback, jumlah dispatch, peak RSS, penggunaan VRAM, latensi per token, dan tokens/detik. Tes software yang lulus atau keberhasilan inisialisasi adapter bukan bukti jalur GPU nyata lebih cepat. Backend harus di-benchmark pada GPU target sebelum mengklaim utilisasi penuh atau peningkatan kecepatan.

### Cache proyeksi memory-mapped yang dapat dibuang

Ketika seluruh working set proyeksi BF16 tidak muat dalam anggaran admission RAM, SIFO dapat memakai cache berbasis file yang dapat dibangun ulang agar tidak terus mendekompresi rentang tensor SQLite yang sama. Cache hanya diaktifkan jika database SQLite memiliki path filesystem dan filesystem cache memiliki ruang kosong yang cukup untuk file proyeksi yang belum tersedia ditambah cadangan keamanan. Atur `SIFO_PROJECTION_CACHE_DIR` untuk menempatkan cache turunan pada filesystem lain.

Cache menyimpan byte BF16 persis untuk proyeksi transformer dense dan matriks vocabulary output. File menggunakan memory mapping; hanya tile baris yang diminta yang dipetakan ke ruang alamat proses. Setiap tile memiliki marker atomik yang berisi identitas model/tensor, SHA-256 tensor sumber SQLite, rentang baris, dan SHA-256 tile. Marker yang hilang atau tidak valid menyebabkan tile dibaca ulang dari SQLite; chunk terkompresi diperiksa sebelum cache dibangun kembali. Database SQLite tetap menjadi satu-satunya penyimpanan model yang otoritatif. File cache dapat dihapus kapan saja dan direkonstruksi.

Untuk checkpoint OLMo 3 1B saat ini, cache proyeksi layer ditambah vocabulary output berukuran sekitar 2,56 GiB. Cache dinonaktifkan bila ruang disk kosong yang diperlukan ditambah cadangan 512 MiB tidak tersedia; inferensi kemudian tetap menggunakan jalur SQLite semula dan melaporkan alasannya. Cache file menghindari query SQLite berulang dan dekompresi Zstandard berulang, tetapi tidak menghilangkan kebutuhan membaca working set model dari penyimpanan ketika working set itu lebih besar daripada RAM. Kecepatan SSD, RAM/cache halaman yang tersedia, dan pengukuran nyata per token tetap menentukan performa. Cache ini bukan jaminan kecepatan interaktif pada setiap perangkat.
