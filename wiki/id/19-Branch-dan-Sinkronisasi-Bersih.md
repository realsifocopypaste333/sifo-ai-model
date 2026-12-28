# Branch dan Sinkronisasi Bersih

Bab ini menjelaskan branch SIFO yang digunakan untuk pekerjaan integrasi saat ini, cara memverifikasi checkout laptop terhadap GitHub, dan cara memasang SIFO dari repositori lokal yang sudah ada.

## Menggunakan branch yang mana?

Branch default repositori adalah **master**. Branch staging integrasi yang dibahas di sini adalah **integration/master-into-idtech4-current**. Target setelah review adalah **idtech4-sifo-adaptation**. **master** tetap menjadi branch default.

Snapshot yang dicatat pada 29 Desember 2026:

- branch integrasi: integration/master-into-idtech4-current
- commit integrasi: lihat ref branch staging secara langsung
- commit master saat itu: cbf0bb5c799b0c32931e9fbbe27f4d040bfdcccc
- perbandingan saat itu: periksa perbandingan langsung pada PR #14; jumlah commit dapat berubah
- run CI: current Actions runs for the staging branch, run CI terbaru sedang berjalan

Nilai tersebut merupakan snapshot bertanggal. Lakukan fetch ulang sebelum mengandalkannya di kemudian hari.

## Apa arti MATCH?

Checkout lokal cocok jika empat kondisi berikut terpenuhi:

1. origin mengarah ke https://github.com/realsifocopypaste333/sifo-ai-model.git;
2. branch aktif adalah integration/master-into-idtech4-current;
3. HEAD lokal sama dengan SHA origin/integration/master-into-idtech4-current yang sudah di-fetch;
4. git status --porcelain kosong.

Ini membuktikan source yang dilacak Git pada commit tersebut tersinkronisasi dan working tree biasa bersih. Ini tidak membuktikan database model sudah terpasang, paket Python siap, Vulkan berfungsi, atau server lokal berjalan. File ignored seperti virtual environment, database model, cache, dan data lokal berada di luar perbandingan Git ini.

## Perbarui checkout yang sudah ada — jangan clone ulang

Masuk ke repositori yang sudah ada, bukan direktori induknya:

~~~bash
cd "$HOME/project/sifo-ai-model"
git rev-parse --show-toplevel
git remote get-url origin
git status --short --branch
~~~

Setelah memastikan remote benar dan menentukan cara mempertahankan perubahan lokal, fetch lalu fast-forward:

~~~bash
git fetch origin --prune
git switch integration/master-into-idtech4-current
git pull --ff-only origin integration/master-into-idtech4-current
~~~

Jika branch belum ada secara lokal:

~~~bash
git switch --track -c integration/master-into-idtech4-current origin/integration/master-into-idtech4-current
~~~

Periksa perbedaan commit:

~~~bash
git rev-list --left-right --count HEAD...origin/integration/master-into-idtech4-current
~~~

Angka pertama adalah commit yang hanya ada lokal; angka kedua adalah commit yang hanya ada di remote. Jika ada commit lokal saja, berhenti dan tinjau, jangan membuangnya.

## Verifikasi lokal secara tepat

Jalankan setelah fetch berhasil:

~~~bash
EXPECTED_BRANCH="integration/master-into-idtech4-current"
EXPECTED_REMOTE="https://github.com/realsifocopypaste333/sifo-ai-model.git"
BRANCH="$(git branch --show-current)"
REMOTE_URL="$(git remote get-url origin)"
LOCAL_SHA="$(git rev-parse HEAD)"
REMOTE_SHA="$(git rev-parse "refs/remotes/origin/$EXPECTED_BRANCH")"
CHANGES="$(git status --porcelain)"

if [ "$BRANCH" = "$EXPECTED_BRANCH" ] &&
   [ "$REMOTE_URL" = "$EXPECTED_REMOTE" ] &&
   [ "$LOCAL_SHA" = "$REMOTE_SHA" ] &&
   [ -z "$CHANGES" ]; then
  echo "MATCH"
else
  echo "NOT MATCH"
  git status --short --branch
  git rev-list --left-right --count "HEAD...origin/$EXPECTED_BRANCH"
  exit 1
fi
~~~

Bandingkan SHA lengkap 40 karakter. Short SHA hanyalah singkatan tampilan.

## Peringatan pembersihan destruktif

Jangan gunakan perintah berikut sebagai langkah update rutin:

~~~bash
git reset --hard origin/integration/master-into-idtech4-current
git clean -fd
git clean -fdx
~~~

reset --hard membuang perubahan lokal pada file yang dilacak. clean -fd menghapus file untracked non-ignored. clean -fdx juga menghapus file ignored, yang mungkin mencakup virtual environment, cache, konfigurasi, dan data lokal hasil generate.

Tinjau dengan git clean -nd dan git clean -ndx sebelum menghapus. Cadangkan data penting. Jangan menjalankan reset atau clean sebelum git rev-parse --show-toplevel memastikan root repositori yang benar.

## Instalasi dari branch yang sudah sinkron

Gunakan Linux berbasis Debian 64-bit dan Python 3.11 atau lebih baru. Pasang prasyarat jika diperlukan:

~~~bash
sudo apt update
sudo apt install -y git ca-certificates curl wget python3 python3-venv python3-pip python3-dev build-essential pkg-config
~~~

Jalankan sebagai pengguna biasa, jangan dengan sudo:

~~~bash
cd "$HOME/project/sifo-ai-model"
python3 --version
df -h "$HOME"
chmod +x install.sh
./install.sh
~~~

Installer membuat virtual environment privat di ~/.local/share/sifo/venv, memasang SIFO dan dependensi pilihan, mengunduh serta memverifikasi aset database model, membuat perintah di ~/.local/bin, lalu menjalankan layanan.

Source code dan biner model terpisah. Source code berasal dari commit integration/master-into-idtech4-current yang sedang di-checkout. Aset model diambil dari endpoint GitHub Release terbaru repositori, diperiksa ukuran dan SHA-256-nya, dirakit menjadi SQLite, lalu diverifikasi.

Pada snapshot 29 Desember 2026, rilis terbaru yang diperiksa adalah sifo-olmo3-linux-x86_64-56 dengan 49 bagian berukuran total sekitar 3,04 GiB. Installer memperkirakan sekitar 8,69 GiB ruang kerja kosong untuk instalasi baru. Nilainya dapat berubah; hasil preflight installer menjadi acuan.

Jika Vulkan tidak tersedia, instalasi biasanya diteruskan dengan fallback CPU kecuali SIFO_REQUIRE_VULKAN=1 disetel. Setelah instalasi, alamat web default adalah http://127.0.0.1:11435/.

Perintah berguna:

~~~bash
sifo-status
sifo-logs --lines 200
sifo-stop
sifo-start
~~~

Installer tidak membuat startup otomatis saat login atau boot.

## Checklist pemecahan masalah

- Direktori salah: cari .git yang sudah ada dan periksa origin.
- Branch salah: fetch lalu switch ke integration/master-into-idtech4-current.
- SHA berbeda: periksa angka ahead/behind sebelum memilih fast-forward atau pemulihan.
- Ada commit lokal: pertahankan dan tinjau; jangan dibuang membabi buta.
- Python terlalu lama: pasang Python 3.11+ dan paket venv.
- curl/wget hilang: pasang prasyarat Debian.
- Disk kurang: kosongkan ruang atau gunakan filesystem lebih besar; ikuti preflight installer.
- Vulkan tidak tersedia: gunakan CPU fallback kecuali Vulkan wajib.
- Port konflik: periksa proses sebelum memilih SIFO_PORT lain.
- Verifikasi model gagal: simpan error dan bagian unduhan untuk diagnosis.

## Panduan teknis lengkap

Untuk penjelasan status Git, pengamanan backup dan perubahan nama folder, batas release, cakupan CI, serta troubleshooting terperinci, baca [Branch Selection, Clean Synchronization, and Local Installation](../../docs/id/BRANCHING-AND-CLEAN-SYNC.md).
