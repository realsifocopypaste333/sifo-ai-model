# P6-SOFTWARE: Kualifikasi Mesa Vulkan

Halaman ini melacak jalur kualifikasi Vulkan software untuk SIFO. Kontrak engineering lengkap, perintah reproduksi, gerbang penerimaan, dan celah implementasi saat ini ada di [dokumen engineering P6-SOFTWARE](../../docs/VULKAN-P6-SOFTWARE-QUALIFICATION.md).

## Kebijakan wajib

Utamakan GPU komputasi Vulkan fisik yang berfungsi. Jika tidak ada, wajib gunakan rendering Vulkan software Mesa (Lavapipe; keluaran perangkat dapat menampilkan nama llvmpipe). Backend tetap Vulkan. Jangan diam-diam mengganti ke OpenGL, komputasi model CPU, SwiftShader, atau backend non-Vulkan lain.

Hanya ketiadaan GPU Vulkan fisik yang berfungsi yang mengizinkan pemilihan adapter software. Kernel tidak didukung, memori rendah, kegagalan alokasi/dispatch, dan device loss harus fail-closed. CPU boleh menangani I/O SQLite, checksum, staging terbatas, tokenisasi/alur kontrol, dan pengujian referensi independen.

## Status saat ini

**PARTIAL PASS — belum selesai.** Repository memiliki workflow penerimaan full-checkpoint Mesa Vulkan dan tes yang memvalidasi identitas Mesa Lavapipe/llvmpipe serta backend Vulkan. Bukti full-checkpoint sebelumnya mencakup integritas SQLite, parity hidden state/logits, dan parity token generasi deterministik.

Gerbang P6 yang masih tersisa mencakup parity intermediate setiap layer, fault injection fail-closed, cleanup lifecycle/cancellation, dan laporan performa yang dapat direproduksi. Selain itu, pemilihan otomatis Mesa software Vulkan oleh launcher normal ketika tidak ada hardware Vulkan fisik belum dibuktikan oleh workflow acceptance. Baca dokumen engineering sebelum menyatakan milestone selesai.

## Titik masuk

- [Workflow penerimaan P6](../../.github/workflows/p6-software-vulkan-acceptance.yml)
- [Runner full-checkpoint](../../scripts/acceptance/olmo3_full_checkpoint_software_vulkan.py)
- [Tes penerimaan P6](../../tests/test_p6_software_acceptance.py)
- [Tes default Vulkan](../../tests/test_vulkan_defaults.py)
- [Kontrak eksekusi P5/P6](../../docs/VULKAN-P5-P6-EXECUTION-CONTRACT.md)
