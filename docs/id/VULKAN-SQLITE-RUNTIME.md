# Desain Runtime Hybrid Vulkan–SQLite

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
- Binding Vulkan tetap extra opsional; tes penyimpanan dan CPU harus berjalan tanpa Vulkan.
- Kompilasi GLSL secara reproduksibel; headless compute tidak membutuhkan swapchain.
- Jangan memasang ulang atau mengubah instalasi Ollama/Vulkan pengguna.

## Status

Dokumen ini adalah desain teknis. Backend Vulkan saat ini di branch aktif hanya mempercepat perkalian matriks padat. Jangan menyatakan keseluruhan graf OLMo berjalan di Vulkan sebelum semua operator, parity, sinkronisasi, memori, dan penerimaan perangkat nyata berhasil.


## Jalur eksekusi Vulkan saat ini dan efisiensi GPU

Backend opsional saat ini memakai wgpu-native melalui backend Vulkan. Pemilihan perangkat meminta preferensi adapter berkinerja tinggi dan mencatat informasi adapter serta limit perangkat WebGPU. Ini tidak mengubah driver vendor dan tidak mengklaim memiliki kueri portable untuk budget VRAM yang tersedia saat itu.

Jalur proyeksi padat kini memiliki:
- Kebijakan admission untuk seluruh working set cache bobot perangkat. OLMo melaporkan ukuran byte FP32 dari semua proyeksi dense layer; backend hanya mempertahankan bobot model di VRAM jika seluruh set tersebut muat dalam batas cache. Ini mencegah pola LRU yang mengusir setiap layer sebelum token autoregresif berikutnya. Model yang muat memakai kunci model/tensor/rentang baris stabil dan menggunakan ulang bobot resident selama decode.
- Satu buffer scratch bobot yang dapat digunakan ulang untuk model yang tidak muat dalam cache working set penuh, ditambah buffer input, output, dan parameter yang juga reusable. Model besar tidak membuat/menghancurkan buffer pada setiap proyeksi dan tidak memakai cache parsial yang tidak mungkin menghasilkan cache hit.
- Entry point shader matrix-vector khusus batch-1. Inferensi autoregresif memproses satu token per langkah, sehingga kernel ini menghindari sebagian besar lane baris output yang tidak aktif pada kernel matriks 16x16 ketika M=1.
- Kernel matrix/matrix bertile untuk M lebih besar, dengan ukuran binding dan dimensi dispatch dibatasi oleh limit perangkat wgpu yang nyata.
- Penghitung hit/miss/eviction cache, upload, dispatch, readback, dan byte resident. Cache bobot default 384 MiB hanya untuk adapter yang teridentifikasi jelas sebagai GPU diskret, 128 MiB untuk adapter terintegrasi/memori bersama atau yang belum terklasifikasi, dan nol untuk adapter software/CPU. Atur dengan `SIFO_VULKAN_WEIGHT_CACHE_MIB`; isi nol menonaktifkan cache. `SIFO_VULKAN_MAX_BINDING_MIB` membatasi setiap storage binding.

Graf saat ini masih menjalankan embedding, normalisasi, RoPE, attention, operasi KV cache, sampling, dan tokenisasi di CPU. Setiap proyeksi padat masih melakukan readback hasil ke CPU karena operator tersebut memakainya di sana. Jadi jalurnya hybrid Vulkan + CPU, bukan transformer full-GPU. Residensi penuh di GPU dan penghapusan readback per proyeksi membutuhkan porting serta validasi seluruh graf, bukan sekadar mengunggah bobot.

### Pemeriksaan installer dan driver

`./install.sh` memasang paket Python wgpu, lalu menguji apakah adapter Vulkan perangkat keras benar-benar dapat diinisialisasi. Runtime meminta adapter berkinerja tinggi dan secara default menolak adapter Vulkan software/CPU; atur `SIFO_VULKAN_ALLOW_SOFTWARE=1` hanya untuk debugging. Installer melaporkan informasi adapter dan limit perangkat. Installer tidak memasang paket dengan sudo, mengganti driver NVIDIA/AMD/Intel, mengubah file Vulkan ICD, atau memodifikasi modul kernel. Pada Debian/Ubuntu, installer menampilkan petunjuk paket loader Vulkan/Mesa yang relevan jika pemeriksaan gagal. Atur `SIFO_REQUIRE_VULKAN=1` agar adapter perangkat keras yang tidak tersedia menjadi kegagalan instalasi; secara default fallback CPU tetap tersedia.

### Penerimaan

Jalankan pada perangkat target dan bandingkan CPU dengan Vulkan untuk matriks identik serta output model lengkap. Catat model GPU/driver, tipe adapter, limit wgpu, hit rate cache bobot, MiB upload, MiB readback, jumlah dispatch, peak RSS, penggunaan VRAM, latensi per token, dan tokens/detik. Tes software yang lulus atau keberhasilan inisialisasi adapter bukan bukti jalur GPU nyata lebih cepat. Backend harus di-benchmark pada GPU target sebelum mengklaim utilisasi penuh atau peningkatan kecepatan.
