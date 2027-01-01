# Runner Chat OLMo 3 Asli — Tes Vulkan Software

Halaman ini mendokumentasikan runner GitHub Actions yang dapat direproduksi untuk menguji jawaban OLMo 3 melalui runtime native SIFO. Runner ini menjadi acuan implementasi konfigurasi runner sekaligus tes integrasi; ini bukan tes graph tiruan atau sekadar smoke test shader.

## Cakupan

Workflow berada di [`.github/workflows/real-vulkan-chat.yml`](../../.github/workflows/real-vulkan-chat.yml) dan berjalan di Ubuntu 24.04. Langkahnya:

1. Checkout branch `sifo-ai-native-004`.
2. Memasang driver Vulkan software Mesa dan alat Vulkan.
3. Memasang SIFO beserta ekstra import, inference, dan Vulkan.
4. Mengunduh checkpoint OLMo 3 1B Stage 4 Instruct yang dipatok pada revisi immutable, lalu mengimpor dan memverifikasinya di database SQLite baru.
5. Mengirim prompt `What is GNU/Linux OS? Answer clearly and briefly.` ke `model-generate-olmo3` dengan backend Vulkan yang dipilih secara eksplisit.
6. Mengunggah log jawaban dan profil runtime sebagai artefak workflow `sifo-real-vulkan-chat`.

Runner menetapkan `WGPU_BACKEND_TYPE=Vulkan`, `SIFO_VULKAN_ALLOW_SOFTWARE=1`, dan `SIFO_REQUIRE_VULKAN=1`. Vulkan software disediakan oleh Mesa (Lavapipe/llvmpipe). Ini adalah tes Vulkan software, bukan klaim performa GPU fisik. Fallback CPU untuk operasi aritmetika model tidak diizinkan.

## Menjalankan tes

- Buka [workflow real Vulkan chat](https://github.com/realsifocopypaste333/sifo-ai-model/actions/workflows/real-vulkan-chat.yml).
- Pilih **Run workflow** dan branch `sifo-ai-native-004`, atau push commit ke branch tersebut untuk memicu workflow.
- Buka eksekusi dan periksa setiap langkah. Langkah terpenting adalah **Download and import pinned OLMo 3 weights into SQLite** dan **Run a real model chat prompt through Vulkan**.
- Unduh artefak `sifo-real-vulkan-chat` untuk memeriksa jawaban mentah dan profil runtime.

Perintah inferensi yang setara setelah setup model berhasil:

```bash
python -m sifo.cli model-generate-olmo3 \
  --db /tmp/sifo-home/models/olmo3-native.sqlite3 \
  --prompt "What is GNU/Linux OS? Answer clearly and briefly." \
  --max-tokens 32 \
  --context-tokens 256 \
  --tensor-cache-mib 8 \
  --backend vulkan \
  --profile-json /tmp/sifo-vulkan-chat-profile.json
```

## Kriteria lulus

Workflow baru dapat dinyatakan lulus jika unduh, impor, verifikasi model, dan langkah generasi sungguhan semuanya selesai. Perintah generasi juga memeriksa agar penghitung dispatch operator Vulkan wajib bernilai lebih dari nol. Tes dispatch shader saja, fixture graph sintetis, atau instalasi paket yang berhasil bukan bukti bahwa model sungguhan telah menjawab.

Periksa log artefak untuk teks jawaban persis dan profil untuk durasi total generasi, adapter/kapabilitas terpilih, penghitung Vulkan, serta statistik cache model. Runner saat ini mencatat durasi total generasi; **belum mengukur waktu hingga karakter/token pertama secara terpisah dan belum melaporkan jumlah karakter khusus**. Jangan mengklaim metrik tersebut sebelum instrumentasi ditambahkan.

## Status eksekusi saat ini

Runner ditambahkan ke branch `sifo-ai-native-004` melalui commit `c896c3920b562986f2350b894e8b1dad2a38cf82`. GitHub Actions run [52765622323](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52765622323) terpantau berhasil melewati setup Mesa dan instalasi dependensi, lalu masuk ke tahap unduh/impor checkpoint yang dipatok. Hasil inferensi akhirnya tetap harus diperiksa di Actions sebelum tes ini dinyatakan lulus.

Artefak workflow disimpan selama tujuh hari. Runner menggunakan database sementara yang baru dan tidak mengubah penyimpanan model lokal pengembang atau menjalankan/mengubah daemon Ollama.

## Referensi terkait

- [Kualifikasi Vulkan software](24-P6-Software-Vulkan-Mesa.md)
- [Inferensi Vulkan GPU-resident](23-Inferensi-Vulkan-GPU-Resident.md)
- [Implementasi inferensi native](../../docs/id/OLMO-INFERENCE.md)
- [Spesifikasi shader Vulkan](../../docs/id/VULKAN-SHADER-SPEC.md)
