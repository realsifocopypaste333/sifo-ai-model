# Mulai Menggunakan SIFO

Panduan ini menjelaskan instalasi lokal pertama SIFO pada desktop Linux yang didukung.

## Lingkungan awal yang didukung

Installer saat ini menargetkan Linux berbasis Debian 64-bit (Debian 12, Debian 13, atau Debian Testing), Python 3.11 atau lebih baru, Git, curl, wget, koneksi internet untuk repositori dan rilis, serta ruang disk yang cukup untuk basis data model SQLite, bagian unduhan sementara, perakitan basis data, dan instalasi Python.

Belum ada spesifikasi minimum RAM atau VRAM universal yang diverifikasi untuk semua perangkat. Pemeriksaan installer berfokus pada ruang disk dan bukan jaminan performa perangkat keras.

## Instalasi

~~~bash
git clone --branch sifo-native-ai-002 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
./install.sh
~~~

Jalankan installer sebagai pengguna desktop biasa. Jangan menjalankannya dengan sudo.

Installer memeriksa aset rilis yang dipilih dan ruang kosong pada filesystem yang memuat direktori data SIFO sebelum memasang paket Python atau mengunduh bagian model. Jika ruang tidak cukup, proses berhenti dan melaporkan kekurangannya.

Installer membuat lingkungan Python privat milik SIFO, mengunduh dan memverifikasi bagian basis data model, merakit basis data SQLite, lalu menjalankan pemeriksaan integritas model. Jika unduhan terputus, jalankan kembali installer; bagian unduhan yang masih valid dapat dilanjutkan. Basis data model yang sudah ada tidak otomatis ditimpa.

## Membuka SIFO

Setelah verifikasi berhasil, installer menjalankan SIFO dan meminta browser bawaan desktop membuka **http://127.0.0.1:11435/**. Jika tidak tersedia desktop grafis, installer mencetak URL. Buka URL tersebut secara manual melalui browser di komputer yang sama.

## Perintah sehari-hari

~~~bash
sifo-start
sifo-status
sifo-logs
sifo-stop
~~~

- sifo-start menjalankan layanan lokal dan menunggu hingga antarmuka web merespons.
- sifo-status melaporkan proses, basis data model, dan kesiapan HTTP.
- sifo-logs mengikuti log layanan; tekan Ctrl+C untuk keluar.
- sifo-stop menghentikan proses SIFO yang tercatat dalam berkas PID.

Installer menjalankan SIFO satu kali setelah instalasi. Installer tidak mengatur startup otomatis saat login atau boot sistem.

## Apa yang perlu diharapkan?

Inferensi AI lokal dilayani oleh proses SIFO di komputer Anda. Pencarian web dan media menggunakan layanan internet eksternal sehingga mungkin tidak berfungsi ketika offline. Hasil pencarian langsung ditampilkan sebagai entri terpisah; hasil tersebut tidak diam-diam dimasukkan ke prompt model. Periksa hasil pencarian pada sumber aslinya sebelum mengandalkannya.

## Menghapus instalasi

Dari direktori repositori:

~~~bash
./uninstall.sh
~~~

Pencopotan standar menghapus virtual environment, shortcut, log, dan status runtime, tetapi mempertahankan basis data model SQLite.

Opsi destruktif juga menghapus data model:

~~~bash
./uninstall.sh --purge
~~~

Gunakan opsi purge hanya jika memang ingin menghapus direktori data SIFO beserta basis data modelnya. Baca [Instalasi dan Operasional](03-Instalasi-dan-Operasional.md) sebelum melakukannya.

## Langkah berikutnya

- Pelajari [cara kerja arsitektur](05-Inferensi-dan-Arsitektur.md).
- Baca [keamanan dan privasi](08-Keamanan-dan-Privasi.md).
- Lihat [Pemecahan Masalah](11-Pemecahan-Masalah.md) jika instalasi atau startup gagal.
