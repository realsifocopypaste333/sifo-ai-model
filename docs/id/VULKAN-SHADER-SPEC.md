# Spesifikasi shader Vulkan

## Cakupan implementasi saat ini

Runtime SIFO saat ini menggunakan **wgpu + WGSL** untuk mengompilasi dan menjalankan pipeline komputasi Vulkan nyata untuk perkalian matriks padat dan proyeksi vektor-matriks batch-satu. Jalur bobot BF16 dan INT8 per-kanal keluaran, cache bobot perangkat persisten, scratch buffer yang digunakan ulang, dispatch dengan pemeriksaan batas, dan perbandingan referensi CPU telah diimplementasikan serta diuji melalui smoke test Vulkan.

Ini **belum merupakan transformer OLMo yang sepenuhnya berjalan di GPU**. Setiap proyeksi padat saat ini membaca hasilnya kembali ke host; RMSNorm, normalisasi Q/K, RoPE, attention, pembaruan KV cache, operasi elemen MLP, residual, embedding, dan sampling masih berjalan di CPU. Bagian selebihnya dari dokumen ini menjelaskan kontrak operator dan gerbang penerimaan untuk pekerjaan lanjutan; isinya bukan klaim bahwa tahap-tahap tersebut telah selesai diimplementasikan. Runtime saat ini mengompilasi WGSL melalui wgpu, bukan mengirimkan paket shader GLSL/SPIR-V yang dikelola secara terpisah.

Setiap kernel harus mendeklarasikan binding, parameter skalar, layout/dtype tensor, alignment, push constants, dimensi workgroup, serta fitur perangkat yang diperlukan. Dimensi runtime dan pemeriksaan batas wajib. Periksa dimensi dispatch terhadap batas perangkat yang telah dikueri.

Kontrak operator awal: matmul A[M,K] × B[K,N] -> C[M,N]; residual/add dengan aturan broadcasting eksplisit; normalisasi menggunakan epsilon checkpoint yang tepat; serta attention dengan posisi, causal mask, layout KV, pemetaan head, dan batas konteks.

Kueri fitur/ekstensi perangkat dan pilih jalur berdasarkan kapabilitas. Untuk jalur Vulkan native tingkat rendah di masa mendatang, kompilasi GLSL secara reproduksibel menjadi SPIR-V, catat versi compiler dan hash sumber, validasi SPIR-V, lalu bandingkan dengan referensi CPU. Jangan mengasumsikan perangkat 0, queue family 0, atau fitur opsional tersedia.

## Admission memori GPU saat runtime dan fallback CPU yang aman

Launcher native memprioritaskan Vulkan, tetapi Vulkan tidak diwajibkan ketika perangkat terpilih tidak dapat menampung seluruh working set aktif dengan aman. Pada hardware Linux yang didukung, runtime menggunakan penghitung memori bebas yang dicocokkan dengan adapter terpilih (penghitung VRAM DRM atau `nvidia-smi`; UMA menggunakan `MemAvailable` dari host). Jika adapter tidak dapat dicocokkan secara unik atau memori bebas tidak dapat diverifikasi, runtime memilih jalur referensi CPU daripada menebak kapasitas dari total VRAM nominal.

Kebijakan memori perangkat SIFO saat ini:

- Pada GPU dedicated/discrete, sisakan 30% dari VRAM yang sedang bebas untuk desktop, driver, dan proses lain. Tidak ada batas SIFO tambahan yang dipatok tetap pada 2 GiB; snapshot memori bebas menjadi batas admission.
- Pada GPU terintegrasi/adapter UMA, pertahankan batas memori bersama yang lebih ketat: maksimal 50% dari memori sistem yang sedang tersedia dan tidak lebih dari 2 GiB.
- Sisakan cadangan runtime tambahan (hingga 128 MiB) untuk resource pipeline dan driver.
- Batasi cache bobot persisten hingga maksimal 80% dari sisa anggaran alokasi; cache bobot dan seluruh scratch buffer yang dapat digunakan ulang berbagi satu batas alokasi agregat.
- Dalam mode `auto`, tolak pemilihan Vulkan jika seluruh working set bobot proyeksi dan vocabulary tidak muat; jalur referensi CPU menghindari upload berulang yang dapat diprediksi pada setiap token.
- Dalam mode `vulkan` yang dipaksa secara eksplisit, jangan beralih ke CPU hanya karena cache bobot persisten lebih kecil daripada model. Streaming tile proyeksi berbatas melalui scratch buffer Vulkan yang digunakan ulang, dan tetap tegakkan anggaran alokasi. Ini menjamin percobaan dispatch Vulkan, bukan bahwa seluruh model muat di VRAM atau bahwa streaming berjalan cepat. Kegagalan alokasi perangkat yang nyata tetap fatal dalam mode paksa; jangan melakukan overcommit memori atau menyembunyikan error kehabisan memori.
- Ubah kegagalan alokasi perangkat menjadi error backend Vulkan. Ulangi request pada CPU hanya sebelum teks respons dikirim; jangan pernah menggandakan output yang sudah di-stream.

Untuk GPU discrete dengan 8 GiB memori bebas saat pemeriksaan, SIFO menganggarkan hingga 70% dari snapshot tersebut, lalu menyisihkan cadangan resource runtime; cache bobot persisten dibatasi hingga 80% dari sisa anggaran alokasi agregat. Pada UMA, batas terpisah 2 GiB / 50% dari memori bebas mencegah jalur GPU mengambil porsi besar dari RAM sistem bersama. Penghitung memori bebas adalah snapshot saat startup, bukan jaminan bahwa proses lain tidak akan mengambil memori setelahnya; kegagalan alokasi tetap memicu jalur pemulihan CPU.

Aturan ini saat ini mencakup bobot proyeksi Vulkan dan scratch buffer Vulkan. Streaming paksa tetap membaca tile proyeksi berbatas dari SQLite/memori host lalu mengunggahnya ke Vulkan sesuai kebutuhan; jalur ini dapat jauh lebih lambat daripada kumpulan bobot yang seluruhnya resident. Hal ini tidak membuat seluruh transformer menjadi GPU-resident: attention, KV cache, normalisasi, RoPE, aktivasi, residual, embedding, dan sampling masih berjalan di CPU pada graph saat ini. Operator-operator tersebut harus dipindahkan dan diuji parity-nya sebelum menyatakan inferensi Vulkan penuh.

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
