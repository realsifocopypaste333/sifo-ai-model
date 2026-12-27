# Spesifikasi Shader Vulkan

**Status: spesifikasi saja.** Kernel GLSL produksi dan biner SPIR-V belum tersedia sebagai implementasi lengkap berdasarkan dokumen sumber ini.

Setiap kernel harus mendeklarasikan binding, parameter skalar, layout/dtype tensor, alignment, push constants, dimensi workgroup, serta fitur perangkat yang diperlukan. Dimensi runtime dan pemeriksaan batas wajib. Periksa dimensi dispatch terhadap batas perangkat yang telah dikueri.

Kontrak operator awal:
- Matmul A[M,K] × B[K,N] -> C[M,N].
- Residual/add dengan aturan broadcasting eksplisit.
- Normalisasi menggunakan epsilon checkpoint yang tepat.
- Attention dengan posisi, causal mask, layout KV, pemetaan head, dan batas konteks.

Kueri fitur/ekstensi perangkat dan pilih jalur berdasarkan kapabilitas. Kompilasi GLSL secara reproduksibel menjadi SPIR-V, catat versi compiler dan hash sumber, validasi SPIR-V, lalu bandingkan dengan referensi CPU. Jangan mengasumsikan perangkat 0, queue family 0, atau fitur opsional tersedia.
