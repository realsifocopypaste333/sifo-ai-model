# Spesifikasi shader Vulkan

## Cakupan implementasi saat ini

Runtime SIFO saat ini menggunakan **wgpu + WGSL** untuk mengompilasi dan menjalankan pipeline komputasi Vulkan nyata untuk perkalian matriks padat dan proyeksi vektor-matriks batch-satu. Jalur bobot BF16 dan INT8 per-kanal keluaran, cache bobot perangkat persisten, scratch buffer yang digunakan ulang, dispatch dengan pemeriksaan batas, dan perbandingan referensi CPU telah diimplementasikan serta diuji melalui smoke test Vulkan.

Ini **belum merupakan transformer OLMo yang sepenuhnya berjalan di GPU**. Setiap proyeksi padat saat ini membaca hasilnya kembali ke host; RMSNorm, normalisasi Q/K, RoPE, attention, pembaruan KV cache, operasi elemen MLP, residual, embedding, dan sampling masih berjalan di CPU. Bagian selebihnya dari dokumen ini menjelaskan kontrak operator dan gerbang penerimaan untuk pekerjaan lanjutan; isinya bukan klaim bahwa tahap-tahap tersebut telah selesai diimplementasikan. Runtime saat ini mengompilasi WGSL melalui wgpu, bukan mengirimkan paket shader GLSL/SPIR-V yang dikelola secara terpisah.

Setiap kernel harus mendeklarasikan binding, parameter skalar, layout/dtype tensor, alignment, push constants, dimensi workgroup, serta fitur perangkat yang diperlukan. Dimensi runtime dan pemeriksaan batas wajib. Periksa dimensi dispatch terhadap batas perangkat yang telah dikueri.

Kontrak operator awal: matmul A[M,K] × B[K,N] -> C[M,N]; residual/add dengan aturan broadcasting eksplisit; normalisasi menggunakan epsilon checkpoint yang tepat; serta attention dengan posisi, causal mask, layout KV, pemetaan head, dan batas konteks.

Kueri fitur/ekstensi perangkat dan pilih jalur berdasarkan kapabilitas. Untuk jalur Vulkan native tingkat rendah di masa mendatang, kompilasi GLSL secara reproduksibel menjadi SPIR-V, catat versi compiler dan hash sumber, validasi SPIR-V, lalu bandingkan dengan referensi CPU. Jangan mengasumsikan perangkat 0, queue family 0, atau fitur opsional tersedia.

## Admission memori GPU saat runtime, cache resident, dan streaming tile

Launcher native OLMo 3 secara default memaksa Vulkan. Adapter Vulkan hardware
nyata wajib tersedia; adapter Vulkan software/CPU ditolak secara default.

### Memori GPU minimum

- GPU dedicated/discrete harus melaporkan minimal **2.048 MiB VRAM fisik**
  (\`SIFO_VULKAN_MIN_VRAM_MIB\`, default \`2048\`). Ini adalah ambang kelayakan
  perangkat, bukan janji bahwa seluruh 2 GiB dapat dialokasikan untuk satu proses.
- Ambang 2 GiB diperiksa dari kapasitas VRAM fisik/total. Nilainya tidak ditebak
  dari RAM sistem, nama perangkat, atau spesifikasi GPU yang diasumsikan.
- GPU terintegrasi/UMA ditangani terpisah karena berbagi memori host; anggarannya
  memakai \`MemAvailable\` terukur dengan batas 50% dan maksimum 2 GiB.
- GPU dedicated dengan VRAM total minimal 2 GiB tetap memenuhi syarat walaupun
  VRAM yang sedang bebas tidak cukup untuk menampung seluruh model. Dalam mode
  Vulkan paksa, kondisi tersebut memakai tile bobot GPU berbatas, bukan berpindah CPU.

### Anggaran alokasi berbasis kondisi aktual

Pada hardware Linux NVIDIA/AMD yang didukung, runtime mencocokkan adapter Vulkan
terpilih dengan penghitung memori \`nvidia-smi\` atau DRM. Runtime mencatat
memori total dan memori yang sedang bebas. **VRAM total hanya dipakai untuk
pemeriksaan kelayakan 2 GiB; seluruh anggaran alokasi dihitung dari snapshot
memori bebas saat ini.** Adapter yang tidak dapat dicocokkan secara jelas ditolak,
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

### Mode Vulkan paksa dan mode auto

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
- Mode \`auto\` dapat memilih CPU sebelum generasi ketika seluruh bobot tidak
  muat di cache atau benchmark correctness/performa tidak meloloskan adapter.
  Fallback CPU tidak digunakan untuk menyamarkan kegagalan pada mode Vulkan paksa.
- \`SIFO_REQUIRE_VULKAN=1\` membuat permintaan Vulkan gagal secara eksplisit bila
  hardware, admission memori, inisialisasi shader, atau validasi dispatch gagal.

Aturan ini mencakup backend proyeksi matriks padat dan matrix-vector batch-satu
Vulkan saat ini. Aturan tersebut **belum menjadikan seluruh transformer OLMo
GPU-resident**: setiap proyeksi saat ini membaca hasil kembali ke host, sedangkan
RMSNorm, normalisasi Q/K, RoPE, attention, pembaruan KV-cache, operasi elementwise
MLP, residual, embedding, dan sampling masih berjalan di CPU. Streaming tile
menghilangkan keharusan agar seluruh bobot proyeksi muat di VRAM, tetapi dapat
lebih lambat daripada cache resident karena pembacaan SQLite dan upload berulang.

## Gerbang eksekusi OLMo 3 GPU-resident end-to-end

Dokumen ini adalah spesifikasi penerimaan, bukan klaim bahwa implementasi sudah selesai. Backend saat ini melakukan readback host sinkron setelah setiap proyeksi dense; graph decoder masih menjalankan RMSNorm, normalisasi Q/K, RoPE, grouped-query attention, pembaruan KV-cache, aktivasi SiLU-gated, residual, embedding, dan sampling di CPU. Pemilihan adapter Vulkan saja tidak berarti inferensi GPU penuh.

Implementasi GPU-resident hanya diterima setelah seluruh tahap berikut diimplementasikan dan diukur terhadap graph referensi CPU yang ada:

1. **Kepemilikan dan masa hidup tensor perangkat.** Buat tensor/buffer perangkat bertipe dengan shape, strides, dtype, alignment, usage flags, ownership, dan pooling berbatas yang eksplisit. Pertahankan hidden states, Q/K/V, konteks attention, intermediate MLP, logits, dan halaman KV-cache di perangkat selama operator berurutan. Readback host hanya diizinkan untuk pemilihan/output token, diagnostik yang diminta secara eksplisit, dan jalur checkpoint/debug yang dibatasi.
2. **Fusion proyeksi dan normalisasi.** Pertahankan seluruh bobot proyeksi di perangkat berdasarkan anggaran admission yang menghitung keseluruhan working set aktual (termasuk KV cache, scratch buffer, staging, dan headroom fragmentasi). Gabungkan RMSNorm + linear projection yang kompatibel jika parity tetap benar. Jangan melakukan evict/upload ulang bobot pada setiap token.
3. **Kernel posisi dan attention.** Implementasikan Q/K RMSNorm checkpoint-exact, RoPE/YaRN untuk setiap tipe attention, grouped-query causal attention, sliding-window masking, dan softmax stabil. Pertahankan Q/K/V serta konteks attention di perangkat.
4. **KV cache.** Implementasikan append/read blok KV ring-window dan full-context di GPU, posisi absolut yang benar, wraparound aman, memori terbatas, serta reset eksplisit saat cancellation/error. Hindari salinan CPU per token.
5. **MLP, residual dan embedding.** Implementasikan SiLU-gated MLP yang tepat, residual adds, final norm, lookup token embedding, output-head projection, serta persiapan logits di perangkat. Sampling dapat mulai dipindahkan ke GPU hanya setelah parity deterministik dan semantik random-state ditentukan.
6. **Penjadwalan command dan transfer.** Batch beberapa operator dalam command encoder, gunakan ulang bind group/pipeline/staging buffer, hindari queue-wide wait di token loop, dan gunakan readback asinkron hanya pada batas konsumsi host yang sebenarnya. Jangan membuat readback asynchronous saat operator CPU berikutnya masih memerlukan hasilnya.
7. **Kebijakan kapabilitas dan memori.** Probe limit/fitur perangkat fisik, validasi batas workgroup/storage, dan sisakan headroom memori. Prioritaskan Vulkan ketika seluruh working set yang didukung muat; pilih CPU secara otomatis ketika memori atau kapabilitas wajib tidak mencukupi sebelum output dikirim, lalu laporkan alasannya. Pengaturan diagnostik `SIFO_REQUIRE_VULKAN=1` dapat digunakan untuk meminta startup gagal secara eksplisit saat kualifikasi hardware. Laporkan adapter terpilih, fitur, residency cache, jumlah dispatch, byte upload/readback, synchronization wait, eviction, dan fallback.
8. **Penerimaan correctness dan performa.** Bandingkan setiap operator serta full logits dengan referensi CPU pada fixture tetap dan checkpoint OLMo 3 nyata; sertakan toleransi per dtype dan edge case (konteks panjang, SWA wrap, full attention, batch-one decode, prefill chunking, cancellation, OOM, dan restart). Benchmark warm/cold prefill tokens/s, decode tokens/s, latency token p50/p95, peak memori perangkat, upload/readback bytes per token yang dihasilkan, dan utilisasi CPU. Catat model GPU, driver, Vulkan API, versi compiler/runtime, power mode, clock, serta perintah pengujian. Jangan menerima performa hanya berdasarkan microbenchmark matmul.

### Definisi Vulkan max

Rilis Vulkan-max harus menunjukkan operator graph decoder yang didukung berjalan pada perangkat Vulkan fisik, tanpa fallback CPU pada pengujian forced-Vulkan, dan tanpa readback host rutin di antara operator decoder. Rilis harus lulus parity dengan referensi CPU dan menunjukkan peningkatan decode/prefill end-to-end yang dapat direproduksi pada hardware yang disebutkan. Hardware yang tidak didukung harus memilih CPU dan melaporkan alasan kapabilitas atau memori yang tepat sebelum generasi dimulai; sistem tidak boleh diam-diam menurunkan jalur. Sampai semua syarat ini tercapai, runtime harus disebut **proyeksi dense yang dipercepat Vulkan**, bukan transformer Vulkan penuh.
