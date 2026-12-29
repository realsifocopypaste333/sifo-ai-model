# Spesifikasi shader Vulkan

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Cakupan implementasi saat ini

Runtime SIFO saat ini menggunakan **wgpu + WGSL di atas Vulkan** untuk perkalian matriks padat, proyeksi vektor-matriks batch-satu, RMSNorm, SiLU, residual dan operasi elementwise lain, RoPE, grouped-query causal attention, serta sampling token. Jalur bobot default mempertahankan kata BF16 sumber tanpa kuantisasi lossy dan mendekodenya di shader proyeksi. Cache bobot persisten, streaming tile GPU berbatas, scratch buffer yang dapat digunakan ulang, pemeriksaan limit perangkat, telemetri dispatch per operator, dan perbandingan dengan referensi CPU telah diimplementasikan.

Ketika mode Vulkan paksa dipilih, graph OLMo native mengarahkan operasi aritmetika model melalui pipeline komputasi Vulkan dan gagal secara eksplisit bila operator wajib tidak dapat didispatch. CPU tetap menangani I/O SQLite/checkpoint, membaca dan menyiapkan tile tensor sumber, pengambilan baris embedding, penyimpanan dan pengurutan KV cache di host, tokenizer, pembangkit angka acak, serta alur HTTP/kontrol. Setiap operator saat ini melewati batas host: input disiapkan ke Vulkan dan hasil dibaca kembali sebelum operasi graph berikutnya. Ini adalah **komputasi model melalui Vulkan, tetapi belum merupakan tensor graph yang sepenuhnya GPU-resident**. Sistem belum menghilangkan transfer host ataupun menyimpan seluruh status KV/aktivasi pada perangkat. Runtime mengompilasi WGSL melalui wgpu, bukan mengirimkan paket shader GLSL/SPIR-V terpisah.

Setiap kernel harus mendeklarasikan binding, parameter skalar, layout/dtype tensor, alignment, push constants, dimensi workgroup, serta fitur perangkat yang diperlukan. Dimensi runtime dan pemeriksaan batas wajib. Periksa dimensi dispatch terhadap batas perangkat yang telah dikueri.

Kontrak operator awal: matmul A[M,K] × B[K,N] -> C[M,N]; residual/add dengan aturan broadcasting eksplisit; normalisasi menggunakan epsilon checkpoint yang tepat; serta attention dengan posisi, causal mask, layout KV, pemetaan head, dan batas konteks.

Kueri fitur/ekstensi perangkat dan pilih jalur berdasarkan kapabilitas. Untuk jalur Vulkan native tingkat rendah di masa mendatang, kompilasi GLSL secara reproduksibel menjadi SPIR-V, catat versi compiler dan hash sumber, validasi SPIR-V, lalu bandingkan dengan referensi CPU. Jangan mengasumsikan perangkat 0, queue family 0, atau fitur opsional tersedia.

## Admission memori GPU saat runtime, cache resident, dan streaming tile

Launcher native OLMo 3 secara default memaksa Vulkan. Adapter Vulkan hardware
nyata wajib tersedia; adapter Vulkan software/CPU ditolak secara default.

### Admission memori GPU (tanpa minimum VRAM tetap)

- Tidak ada syarat minimum tetap 2 GiB atau kapasitas VRAM dedicated tertentu. GPU fisik memenuhi syarat jika menyediakan adapter komputasi Vulkan yang berfungsi dan working set Vulkan aktif dapat dialokasikan dengan aman.
- Admission didasarkan pada informasi memori perangkat saat ini jika tersedia, buffer Vulkan berbatas, cadangan runtime, dan hasil alokasi aktual. Seluruh model tidak harus muat di VRAM; tensor model dapat di-stream dari SQLite melalui staging RAM host terbatas ke buffer Vulkan yang dapat digunakan ulang.
- GPU terintegrasi/UMA berbagi memori host. Anggarannya dihitung dari memori sistem yang tersedia dengan batas konservatif; batas tersebut bukan syarat minimum.

### Anggaran alokasi berbasis kondisi aktual

Pada hardware Linux NVIDIA/AMD yang didukung, runtime mencocokkan adapter Vulkan
terpilih dengan penghitung memori \`nvidia-smi\` atau DRM. Runtime mencatat memori total dan memori yang sedang bebas jika driver menyediakan penghitung yang dapat dipercaya. Anggaran alokasi dihitung dari snapshot memori bebas; jika penghitung tidak tersedia, runtime menggunakan anggaran staging RAM host konservatif dan berbatas, sementara hasil alokasi Vulkan aktual menjadi penentu akhir. Adapter yang tidak dapat dicocokkan secara jelas ditolak,
bukan menggunakan angka memori GPU lain.

- GPU dedicated: mulai dari VRAM bebas saat ini, sisihkan 5% untuk aktivitas
  driver/desktop secara bersamaan (dibatasi 32–128 MiB), dan jangan mengalokasikan
  melebihi anggaran aman yang tersisa.
- UMA: gunakan maksimal 50% dari memori bersama yang sedang tersedia dan tidak
  lebih dari 2 GiB, dengan cadangan runtime terpisah.
- Batas default cache bobot persisten adalah 75% dari anggaran alokasi aman.
  Sisa 25% dicadangkan untuk tile input/bobot/output aktif, staging, dan buffer
  komputasi sementara. \`SIFO_VULKAN_WEIGHT_CACHE_MIB\` dapat secara eksplisit
  menurunkan ukuran cache; nilainya tidak dapat menaikkannya melewati batas aman 75%.
- Batas default storage-binding adalah 128 MiB, lalu dibatasi lagi oleh limit
  Vulkan/WebGPU perangkat dan seperenam belas anggaran alokasi aman saat ini.
  Karena itu ukuran tile upload otomatis mengecil ketika VRAM bebas berkurang.
  \`SIFO_VULKAN_MAX_BINDING_MIB\` dapat digunakan untuk menurunkan batas tersebut.

Penghitung memori adalah snapshot startup, bukan reservasi yang mencegah proses
GPU lain mengambil memori setelahnya. Setiap buffer Vulkan tetap harus berhasil
dialokasikan. Jika alokasi bobot persisten atau tekanan scratch membuat cache
resident tidak aman, runtime melepas cache bobot model terkait lalu mencoba ulang
matriks tersebut menggunakan buffer streaming yang dapat dipakai ulang. Percobaan
ulang tetap menjalankan komputasi di Vulkan; hanya strategi residency bobot yang
berubah. Runtime tidak melakukan overcommit VRAM.

### Vulkan wajib dan fallback CPU khusus perangkat tanpa GPU kompatibel

- Dalam mode \`vulkan\` yang dipaksa secara eksplisit (mode default), runtime
  tidak menolak model hanya karena seluruh bobot proyeksi + vocabulary lebih besar
  daripada cache resident. Runtime mengunggah tile berbatas dari SQLite/memori host
  ke buffer Vulkan yang dapat dipakai ulang dan menjalankan proyeksi di GPU.
- Jika seluruh working set muat di cache aman, bobot dipertahankan di VRAM untuk
  menghindari transfer berulang. Jika tidak muat, bobot di-stream per tile.
- Jika alokasi aktual gagal setelah startup, runtime menurunkan cache bobot
  persisten dan mencoba ulang melalui streaming tile. Jika satu tile aktif saja
  tidak dapat dialokasikan, mode paksa mengembalikan error Vulkan yang jelas;
  runtime tidak diam-diam menjalankan matriks di CPU.
- Mode `auto` wajib memilih Vulkan ketika GPU fisik kompatibel tersedia. Mode ini tidak boleh memilih CPU karena working set tidak muat atau benchmark buruk; gunakan streaming tile Vulkan berbatas atau kembalikan error admission/dispatch. Inferensi CPU hanya diizinkan jika GPU fisik kompatibel Vulkan tidak tersedia.
- \`SIFO_REQUIRE_VULKAN=1\` membuat permintaan Vulkan gagal secara eksplisit bila
  hardware, admission memori, inisialisasi shader, atau validasi dispatch gagal.

Aturan ini mencakup pipeline proyeksi dan pipeline komputasi non-proyeksi
Vulkan yang digunakan oleh graph OLMo native. Seluruh aritmetika pada operator
transformer yang didukung didispatch ke Vulkan dalam mode paksa; shader atau
dispatch yang gagal menghasilkan error, bukan izin untuk menjalankan operator
tersebut di CPU. Pembacaan SQLite, pengambilan baris embedding, penyimpanan dan
packing KV cache, staging host, tokenizer, serta orkestrasi HTTP tetap merupakan
pekerjaan host. Batas antaroperator saat ini melakukan readback host sinkron
sebelum operator berikutnya, sehingga graph belum GPU-resident dan masih dapat
menimbulkan overhead transfer yang besar. Streaming tile menghindari keharusan
agar seluruh working set proyeksi + vocabulary muat di VRAM, tetapi dapat lebih
lambat daripada cache resident karena pembacaan SQLite dan upload berulang.

## Gerbang eksekusi OLMo 3 GPU-resident end-to-end

Dokumen ini adalah spesifikasi penerimaan, bukan klaim bahwa implementasi sudah selesai. Backend saat ini melakukan readback host sinkron setelah setiap proyeksi dense; graph decoder masih menjalankan RMSNorm, normalisasi Q/K, RoPE, grouped-query attention, pembaruan KV-cache, aktivasi SiLU-gated, residual, embedding, dan sampling di CPU. Pemilihan adapter Vulkan saja tidak berarti inferensi GPU penuh.

Implementasi GPU-resident hanya diterima setelah seluruh tahap berikut diimplementasikan dan diukur terhadap graph referensi CPU yang ada:

1. **Kepemilikan dan masa hidup tensor perangkat.** Buat tensor/buffer perangkat bertipe dengan shape, strides, dtype, alignment, usage flags, ownership, dan pooling berbatas yang eksplisit. Pertahankan hidden states, Q/K/V, konteks attention, intermediate MLP, logits, dan halaman KV-cache di perangkat selama operator berurutan. Readback host hanya diizinkan untuk pemilihan/output token, diagnostik yang diminta secara eksplisit, dan jalur checkpoint/debug yang dibatasi.
2. **Fusion proyeksi dan normalisasi.** Pertahankan seluruh bobot proyeksi di perangkat berdasarkan anggaran admission yang menghitung keseluruhan working set aktual (termasuk KV cache, scratch buffer, staging, dan headroom fragmentasi). Gabungkan RMSNorm + linear projection yang kompatibel jika parity tetap benar. Jangan melakukan evict/upload ulang bobot pada setiap token.
3. **Kernel posisi dan attention.** Implementasikan Q/K RMSNorm checkpoint-exact, RoPE/YaRN untuk setiap tipe attention, grouped-query causal attention, sliding-window masking, dan softmax stabil. Pertahankan Q/K/V serta konteks attention di perangkat.
4. **KV cache.** Implementasikan append/read blok KV ring-window dan full-context di GPU, posisi absolut yang benar, wraparound aman, memori terbatas, serta reset eksplisit saat cancellation/error. Hindari salinan CPU per token.
5. **MLP, residual dan embedding.** Implementasikan SiLU-gated MLP yang tepat, residual adds, final norm, lookup token embedding, output-head projection, serta persiapan logits di perangkat. Sampling dapat mulai dipindahkan ke GPU hanya setelah parity deterministik dan semantik random-state ditentukan.
6. **Penjadwalan command dan transfer.** Batch beberapa operator dalam command encoder, gunakan ulang bind group/pipeline/staging buffer, hindari queue-wide wait di token loop, dan gunakan readback asinkron hanya pada batas konsumsi host yang sebenarnya. Jangan membuat readback asynchronous saat operator CPU berikutnya masih memerlukan hasilnya.
7. **Kebijakan kapabilitas dan memori.** Probe limit/fitur perangkat fisik, validasi batas workgroup/storage, dan sisakan headroom. Jika GPU fisik kompatibel tersedia, Vulkan wajib dipilih; jika memori atau kapabilitas tidak cukup, hentikan dengan error yang jelas, jangan pindahkan komputasi model ke CPU. CPU hanya fallback jika GPU Vulkan kompatibel tidak tersedia. Laporkan adapter, fitur, residency cache, dispatch, byte upload/readback, synchronization wait, eviction, dan fallback.
8. **Penerimaan correctness dan performa.** Bandingkan setiap operator serta full logits dengan referensi CPU pada fixture tetap dan checkpoint OLMo 3 nyata; sertakan toleransi per dtype dan edge case (konteks panjang, SWA wrap, full attention, batch-one decode, prefill chunking, cancellation, OOM, dan restart). Benchmark warm/cold prefill tokens/s, decode tokens/s, latency token p50/p95, peak memori perangkat, upload/readback bytes per token yang dihasilkan, dan utilisasi CPU. Catat model GPU, driver, Vulkan API, versi compiler/runtime, power mode, clock, serta perintah pengujian. Jangan menerima performa hanya berdasarkan microbenchmark matmul.

### Definisi Vulkan max

Rilis Vulkan-max harus menunjukkan operator graph decoder yang didukung berjalan pada perangkat Vulkan fisik, tanpa fallback inferensi CPU pada sistem dengan GPU Vulkan, dan tanpa readback host rutin di antara operator decoder. Rilis harus lulus parity dengan referensi CPU dan menunjukkan peningkatan decode/prefill end-to-end yang dapat direproduksi pada hardware yang disebutkan. Mesin tanpa GPU fisik kompatibel Vulkan boleh memilih CPU dan harus melaporkan keterbatasan hardware sebelum generasi. Mesin yang memiliki GPU Vulkan tidak boleh diam-diam menurunkan jalur ke CPU. Sampai semua syarat ini tercapai, runtime harus disebut **proyeksi dense yang dipercepat Vulkan**, bukan transformer Vulkan penuh.
