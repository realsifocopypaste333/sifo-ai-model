# Branch, Sinkronisasi Bersih, dan Instalasi Lokal SIFO

Panduan ini menjelaskan branch untuk pekerjaan integrasi SIFO saat ini, cara membuktikan checkout laptop cocok dengan GitHub, dan cara memasang SIFO dari checkout lokal yang sudah ada.

## 1. Repositori dan snapshot verifikasi bertanggal

Repositori: https://github.com/realsifocopypaste333/sifo-ai-model  
Nama remote: **origin**  
URL remote: https://github.com/realsifocopypaste333/sifo-ai-model.git  
Branch staging integrasi: **integration/master-into-idtech4-current**  
Branch tujuan IDTech4: **idtech4-sifo-adaptation**

GitHub menetapkan **master** sebagai branch default repositori. Integrasi saat ini ditinjau di **integration/master-into-idtech4-current** dan ditujukan ke **idtech4-sifo-adaptation** setelah CI dan review. **master** tetap menjadi branch default.

Snapshot yang diverifikasi pada **29 Desember 2026**:

| Item | Nilai |
|---|---|
| Branch default | master |
| Branch staging integrasi | integration/master-into-idtech4-current |\n| Branch tujuan IDTech4 | idtech4-sifo-adaptation |
| Commit branch integrasi | Lihat ref branch staging secara langsung. |
| Commit master pada snapshot tersebut | cbf0bb5c799b0c32931e9fbbe27f4d040bfdcccc |
| Perbandingan branch saat itu | periksa perbandingan langsung pada PR #14; jumlah commit dapat berubah |
| Run CI yang dicatat | current Actions runs for the staging branch |
| Hasil CI yang dicatat | Job python dan olmo3-reference-parity berhasil |

Ini merupakan catatan bertanggal, bukan janji bahwa branch tidak akan berubah. Selalu fetch sebelum menyatakan checkout lokal masih terbaru.

- [Branch integrasi](https://github.com/realsifocopypaste333/sifo-ai-model/tree/integration/master-into-idtech4-current)
- [Commit yang dicatat](https://github.com/realsifocopypaste333/sifo-ai-model/tree/integration/master-into-idtech4-current)
- [Run CI yang dicatat](https://github.com/realsifocopypaste333/sifo-ai-model/actions?query=branch%3Aintegration%2Fmaster-into-idtech4-current)

## 2. Perbedaan master dan integration/master-into-idtech4-current

Branch adalah referensi Git yang dapat bergerak ke commit baru.

- **master** adalah branch default yang ditampilkan GitHub secara otomatis.
- **integration/master-into-idtech4-current** adalah branch integrasi yang dipakai panduan ini.
- **origin/integration/master-into-idtech4-current** adalah remote-tracking reference lokal yang diperbarui melalui fetch.
- **HEAD** menunjukkan commit yang sedang aktif di checkout lokal.

Berpindah ke integration/master-into-idtech4-current tidak menggabungkannya ke master. Fetch tidak mengubah master. Reset branch lokal yang dipilih ke origin/integration/master-into-idtech4-current hanya memindahkan branch lokal itu; perintah tersebut tidak memindahkan branch di GitHub dan tidak mengubah master.

Jangan menggabungkan integrasi ini ke master. Target merge yang benar adalah idtech4-sifo-adaptation melalui PR yang ditinjau.

## 3. Bukti bahwa checkout lokal berstatus MATCH

Gunakan empat kondisi berikut:

1. **Identitas repositori:** origin menunjuk ke repositori GitHub yang benar.
2. **Identitas branch:** branch lokal aktif adalah integration/master-into-idtech4-current.
3. **Identitas commit:** HEAD lokal sama dengan SHA origin/integration/master-into-idtech4-current yang sudah di-fetch.
4. **Status working tree:** git status tidak melaporkan perubahan staged, unstaged, atau file untracked yang tidak diabaikan Git.

Lakukan fetch dahulu, baru membandingkan. Tanpa fetch, origin/integration/master-into-idtech4-current mungkin masih snapshot lama di komputer.

Commit yang cocok dan working tree bersih membuktikan source yang dilacak Git pada commit itu sudah sama. Pemeriksaan ini tidak membandingkan file ignored, virtual environment Python, database model, cache, konfigurasi lokal, atau data khusus komputer. Semua itu berada di luar pelacakan Git biasa.

## 4. Temukan checkout yang sudah ada — jangan clone ulang

Jika proyek sudah pernah di-clone, perbarui checkout tersebut, bukan membuat salinan kedua.

Cari repositori Git di bawah folder proyek:

~~~bash
find "$HOME/project" -maxdepth 5 -type d -name .git -print 2>/dev/null
~~~

Periksa setiap kandidat:

~~~bash
git -C /path/to/candidate rev-parse --show-toplevel
git -C /path/to/candidate remote -v
git -C /path/to/candidate status --short --branch
git -C /path/to/candidate log -1 --oneline
~~~

Pilih kandidat yang origin-nya persis:

~~~text
https://github.com/realsifocopypaste333/sifo-ai-model.git
~~~

Jangan memilih direktori hanya karena namanya mengandung kata "sifo". Satu komputer dapat memiliki proyek SIFO lain, demo, backup, atau repositori bersarang.

Jika operasi sebelumnya mengubah nama checkout menjadi folder bergaya backup, pertahankan folder tersebut sampai URL remote, branch, commit, dan statusnya diperiksa. Ubah nama hanya jika direktori tujuan belum ada. Jangan menimpa checkout lain atau menghapus backup hanya agar nama folder terlihat rapi.

Contoh perubahan nama dengan pemeriksaan (ubah SOURCE sesuai path yang ditemukan):

~~~bash
SOURCE="$HOME/project/sifo-ai-model.backup"
DEST="$HOME/project/sifo-ai-model"

test -d "$SOURCE/.git" || { echo "Sumber bukan repositori Git yang diharapkan."; exit 1; }
test ! -e "$DEST" || { echo "Tujuan sudah ada; periksa kedua direktori."; exit 1; }
mv -- "$SOURCE" "$DEST"
~~~

## 5. Alur pembaruan aman untuk checkout yang sudah ada

Masuk ke repositori yang sudah ada. Jangan menjalankan perintah Git dari direktori induknya:

~~~bash
cd "$HOME/project/sifo-ai-model"
git rev-parse --show-toplevel
git remote get-url origin
git branch --show-current
git status --short --branch
~~~

Pastikan URL origin benar. Jika ada perubahan lokal, putuskan apakah perubahan tersebut akan di-commit atau dicadangkan sebelum berpindah branch. Jangan membuangnya otomatis.

Ambil referensi remote terbaru:

~~~bash
git fetch origin --prune
~~~

Pindah ke branch integrasi:

~~~bash
git switch integration/master-into-idtech4-current
~~~

Jika branch belum ada secara lokal tetapi tersedia di remote:

~~~bash
git switch --track -c integration/master-into-idtech4-current origin/integration/master-into-idtech4-current
~~~

Atur upstream jika diperlukan:

~~~bash
git branch --set-upstream-to=origin/integration/master-into-idtech4-current integration/master-into-idtech4-current
~~~

Periksa perbedaan commit:

~~~bash
git rev-list --left-right --count HEAD...origin/integration/master-into-idtech4-current
~~~

Angka pertama adalah commit yang hanya ada lokal; angka kedua adalah commit yang hanya ada di remote. Pembaruan fast-forward normal seharusnya memiliki nol commit lokal saja. Jika working tree bersih dan branch lokal hanya tertinggal, perbarui tanpa membuat merge commit:

~~~bash
git pull --ff-only origin integration/master-into-idtech4-current
~~~

Jika terdapat commit lokal saja, hentikan dan tinjau commit tersebut. Jangan reset atau force-push hanya untuk membuat angka menjadi nol.

## 6. Verifikasi MATCH secara tepat

Jalankan setelah fetch berhasil:

~~~bash
cd "$HOME/project/sifo-ai-model"

EXPECTED_BRANCH="integration/master-into-idtech4-current"
EXPECTED_REMOTE="https://github.com/realsifocopypaste333/sifo-ai-model.git"
BRANCH="$(git branch --show-current)"
REMOTE_URL="$(git remote get-url origin)"
LOCAL_SHA="$(git rev-parse HEAD)"
REMOTE_SHA="$(git rev-parse "refs/remotes/origin/$EXPECTED_BRANCH")"
CHANGES="$(git status --porcelain)"

printf 'Branch:      %s\n' "$BRANCH"
printf 'Remote:      %s\n' "$REMOTE_URL"
printf 'Local HEAD:  %s\n' "$LOCAL_SHA"
printf 'Remote HEAD: %s\n' "$REMOTE_SHA"

if [ "$BRANCH" = "$EXPECTED_BRANCH" ] &&
   [ "$REMOTE_URL" = "$EXPECTED_REMOTE" ] &&
   [ "$LOCAL_SHA" = "$REMOTE_SHA" ] &&
   [ -z "$CHANGES" ]; then
  echo "MATCH: checkout lokal sama dengan branch remote yang sudah di-fetch dan bersih."
else
  echo "NOT MATCH: periksa repositori, branch, perbedaan commit, dan working tree."
  git status --short --branch
  git rev-list --left-right --count "HEAD...origin/$EXPECTED_BRANCH"
  exit 1
fi
~~~

Bandingkan SHA lengkap sepanjang 40 karakter, bukan hanya tujuh karakter awal.

## 7. Apa yang dibuktikan dan tidak dibuktikan oleh MATCH

MATCH membuktikan sinkronisasi source control terhadap remote-tracking branch yang baru di-fetch dari GitHub dan working tree biasa yang bersih.

MATCH tidak membuktikan bahwa SIFO sudah terinstal, paket Python berfungsi, database model tersedia dan lulus verifikasi integritas, Vulkan tersedia, server lokal berjalan, atau komputer memiliki sumber daya cukup.

Untuk melihat file ignored:

~~~bash
git status --short --ignored
~~~

Jangan hapus data ignored secara otomatis. Virtual environment, database model, log, cache, dan konfigurasi lokal sering kali memang sengaja tidak dilacak Git.

## 8. Perintah destruktif — gunakan hanya setelah ditinjau

Perintah berikut bukan langkah update rutin:

~~~bash
git reset --hard origin/integration/master-into-idtech4-current
git clean -fd
git clean -fdx
~~~

- **reset --hard** membuang perubahan staged dan unstaged pada file yang dilacak serta memindahkan branch lokal yang sedang aktif.
- **clean -fd** menghapus file dan direktori untracked yang tidak diabaikan Git.
- **clean -fdx** juga menghapus file ignored, termasuk kemungkinan virtual environment, cache, konfigurasi, aset hasil generate, dan data lokal.

Pratinjau penghapusan file untracked biasa dengan:

~~~bash
git clean -nd
~~~

Pratinjau penghapusan termasuk file ignored dengan:

~~~bash
git clean -ndx
~~~

Cadangkan data lokal penting ke luar repositori terlebih dahulu. Stash dengan opsi -u mencakup file untracked tetapi tidak mencakup file ignored. Stash bukan pengganti backup database atau data penting yang terverifikasi.

Jangan menjalankan reset atau clean sebelum git rev-parse --show-toplevel memastikan root repositori SIFO yang benar.

## 9. Instal SIFO dari checkout yang sudah tersinkron

Installer harus dijalankan dari root repositori, yaitu direktori yang berisi install.sh, pyproject.toml, dan src/sifo.

Periksa branch, Python, dan disk:

~~~bash
cd "$HOME/project/sifo-ai-model"
git branch --show-current
git rev-parse HEAD
python3 --version
df -h "$HOME"
~~~

Target yang didokumentasikan adalah Linux berbasis Debian 64-bit dengan Python 3.11 atau lebih baru. Pasang prasyarat di Debian/Ubuntu bila diperlukan:

~~~bash
sudo apt update
sudo apt install -y \
  git ca-certificates curl wget \
  python3 python3-venv python3-pip python3-dev \
  build-essential pkg-config
~~~

Jalankan installer sebagai pengguna biasa, jangan dengan sudo:

~~~bash
chmod +x install.sh
./install.sh
~~~

File root install.sh meneruskan eksekusi ke packaging/install.sh. Installer memeriksa agar tidak berjalan sebagai root, memeriksa Python dan alat unduh, memeriksa ruang disk, membuat virtual environment privat, memasang SIFO dan dependensi opsional yang dipilih, mengunduh serta memverifikasi aset model, membuat shortcut untuk pengguna, lalu menjalankan SIFO.

### Branch source dan rilis model adalah dua hal berbeda

Source code berasal dari commit integration/master-into-idtech4-current yang sedang di-checkout. Database model tidak disimpan di Git: installer membaca metadata GitHub Release terbaru repositori dan mengunduh bagian SQLite model dari rilis tersebut.

Pada snapshot 29 Desember 2026, rilis terbaru yang diperiksa adalah **sifo-olmo3-linux-x86_64-56**. Rilis tersebut memiliki 49 bagian SQLite OLMo bernomor dengan total sekitar 3,04 GiB. Untuk instalasi baru dengan aset itu, installer memperkirakan sekitar 8,69 GiB ruang kerja kosong. Angka ini adalah pengamatan bertanggal, bukan persyaratan tetap. Installer menghitung kebutuhan dari rilis yang benar-benar ditemukan; hasil preflight installer adalah acuan.

Untuk setiap bagian model, installer memeriksa urutan, ukuran file, dan digest SHA-256 yang dipublikasikan. Setelah itu database dirakit melalui file sementara dan diverifikasi. Git MATCH tidak berarti unduhan atau verifikasi model sudah terjadi.

Database model yang sudah ada dan valid akan dipertahankan. Unduhan terputus dapat dilanjutkan. Jika verifikasi gagal, bagian unduhan dipertahankan untuk diagnosis.

### Lingkungan Python dan Vulkan

Lingkungan terisolasi dibuat di:

~~~text
~/.local/share/sifo/venv
~~~

Database model default:

~~~text
~/.local/share/sifo/models/olmo3-native.sqlite3
~~~

Installer memasang extras import, inference, Vulkan, web-search, dan attachment. Paket SIFO lokal juga dipasang ulang agar installer yang dijalankan setelah pembaruan source menyegarkan kode terpasang.

Installer melakukan probe adapter Vulkan. Jika tidak tersedia dan SIFO_REQUIRE_VULKAN tidak disetel ke 1, instalasi dapat dilanjutkan dengan fallback CPU. Vulkan bukan syarat instalasi CPU.

### Layanan dan perintah

Setelah verifikasi model, installer menjalankan SIFO dan meminta browser desktop membuka:

~~~text
http://127.0.0.1:11435/
~~~

Shortcut pengguna dipasang di:

~~~text
~/.local/bin
~~~

~~~bash
sifo-start
sifo-status
sifo-logs
sifo-stop
~~~

Jika perintah tidak ditemukan, tambahkan direktori itu ke PATH:

~~~bash
export PATH="$HOME/.local/bin:$PATH"
~~~

Installer menjalankan SIFO satu kali. Installer tidak membuat systemd unit, login autostart, cron job, atau layanan boot. Pada sistem headless, URL ditampilkan tanpa membuka browser.

Pertahankan layanan pada localhost kecuali lapisan akses jarak jauh terautentikasi sudah dirancang dan dipasang secara terpisah.

## 10. Verifikasi instalasi

Setelah instalasi:

~~~bash
sifo-status
sifo-logs --lines 200
~~~

Buka http://127.0.0.1:11435/ di browser dan periksa:

1. verifikasi integritas model berhasil;
2. proses SIFO berjalan;
3. endpoint HTTP merespons pada host dan port yang dikonfigurasi;
4. browser memuat antarmuka SIFO;
5. prompt sederhana menghasilkan jawaban;
6. log tidak berisi exception startup yang terus berulang.

Jika installer berhenti sebelum layanan dijalankan, instalasi belum selesai meskipun Git melaporkan MATCH.

## 11. Pemecahan masalah

| Gejala | Kemungkinan penyebab | Langkah aman berikutnya |
|---|---|---|
| Direktori tidak ditemukan | Checkout berada di lokasi lain atau bernama backup | Cari direktori .git dan periksa origin masing-masing kandidat. |
| fatal: not a git repository | Perintah dijalankan dari folder induk atau direktori lain | Masuk ke repositori dan periksa git rev-parse --show-toplevel. |
| Branch salah | Checkout lokal berada di master atau branch lain | Fetch dan switch ke integration/master-into-idtech4-current; jangan merge. |
| SHA lokal dan remote berbeda | Checkout tertinggal, lebih maju, atau divergen | Periksa rev-list --left-right --count terlebih dahulu. |
| pull --ff-only menolak | Branch lokal memiliki commit sendiri atau divergen | Hentikan dan tinjau commit lokal. |
| Python terlalu lama | Versi Python di bawah 3.11 | Pasang Python yang didukung dan paket venv. |
| curl/wget hilang | Alat unduh tidak tersedia | Pasang prasyarat Debian. |
| Disk tidak cukup | Ruang unduh dan perakitan tidak mencukupi | Kosongkan ruang atau gunakan filesystem lebih besar; ikuti preflight installer. |
| Probe Vulkan gagal | Driver, loader, atau adapter tidak tersedia | Gunakan CPU fallback kecuali Vulkan wajib. |
| Port sudah dipakai | Proses lain memakai port yang dikonfigurasi | Periksa proses sebelum memilih SIFO_PORT lain. |
| Verifikasi model gagal | Unduhan atau database tidak lengkap/rusak | Pertahankan log dan bagian unduhan untuk diagnosis. |
| sifo-start tidak ditemukan | ~/.local/bin belum ada di PATH | Tambahkan ke PATH atau panggil dengan path lengkap. |

Saat meminta bantuan, sertakan versi OS, versi Python, perintah persis, branch, SHA commit, dan baris error terkait. Hapus password, token akses, private key, serta data pribadi.

## 12. Cakupan CI

Workflow SIFO checks berjalan untuk integration/master-into-idtech4-current dan idtech4-sifo-adaptation.

Hasil CI terikat pada commit tertentu. Periksa workflow SIFO checks dan IDTech4 maximum native build untuk HEAD terkini sebelum mengandalkannya.

- **python:** pemeriksaan sintaks shell, smoke test preflight keamanan installer, kompilasi Python, sinkronisasi dokumentasi, lint, test knowledge memory, dan seluruh test suite;
- **olmo3-reference-parity:** perbandingan graf CPU native dengan referensi Transformers OLMo 3.

Jumlah tes dari run historis bukan bukti untuk HEAD terkini; gunakan hasil pemeriksaan selesai terbaru yang terikat pada HEAD tersebut. CI memvalidasi pemeriksaan otomatis di runner CI; CI tidak memasang SIFO di setiap laptop, memeriksa disk atau GPU laptop, atau membuktikan server lokal berjalan. Periksa workflow terbaru untuk commit yang sedang di-fetch.

## 13. Alur kerja harian yang disarankan

Untuk checkout yang sudah ada:

~~~bash
cd "$HOME/project/sifo-ai-model"
git status --short --branch
git fetch origin --prune
git switch integration/master-into-idtech4-current
git pull --ff-only origin integration/master-into-idtech4-current
git status --short --branch
~~~

Jika source berubah dan lingkungan terpasang perlu diperbarui:

~~~bash
./install.sh
sifo-status
sifo-logs --lines 100
~~~

Jangan clone ulang checkout yang sudah ada, jangan reset branch hanya supaya terlihat terbaru, dan jangan menjalankan cleanup destruktif tanpa meninjau apa yang akan dihapus.

## 14. Aturan operasional

Selama review gunakan **integration/master-into-idtech4-current**. Setelah PR #14 digabung, gunakan **idtech4-sifo-adaptation** dan verifikasi SHA HEAD lengkap sebelum build. Pisahkan **master** kecuali proses merge atau rilis yang ditinjau secara khusus menyatakan sebaliknya. Perlakukan sinkronisasi source Git, instalasi database model, dan startup layanan sebagai tiga status terpisah yang masing-masing membutuhkan verifikasi.
