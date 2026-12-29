# Spesifikasi Shader Vulkan

**Status: spesifikasi saja.** Kernel GLSL produksi dan biner SPIR-V belum tersedia sebagai implementasi lengkap berdasarkan dokumen sumber ini.

Setiap kernel harus mendeklarasikan binding, parameter skalar, layout/dtype tensor, alignment, push constants, dimensi workgroup, serta fitur perangkat yang diperlukan. Dimensi runtime dan pemeriksaan batas wajib. Periksa dimensi dispatch terhadap batas perangkat yang telah dikueri.

Kontrak operator awal:
- Matmul A[M,K] × B[K,N] -> C[M,N].
- Residual/add dengan aturan broadcasting eksplisit.
- Normalisasi menggunakan epsilon checkpoint yang tepat.
- Attention dengan posisi, causal mask, layout KV, pemetaan head, dan batas konteks.

Kueri fitur/ekstensi perangkat dan pilih jalur berdasarkan kapabilitas. Kompilasi GLSL secara reproduksibel menjadi SPIR-V, catat versi compiler dan hash sumber, validasi SPIR-V, lalu bandingkan dengan referensi CPU. Jangan mengasumsikan perangkat 0, queue family 0, atau fitur opsional tersedia.

## Gerbang eksekusi OLMo 3 GPU-resident end-to-end

Dokumen ini adalah spesifikasi penerimaan, bukan klaim bahwa implementasi sudah selesai. Backend saat ini melakukan readback host sinkron setelah setiap proyeksi dense; graph decoder masih menjalankan RMSNorm, normalisasi Q/K, RoPE, grouped-query attention, pembaruan KV-cache, aktivasi SiLU-gated, residual, embedding, dan sampling di CPU. Pemilihan adapter Vulkan saja tidak berarti inferensi GPU penuh.

Implementasi GPU-resident hanya diterima setelah seluruh tahap berikut diimplementasikan dan diukur terhadap graph referensi CPU yang ada:

1. **Kepemilikan dan masa hidup tensor perangkat.** Buat tensor/buffer perangkat bertipe dengan shape, strides, dtype, alignment, usage flags, ownership, dan pooling berbatas yang eksplisit. Pertahankan hidden states, Q/K/V, konteks attention, intermediate MLP, logits, dan halaman KV-cache di perangkat selama operator berurutan. Readback host hanya diizinkan untuk pemilihan/output token, diagnostik yang diminta secara eksplisit, dan jalur checkpoint/debug yang dibatasi.
2. **Fusion proyeksi dan normalisasi.** Pertahankan seluruh bobot proyeksi di perangkat berdasarkan anggaran admission yang menghitung keseluruhan working set aktual (termasuk KV cache, scratch buffer, staging, dan headroom fragmentasi). Gabungkan RMSNorm + linear projection yang kompatibel jika parity tetap benar. Jangan melakukan evict/upload ulang bobot pada setiap token.
3. **Kernel posisi dan attention.** Implementasikan Q/K RMSNorm checkpoint-exact, RoPE/YaRN untuk setiap tipe attention, grouped-query causal attention, sliding-window masking, dan softmax stabil. Pertahankan Q/K/V serta konteks attention di perangkat.
4. **KV cache.** Implementasikan append/read blok KV ring-window dan full-context di GPU, posisi absolut yang benar, wraparound aman, memori terbatas, serta reset eksplisit saat cancellation/error. Hindari salinan CPU per token.
5. **MLP, residual dan embedding.** Implementasikan SiLU-gated MLP yang tepat, residual adds, final norm, lookup token embedding, output-head projection, serta persiapan logits di perangkat. Sampling dapat mulai dipindahkan ke GPU hanya setelah parity deterministik dan semantik random-state ditentukan.
6. **Penjadwalan command dan transfer.** Batch beberapa operator dalam command encoder, gunakan ulang bind group/pipeline/staging buffer, hindari queue-wide wait di token loop, dan gunakan readback asinkron hanya pada batas konsumsi host yang sebenarnya. Jangan membuat readback asynchronous saat operator CPU berikutnya masih memerlukan hasilnya.
7. **Kebijakan kapabilitas dan memori.** Probe limit/fitur perangkat fisik, validasi batas workgroup/storage, sisakan headroom memori, dan buat mode `vulkan` gagal secara eksplisit jika kernel wajib tidak tersedia. Mode `auto` boleh memilih CPU hanya sebagai fallback eksplisit dan harus melaporkan alasannya. Laporkan adapter terpilih, fitur, residency cache, jumlah dispatch, byte upload/readback, synchronization wait, eviction, dan fallback.
8. **Penerimaan correctness dan performa.** Bandingkan setiap operator serta full logits dengan referensi CPU pada fixture tetap dan checkpoint OLMo 3 nyata; sertakan toleransi per dtype dan edge case (konteks panjang, SWA wrap, full attention, batch-one decode, prefill chunking, cancellation, OOM, restart). Benchmark warm/cold prefill tokens/s, decode tokens/s, latency token p50/p95, peak memori perangkat, upload/readback bytes per token yang dihasilkan, dan utilisasi CPU. Catat model GPU, driver, Vulkan API, versi compiler/runtime, power mode, clock, serta perintah pengujian. Jangan menerima performa hanya berdasarkan microbenchmark matmul.

### Definisi Vulkan max

Rilis Vulkan-max harus menunjukkan operator graph decoder yang didukung berjalan pada perangkat Vulkan fisik, tanpa fallback CPU pada pengujian forced-Vulkan, dan tanpa readback host rutin di antara operator decoder. Rilis harus lulus parity dengan referensi CPU dan menunjukkan peningkatan decode/prefill end-to-end yang dapat direproduksi pada hardware yang disebutkan. Hardware yang tidak didukung harus gagal dengan pesan kapabilitas atau memori yang tepat, bukan diam-diam menurunkan jalur. Sampai semua syarat ini tercapai, runtime harus disebut **proyeksi dense yang dipercepat Vulkan**, bukan transformer Vulkan penuh.
