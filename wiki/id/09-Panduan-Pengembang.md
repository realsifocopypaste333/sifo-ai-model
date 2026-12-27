# Panduan Pengembang

Untuk panduan rekayasa menyeluruh—dari checkout bersih dan lingkungan pengembangan hingga penyimpanan model SQLite, impor OLMo 3, inferensi native, orkestrasi, lampiran chat, CI, dan pemaketan rilis—lihat [Membangun SIFO dari Nol](17-Membangun-SIFO-dari-Nol.md).

## Bekerja pada branch yang didokumentasikan

Petunjuk pengembangan dalam Wiki ini merujuk pada branch sifo-native-ai-002.

~~~bash
git clone --branch sifo-native-ai-002 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
~~~

Jangan commit basis data model hasil generasi, bobot model, cache, sesi privat, rahasia, atau virtual environment.

## Lingkungan pengembangan

Gunakan Python 3.11 atau lebih baru. Buat lingkungan terisolasi dan pasang extra pengembangan:

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
~~~

## Kelompok dependensi opsional

Proyek tidak memasukkan dependensi berat dan khusus fitur ke instalasi dasar. Extra pada pyproject.toml saat ini mencakup:

| Extra | Tujuan |
|---|---|
| import | Safetensors, NumPy, Zstandard, tokenizers, dan alat unduh Hugging Face untuk impor checkpoint. |
| inference | Dukungan inferensi native seperti NumPy, tokenizers, Zstandard, dan rendering template Jinja. |
| reference | Alat referensi opsional PyTorch/Transformers untuk parity dan validasi. |
| server | Dependensi server FastAPI dan Uvicorn. |
| vulkan | Backend Python wgpu dan dependensi runtime terkait. |
| websearch | DDGS, yt-dlp, integrasi Deno, requests, dan py7zr untuk pencarian web/media langsung. |
| dev | pytest dan Ruff. |
| training | Dependensi eksperimen PyTorch, Transformers, dan PEFT yang opsional. |

Pasang hanya extra yang diperlukan. Installer pengguna akhir mengelola lingkungan privat sendiri dan memasang fitur sesuai jalur instalasinya.

Contoh memasang dependensi pencarian dan inferensi:

~~~bash
python -m pip install -e '.[import,inference,server,vulkan,websearch,dev]'
~~~

## Pemeriksaan kualitas

~~~bash
ruff check .
pytest -q
~~~

Untuk lingkungan perbandingan referensi:

~~~bash
python -m pip install -e '.[dev,reference]'
pytest -q
~~~

Pengujian perangkat keras Vulkan memerlukan loader, driver, dan adapter Vulkan yang didukung. Pengujian yang dilewati karena perangkat keras tidak tersedia bukan bukti bahwa jalur tersebut lulus.

## Penerimaan model native

Repositori menyediakan alur penerimaan full-checkpoint untuk model OLMo 3 terpilih. Baca definisi workflow di direktori .github/workflows sebelum mengubah impor model, pemetaan tensor, eksekusi runtime, atau fixture model.

Jika perubahan memengaruhi inferensi, verifikasi pengujian unit/sintetis untuk operator atau kontrak API yang terdampak serta jalur penerimaan checkpoint nyata yang relevan jika tersedia. Uji generasi singkat yang berhasil tidak membuktikan kualitas respons produksi, throughput, kualifikasi memori rendah, atau dukungan semua konfigurasi model.

## Alur dokumentasi

Ketika fitur yang terlihat pengguna berubah:
1. Perbarui halaman Wiki yang relevan.
2. Pertahankan README utama agar berfokus pada produk dan langkah pertama.
3. Nyatakan apakah kemampuan sudah diterapkan, eksperimental, atau masih berupa usulan.
4. Sertakan perintah yang dapat direproduksi dan kondisi kegagalan nyata.
5. Jangan mengubah dokumen rancangan lama sehingga seolah-olah riwayat desain berubah tanpa memperbarui statusnya.

Catatan rekayasa sumber tetap berada di docs/. Wiki adalah lapisan penjelasan yang mudah dinavigasi; dokumen sumber menyediakan kontrak implementasi tambahan.
