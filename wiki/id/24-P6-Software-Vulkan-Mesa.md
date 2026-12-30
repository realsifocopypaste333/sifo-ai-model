# P6-SOFTWARE: Kualifikasi Mesa Vulkan

Halaman ini melacak jalur kualifikasi Vulkan software untuk SIFO. Kontrak engineering lengkap, perintah reproduksi, gerbang penerimaan, dan celah implementasi saat ini ada di [dokumen engineering P6-SOFTWARE](../../docs/VULKAN-P6-SOFTWARE-QUALIFICATION.md).

## Kebijakan wajib

Utamakan GPU komputasi Vulkan fisik yang berfungsi. Jika tidak ada, wajib gunakan rendering Vulkan software Mesa (Lavapipe; keluaran perangkat dapat menampilkan nama llvmpipe). Backend tetap Vulkan. Jangan diam-diam mengganti ke OpenGL, komputasi model CPU, SwiftShader, atau backend non-Vulkan lain.

Hanya ketiadaan GPU Vulkan fisik yang berfungsi yang mengizinkan pemilihan adapter software. Kernel tidak didukung, memori rendah, kegagalan alokasi/dispatch, dan device loss harus fail-closed. CPU boleh menangani I/O SQLite, checksum, staging terbatas, tokenisasi/alur kontrol, dan pengujian referensi independen.

## Status saat ini

<badge color="success">PASS — P6-SOFTWARE</badge>

Kualifikasi full-checkpoint Mesa software Vulkan lulus pada source commit
`d0d33b5a231d31917df27c1c819a10f3a262ddef`, GitHub Actions run
[52750533197](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52750533197).

- Seluruh 16 layer transformer, hidden state akhir, logits, dan lima token
  generasi cocok dengan referensi CPU yang dipatok.
- Mesa Vulkan / llvmpipe berhasil dipilih; tidak ada klaim kualifikasi GPU fisik.
- Fault missing-kernel, allocation, dispatch, dan device-loss lulus tanpa
  fallback komputasi model CPU.
- Sesi berulang, cancellation, cleanup exception, dan pencatatan tensor
  resident lulus.
- Pengukuran prefill cold/warm, decode/sampling p50/p95, throughput, serta
  atribusi transfer/dispatch/queue-wait per token berhasil direkam.

Hasil benchmark hanya pengamatan software-driver: prefill cold/warm
36,17/35,76 detik, decode p50/p95 13,15/13,26 detik (4 sampel), sampling
p50/p95 2,44/2,47 detik (5 sampel), dan generasi lima token sekitar
0,04964 token/detik. Ini bukan kualifikasi akselerasi atau performa GPU fisik.
Pemeriksaan SIFO berikutnya juga lulus dengan 670 tes dan 2 dilewati.

## Titik masuk

- [Workflow penerimaan P6](../../.github/workflows/p6-software-vulkan-acceptance.yml)
- [Runner full-checkpoint](../../scripts/acceptance/olmo3_full_checkpoint_software_vulkan.py)
- [Tes penerimaan P6](../../tests/test_p6_software_acceptance.py)
- [Tes default Vulkan](../../tests/test_vulkan_defaults.py)
- [Kontrak eksekusi P5/P6](../../docs/VULKAN-P5-P6-EXECUTION-CONTRACT.md)
