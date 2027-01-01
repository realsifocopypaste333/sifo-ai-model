# Integrasi Ollama dan Kompatibilitas OpenAI — Catatan Desain Legacy

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

> Dokumen sumber ini merupakan proposal integrasi dari tahap pengembangan sebelumnya dan memuat beberapa asumsi yang sudah berubah. Untuk perilaku aktual branch saat ini, utamakan [Arsitektur](ARCHITECTURE.md), [Kompatibilitas Ollama](OLLAMA-COMPATIBILITY.md), dan Wiki [API HTTP](../../wiki/id/07-API-HTTP-dan-Kompatibilitas-Klien.md).

## 1. Perbedaan penting

Modelfile Ollama adalah format pengemasan/konfigurasi model. Instruksi ADAPTER berarti adapter LoRA yang didukung, bukan executable arbitrer, skrip Python, backend inferensi kustom, atau plugin hook. Karena itu, contoh berikut bukan integrasi custom runner yang valid:

~~~text
FROM scratch
ADAPTER /absolute/path/to/olmo_sqlite_runner.py
~~~

Instruksi FROM, TEMPLATE, SYSTEM, dan PARAMETER mengonfigurasi model yang sudah dapat dimuat Ollama; instruksi tersebut tidak mendaftarkan backend baru. Wrapper yang membaca JSON Lines dari stdin juga tidak otomatis kompatibel dengan protokol runner internal Ollama.

Jangan patch, mengganti, atau mengganggu binary Ollama, layanan systemd, pustaka Vulkan, atau model store yang sudah terpasang pada komputer pengguna.

## 2. Batas integrasi layanan HTTP

Proposal lama merekomendasikan layanan inferensi SIFO terpisah. Branch saat ini telah mengembangkan layanan HTTP native SIFO dan subset kompatibilitas Ollama melalui sifo ollama-native-serve. Detail endpoint, batas kompatibilitas, dan status produksi harus mengikuti dokumen OLLAMA-COMPATIBILITY terbaru, bukan klaim di proposal lama.

Konsep dasarnya tetap: model store SQLite tetap milik SIFO; API klien adalah antarmuka protokol; daemon Ollama standar bukan runtime tensor SQLite SIFO; dan layanan lokal sebaiknya bind ke loopback secara default.

## 3. Modelfile tidak menciptakan backend

Jangan menambahkan executable Python ke Modelfile dengan menganggap Ollama akan menjalankannya. Jangan mengasumsikan protokol stdin JSON-lines buatan sendiri merupakan runner internal Ollama. Antarmuka publik HTTP Ollama dan protokol runner internal adalah dua lapisan berbeda.

## 4. Prinsip keselamatan

Jangan mengubah layanan, port, environment, konfigurasi Vulkan, direktori model, atau binary Ollama pengguna. Gunakan port SIFO terpisah. Validasi skema permintaan, batasi memori/konkurensi, tangani timeout/pembatalan, dan kirim error terstruktur yang tidak membocorkan path, rahasia, atau stack trace.

## 5. Status saat ini

SIFO memiliki layanan HTTP kompatibel Ollama eksperimental yang mengeksekusi model melalui runtime Vulkan wajib jika GPU fisik kompatibel tersedia; CPU hanya fallback perangkat keras ketika GPU tersebut tidak ada. Ini adalah kompatibilitas API klien, bukan custom backend yang dimuat oleh daemon Ollama. Dukungan setiap endpoint masih subset dan harus dinilai satu per satu. Parity checkpoint nyata, streaming token inkremental, pembatalan, endpoint embedding/manajemen model tambahan, serta tes CLI resmi end-to-end masih merupakan batas yang perlu diperiksa pada dokumen kompatibilitas terbaru.
