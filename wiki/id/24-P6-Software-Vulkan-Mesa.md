# P6-SOFTWARE: Kualifikasi Mesa Vulkan

Halaman ini melacak jalur kualifikasi Vulkan software untuk SIFO. Kontrak engineering lengkap, perintah reproduksi, gerbang penerimaan, dan celah implementasi saat ini ada di [dokumen engineering P6-SOFTWARE](../../docs/VULKAN-P6-SOFTWARE-QUALIFICATION.md).

## Kebijakan wajib

Utamakan GPU komputasi Vulkan fisik yang berfungsi. Jika tidak ada, wajib gunakan rendering Vulkan software Mesa (Lavapipe; keluaran perangkat dapat menampilkan nama llvmpipe). Backend tetap Vulkan. Jangan diam-diam mengganti ke OpenGL, komputasi model CPU, SwiftShader, atau backend non-Vulkan lain.

Hanya ketiadaan GPU Vulkan fisik yang berfungsi yang mengizinkan pemilihan adapter software. Kernel tidak didukung, memori rendah, kegagalan alokasi/dispatch, dan device loss harus fail-closed. CPU boleh menangani I/O SQLite, checksum, staging terbatas, tokenisasi/alur kontrol, dan pengujian referensi independen.

## Status saat ini

**PARTIAL PASS — belum selesai.** Pengujian full-checkpoint sebelumnya mencakup integritas SQLite, parity hidden state/logits akhir, dan parity token generasi deterministik. Kode tindak lanjut kini menambahkan pengambilan parity intermediate seluruh layer, pemilihan adapter fisik lebih dahulu lalu Mesa, kebijakan Vulkan fail-closed, tes propagasi fault, serta pengukuran prefill cold/warm dan timing decode/sampling.

Runner full-checkpoint kini mencakup empat fault Vulkan yang diinjeksi dengan pelindung komputasi model CPU, pencatatan alokasi resident, sesi generasi berulang, cleanup exception/cancellation, parity seluruh layer, serta pengukuran performa prefill cold/warm, decode/sampling, dan atribusi transfer/dispatch/queue-wait per token. Gerbang tersebut sudah diimplementasikan tetapi belum diterima: workflow pada commit terbaru harus lulus dan artefaknya harus menunjukkan 16 layer cocok, empat fault injection lulus, pencatatan lifecycle stabil, serta jumlah sampel benchmark memadai. Jangan menyatakan P6 selesai sebelum bukti itu tersedia.

## Titik masuk

- [Workflow penerimaan P6](../../.github/workflows/p6-software-vulkan-acceptance.yml)
- [Runner full-checkpoint](../../scripts/acceptance/olmo3_full_checkpoint_software_vulkan.py)
- [Tes penerimaan P6](../../tests/test_p6_software_acceptance.py)
- [Tes default Vulkan](../../tests/test_vulkan_defaults.py)
- [Kontrak eksekusi P5/P6](../../docs/VULKAN-P5-P6-EXECUTION-CONTRACT.md)
