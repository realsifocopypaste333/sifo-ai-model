# Spesifikasi Shader Vulkan

**Status: spesifikasi saja.** Kernel GLSL produksi dan biner SPIR-V belum tersedia sebagai implementasi lengkap berdasarkan dokumen sumber ini.

Setiap kernel harus mendeklarasikan binding, parameter skalar, layout/dtype tensor, alignment, push constants, dimensi workgroup, serta fitur perangkat yang diperlukan. Dimensi runtime dan pemeriksaan batas wajib. Periksa dimensi dispatch terhadap batas perangkat yang telah dikueri.

Kontrak operator awal:
- Matmul A[M,K] × B[K,N] -> C[M,N].
- Residual/add dengan aturan broadcasting eksplisit.
- Normalisasi menggunakan epsilon checkpoint yang tepat.
- Attention dengan posisi, causal mask, layout KV, pemetaan head, dan batas konteks.

Kueri fitur/ekstensi perangkat dan pilih jalur berdasarkan kapabilitas. Kompilasi GLSL secara reproduksibel menjadi SPIR-V, catat versi compiler dan hash sumber, validasi SPIR-V, lalu bandingkan dengan referensi CPU. Jangan mengasumsikan perangkat 0, queue family 0, atau fitur opsional tersedia.

## Admission memori GPU saat runtime dan fallback CPU yang aman

Launcher native memprioritaskan Vulkan, tetapi Vulkan tidak diwajibkan ketika
perangkat terpilih tidak dapat menampung seluruh working set aktif dengan aman.
Pada hardware Linux yang didukung, runtime menggunakan penghitung memori bebas
yang dicocokkan dengan adapter terpilih (penghitung VRAM DRM atau `nvidia-smi`;
UMA menggunakan `MemAvailable` dari host). Jika adapter tidak dapat dicocokkan
secara unik atau memori bebas tidak dapat diverifikasi, runtime memilih jalur
referensi CPU daripada menebak kapasitas dari total VRAM nominal.

Kebijakan memori perangkat SIFO saat ini:

- Sisakan 30% dari memori perangkat yang sedang bebas untuk desktop, driver,
  dan proses lain.
- Batasi anggaran memori perangkat SIFO maksimal 2 GiB, terlepas dari total VRAM
  yang terpasang.
- Sisakan cadangan runtime tambahan (maksimal 128 MiB) untuk resource pipeline
  dan driver.
- Batasi cache bobot persisten hingga maksimal 80% dari sisa anggaran alokasi;
  bobot cache dan semua scratch buffer yang dapat digunakan ulang berbagi satu
  batas alokasi agregat.
- Tolak model jika seluruh working set bobot proyeksi dan vocabulary tidak muat.
  Jangan melakukan streaming/upload ulang LRU bobot parsial di setiap token decode.
- Ubah kegagalan alokasi perangkat menjadi error backend Vulkan. Ulangi request
  pada CPU hanya sebelum teks respons dikirim; jangan pernah menggandakan output
  yang sudah di-stream.

Untuk GPU 2 GiB, SIFO **tidak** mencoba memakai seluruh 2 GiB. SIFO hanya
menganggarkan 70% dari VRAM yang sedang bebas, lalu menyisihkan sebagian lagi
sebagai cadangan resource runtime. Penghitung memori bebas adalah snapshot saat
startup, bukan jaminan bahwa proses lain tidak akan mengambil VRAM setelahnya;
kegagalan alokasi tetap akan memicu pemulihan ke CPU.

Aturan ini saat ini mencakup bobot proyeksi Vulkan dan scratch buffer Vulkan.
Aturan tersebut tidak berarti seluruh transformer sudah GPU-resident:
attention, KV cache, normalisasi, RoPE, aktivasi, residual, embedding, dan
sampling masih berjalan di CPU pada graph saat ini. Operator-operator tersebut
harus dipindahkan dan diuji parity-nya sebelum menyatakan seluruh pekerjaan
berat model berjalan di GPU.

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
8. **Penerimaan correctness dan performa.** Bandingkan setiap operator serta full logits dengan referensi CPU pada fixture tetap dan checkpoint OLMo 3 nyata; sertakan toleransi per dtype dan edge case (konteks panjang, SWA wrap, full attention, batch-one decode, prefill chunking, cancellation, OOM, restart). Benchmark warm/cold prefill tokens/s, decode tokens/s, latency token p50/p95, peak memori perangkat, upload/readback bytes per token yang dihasilkan, dan utilisasi CPU. Catat model GPU, driver, Vulkan API, versi compiler/runtime, power mode, clock, serta perintah pengujian. Jangan menerima performa hanya berdasarkan microbenchmark matmul.

### Definisi Vulkan max

Rilis Vulkan-max harus menunjukkan operator graph decoder yang didukung berjalan pada perangkat Vulkan fisik, tanpa fallback CPU pada pengujian forced-Vulkan, dan tanpa readback host rutin di antara operator decoder. Rilis harus lulus parity dengan referensi CPU dan menunjukkan peningkatan decode/prefill end-to-end yang dapat direproduksi pada hardware yang disebutkan. Hardware yang tidak didukung harus memilih CPU dan melaporkan alasan kapabilitas atau memori yang tepat sebelum generasi dimulai; sistem tidak boleh diam-diam menurunkan jalur. Sampai semua syarat ini tercapai, runtime harus disebut **proyeksi dense yang dipercepat Vulkan**, bukan transformer Vulkan penuh.
