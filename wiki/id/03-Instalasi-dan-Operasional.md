# Instalasi dan Operasional

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

Halaman ini mengumpulkan informasi untuk operator yang tidak perlu dimasukkan ke README pengantar.

## Lingkungan instalasi

Target terdokumentasi adalah Debian 12 (Bookworm), Debian 13 (Trixie), dan Debian Testing 64-bit. Python 3.11 atau lebih baru diperlukan. Installer mengharapkan akun pengguna biasa menjadi pemilik instalasi SIFO. Jika paket sistem belum tersedia, pasang secara eksplisit; jangan menjalankan installer SIFO sebagai root.

~~~bash
sudo apt update
sudo apt install -y \
  git ca-certificates curl wget \
  python3 python3-venv python3-pip python3-dev \
  build-essential pkg-config
python3 --version
~~~

Perintah versi harus menampilkan Python 3.11 atau lebih baru.

## Bagian rilis dan pemeriksaan ruang disk

Installer mengunduh basis data model SQLite siap pakai dari GitHub Releases. Jalur ini tidak mengunduh checkpoint model dari Hugging Face.

Rilis berisi bagian bernomor 64 MiB, misalnya olmo3-1b-stage4-instruct.sqlite3.part-0000. Jumlah aset dan ukuran akhir basis data dapat berubah. Installer membaca metadata rilis saat itu dan tidak mengandalkan total perkiraan tetap.

Sebelum memasang dependensi Python atau mengunduh model, installer membaca aset rilis dan ukuran byte, memeriksa penomoran bagian, mengukur ruang kosong filesystem yang memuat direktori data SIFO, lalu memperhitungkan unduhan tersisa, satu ruang kerja perakitan SQLite penuh, cadangan 2 GiB untuk Python/file sementara, dan margin keamanan 10% (minimal 512 MiB). Rincian kebutuhan ditampilkan. Proses berhenti sebelum memasang dependensi atau mengunduh model jika ruang tidak mencukupi.

Untuk unduhan baru tanpa bagian cache, perkiraan ruang kerja adalah:

2 × ukuran basis data SQLite + 2 GiB + nilai terbesar antara 10% × 2 × ukuran basis data dan 512 MiB.

Ini merupakan perkiraan ruang kerja saat instalasi, bukan kebutuhan penyimpanan permanen. Setelah integritas basis data diverifikasi, bagian unduhan sementara dihapus. Basis data hasil perakitan tetap berada di direktori data SIFO. Unduhan parsial yang valid dapat dilanjutkan; bagian yang gagal diverifikasi dipertahankan untuk diagnosis.

## Lokasi instalasi

Direktori data bawaan: ~/.local/share/sifo

Basis data model bawaan: ~/.local/share/sifo/models/olmo3-native.sqlite3

Basis data lampiran dibuat saat file pertama kali diunggah: ~/.local/share/sifo/attachments.sqlite3. Basis data ini terpisah dari basis data tensor model dan menyimpan file asli, metadata, serta teks hasil ekstraksi.

Shortcut perintah per pengguna ditempatkan di ~/.local/bin. Direktori tersebut mungkin perlu dimasukkan ke PATH. Gunakan keluaran installer dan status layanan sebagai sumber kebenaran lokasi aktual.

## Siklus hidup layanan

~~~bash
sifo-start
sifo-status
sifo-logs
sifo-logs --lines 200
sifo-stop
~~~

Port HTTP bawaan adalah 11435, alamat bind bawaan 127.0.0.1.

Contoh konfigurasi:

~~~bash
SIFO_BACKEND=auto SIFO_PORT=11436 sifo-start
SIFO_START_TIMEOUT=180 sifo-start
~~~

Pilihan backend:
- auto (default yang disarankan): wajib memilih Vulkan jika GPU fisik kompatibel tersedia; CPU hanya digunakan jika tidak ada GPU Vulkan kompatibel. Jika GPU terdeteksi tetapi inisialisasi, admission memori, atau operator Vulkan gagal, proses berhenti dengan error—tidak fallback ke CPU.
- cpu: mode kompatibilitas hardware saja; hanya diizinkan jika tidak ada GPU fisik kompatibel Vulkan. Jika GPU tersebut ada, pilihan ini harus ditolak.
- vulkan: mewajibkan Vulkan dan gagal jika adapter atau operator wajib tidak tersedia.

Waktu tunggu startup bawaan adalah 120 detik. Pertahankan layanan pada localhost kecuali Anda telah merancang akses jarak jauh yang aman.

## Tidak ada startup otomatis saat boot
## Variabel lingkungan runtime

Helper layanan terpasang membaca variabel berikut ketika menjalankan atau memeriksa SIFO:

| Variabel | Default | Arti |
|---|---|---|
| SIFO_HOST | 127.0.0.1 | Alamat bind HTTP |
| SIFO_PORT | 11435 | Port HTTP |
| SIFO_BACKEND | auto | auto (Vulkan wajib; CPU hanya tanpa GPU kompatibel), cpu (hanya tanpa GPU kompatibel), atau vulkan |
| SIFO_START_TIMEOUT | 120 | Integer positif, detik untuk menunggu kesiapan HTTP |
| SIFO_REQUIRE_VULKAN | 0 | Hanya preflight installer; isi 1 agar kegagalan pemeriksaan Vulkan perangkat keras menjadi fatal |

~~~bash
SIFO_BACKEND=cpu sifo-start
SIFO_PORT=11436 sifo-start
SIFO_REQUIRE_VULKAN=1 ./install.sh
~~~

Secara default layanan bind ke loopback. Jangan bind ke antarmuka yang dapat dijangkau dari luar tanpa rancangan autentikasi, firewall, TLS, atau reverse proxy terlindungi. Hentikan proses lama sebelum mengganti backend atau port. GPU fisik kompatibel Vulkan membuat Vulkan wajib; mode CPU harus ditolak pada sistem tersebut.

Preferensi browser dijelaskan di [Pengaturan dan Konfigurasi](20-Pengaturan-dan-Konfigurasi.md). Variabel ini mengatur startup layanan, bukan preferensi browser.


Installer menjalankan SIFO satu kali setelah instalasi berhasil. Installer tidak membuat atau mengaktifkan systemd unit, cron job, entri desktop autostart, login hook, atau tugas startup boot. Jalankan sifo-start saat ingin memulai layanan dan sifo-stop ketika selesai.

## Perilaku pencopotan

Perintah ./uninstall.sh menghapus virtual environment, shortcut, log, dan status runtime, tetapi mempertahankan basis data model SQLite serta basis data lampiran, termasuk file asli dan teks hasil ekstraksi.

Perintah ./uninstall.sh --purge bersifat destruktif: opsi ini menghapus basis data model, basis data lampiran, file yang diunggah, dan seluruh data SIFO lainnya. Konfirmasi eksplisit diperlukan. Opsi tersebut tidak menghapus Ollama, mengubah driver Vulkan sistem, atau menghapus file yang tidak terkait.

## Direktori data

Installer paket dan helper layanan terpasang saat ini menggunakan:

~~~text
~/.local/share/sifo
~~~

Python CLI mengambil default direktori data dari SIFO_HOME, tetapi helper sifo-start terpasang meneruskan direktori default installer secara eksplisit. Karena itu, export SIFO_HOME dengan nilai berbeda saja tidak memindahkan layanan paket yang sudah terpasang atau basis data modelnya. Jangan memindahkan direktori secara manual tanpa menyelaraskan launcher, path basis data model, path PID/log, dan izin.

Beberapa perintah CLI menerima path basis data eksplisit. Periksa help perintah sebelum memakai path khusus dan jaga agar path layanan serta basis data tetap konsisten.

Untuk batas sistem dan kepemilikan data model, lihat [Penyimpanan Model dan Paket](04-Penyimpanan-Model-dan-Paket.md) serta [Keamanan dan Privasi](08-Keamanan-dan-Privasi.md).
