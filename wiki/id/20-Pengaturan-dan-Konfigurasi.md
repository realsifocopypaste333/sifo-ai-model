# Pengaturan dan Konfigurasi

> **Kebijakan backend inferensi wajib:** Utamakan GPU fisik kompatibel Vulkan jika tersedia. Jika tidak ada GPU fisik kompatibel Vulkan, gunakan Mesa Lavapipe/llvmpipe (Software Vulkan) secara otomatis sebagai fallback runtime wajib. Jika GPU fisik maupun Software Vulkan Mesa tidak dapat diinisialisasi atau menjalankan workload dengan aman, hentikan proses (fail-closed) dengan error yang jelas dan dapat ditindaklanjuti. Komputasi aritmetika/inferensi model di CPU dilarang; CPU hanya boleh menangani I/O SQLite/file, staging RAM host terbatas, tokenisasi/alur kontrol, API, dan pengujian referensi independen. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan aritmetika model ke CPU.

Bab ini mendokumentasikan pengaturan yang tersedia pada chat browser SIFO dan variabel lingkungan yang dibaca launcher layanan Linux. Isinya menjelaskan perilaku yang sudah ada di kode, termasuk batas implementasi yang diketahui, bukan janji fitur mendatang.

## Membuka panel Settings

Jalankan SIFO dan buka URL chat lokal. Pilih ikon roda gigi pada header chat bagian kanan atas. Panel Settings terbuka di sisi kanan; pada layar sempit, gulir bagian dalam panel untuk melihat pengaturan di bawah. Perubahan langsung diterapkan tanpa tombol Save. Tutup panel dengan × atau pilih area gelap di luar panel.

Panel memiliki tiga kelompok: Appearance, AI Generation, dan Continuous Learning & Knowledge Memory. Catatan Privacy & Data menjelaskan default penangkapan dan peninjauan.

## 1. Appearance

### Theme

Theme menerapkan palet lengkap pada chat: latar, sidebar, panel, border, teks, teks sekunder, permukaan input, dan aksen. Tersedia 26 tema:

| Kelompok | Tema |
|---|---|
| SIFO classics | Midnight (default), Classic dark, Graphite, Ocean, Forest, Sakura, Light, Follow system |
| Popular editor themes | Dracula, Nord, One Dark, Monokai, GitHub Dark, GitHub Light |
| Pastel & nature | Catppuccin Mocha, Catppuccin Latte, Rosé Pine, Everforest |
| Night, retro & classic palettes | Tokyo Night, Gruvbox Dark, Gruvbox Light, Solarized Dark, Solarized Light, Kanagawa, Ayu Dark, High Contrast Black |

Follow system mengikuti preferensi color-scheme browser/sistem operasi. Palet terang cocok untuk lingkungan bercahaya; palet gelap umumnya lebih nyaman dalam kondisi minim cahaya. Tema SIFO tidak mengubah tema desktop GNU/Linux atau aplikasi lain.

### Accent color

Accent color mengubah highlight seperti kontrol terpilih, outline fokus, tombol, dan indikator aktivitas. Warnanya terpisah dari palet tema utama. Tersedia 13 pilihan: Lime (default), Blue, Violet, Orange, Sky, Rose, Teal, Cyan, Pink, Red, Amber, Emerald, dan Indigo. Kontrol ini menimpa aksen tema tanpa mengganti palet latar dan teks.

### Font family

Pilihan generik awal adalah System default (GNU/Linux), Generic serif, dan Generic monospace. SIFO lalu meminta daftar keluarga font melalui endpoint same-origin /api/fonts. Pada GNU/Linux server menjalankan perintah fontconfig fc-list dan mengembalikan nama keluarga font yang terpasang. Daftar dapat mencakup font dari distribusi, desktop environment, atau akun pengguna; font tersebut bukan font yang dibundel bersama SIFO.

Font terpilih diterapkan ke antarmuka chat melalui CSS. Pengaturan ini tidak memasang font atau mengubah konfigurasi font sistem secara global.

Jika font sistem tidak muncul, periksa:

~~~bash
command -v fc-list
fc-list --format '%{family}\n' | sort -u | head -30
~~~

Pada Debian, pasang fontconfig jika belum tersedia:

~~~bash
sudo apt update
sudo apt install -y fontconfig
~~~

Setelah memasang font, refresh tab SIFO. Daftar font diminta kembali saat halaman dimuat. Jika fontconfig tidak tersedia, tiga pilihan generik tetap dapat digunakan.

### Font size

Slider Font size memiliki rentang 13 px sampai 48 px dengan kenaikan 1 px; default 15 px. Nilai ini mengatur teks utama percakapan. Label dan kontrol UI lebih kecil ikut diperbesar ketika nilai terpilih di atas 22 px, sampai maksimum skala UI 1,5×. Pengaturan ini tidak mengubah zoom browser, resolusi layar, atau font desktop GNU/Linux.

Rentang awal praktis untuk banyak layar adalah 15–18 px. Ukuran sangat besar mengurangi kata yang muat per baris dan meningkatkan scrolling.

### Sidebar dan tata letak

Tombol menu menyembunyikan atau menampilkan sidebar desktop. Status collapse desktop disimpan dalam preferensi browser. Pada layar sempit, sidebar dibuka sebagai overlay sementara. Lebar chat responsif dan memiliki batas internal; belum ada slider lebar konten untuk pengguna.

## 2. AI Generation

Pengaturan ini dikirim bersama permintaan chat native baru. Pengaturan tersebut tidak mengubah bobot model, tidak melakukan fine-tuning, dan tidak mengubah jawaban yang sudah dihasilkan.

| Kontrol | Default | Rentang UI | Langkah |
|---|---:|---:|---:|
| Temperature | 0.7 | 0.0–2.0 | 0.1 |
| Maximum new tokens | 256 | 1–1.024 | 16 |
| Top-p | 0.95 | 0.01–1.00 | 0.05 |

**Temperature** memengaruhi variasi sampling. Nilai rendah umumnya membuat pemilihan token lebih konservatif; nilai tinggi umumnya memberi variasi lebih banyak. Ini bukan jaminan kebenaran atau kontrol kualitas umum.

**Catatan implementasi:** pembentuk request browser memakai fallback JavaScript berbasis truthy. Angka nol dianggap falsy di JavaScript, sehingga nilai tepat 0.0 saat ini menyebabkan request menggunakan default 0.7. Sampai penanganan request diperbaiki, gunakan nilai positif kecil untuk temperature rendah. UI tetap menampilkan 0.0 sebagai batas bawah.

**Maximum new tokens** membatasi jumlah token baru untuk satu jawaban. Ini bukan total jendela konteks prompt ditambah jawaban dan tidak mengubah kapasitas konteks model. UI membatasi maksimum 1.024 token. Nilai lebih tinggi dapat mengizinkan jawaban lebih panjang dan membutuhkan waktu lebih lama; kondisi akhir giliran atau runtime tetap dapat menghentikan keluaran lebih awal.

**Top-p** membatasi kandidat sampling berdasarkan probabilitas kumulatif. Nilai lebih rendah mempersempit kumpulan kandidat; nilai mendekati 1.0 mempertahankan lebih banyak kandidat.

Mulailah dari default dan ubah satu pengaturan dalam satu waktu. Untuk susunan kata lebih konsisten, coba temperature positif yang lebih rendah. Untuk brainstorming lebih bervariasi, naikkan bertahap. Untuk penjelasan lebih panjang, naikkan Maximum new tokens dengan mengingat batas 1.024.

Browser saat ini menggunakan identitas model native sifo/olmo3:stage4. Panel Settings tidak memiliki pemilih model.

## 3. Continuous Learning & Knowledge Memory

Knowledge Memory adalah penyimpanan retrieval SQLite lokal yang digunakan bersama lintas percakapan Native Chat. Ini bukan pelatihan bobot otomatis: menyimpan record tidak melakukan fine-tuning OLMo 3 atau memperbarui parameter model.

| Kontrol | Default | Efek |
|---|---|---|
| Use saved knowledge in answers | Aktif | Mengambil catatan tersimpan yang cocok sebagai konteks sebelum inferensi native. Jika nonaktif, retrieval untuk request baru berhenti; record tidak dihapus. |
| Use reviewed knowledge only | Aktif | Membatasi retrieval pada record berstatus reviewed. Jika nonaktif, record yang belum ditinjau dapat ikut dipertimbangkan. |
| Auto-save completed AI chats | Nonaktif | Menambahkan teks chat native yang selesai ke antrean memori unreviewed. |
| Auto-save web, Wikipedia and media search results | Nonaktif | Mengantrekan metadata hasil seperti judul, URL, dan deskripsi singkat. Tidak mengunduh atau mentranskripsikan video/audio. |
| Include extracted attachment text | Nonaktif | Menyertakan teks lampiran terbaca yang sudah diekstrak ketika percakapan disimpan. |

Use saved knowledge in answers aktif secara default. Matikan untuk menghentikan retrieval pada request baru; record yang tersimpan tetap ada. Use reviewed knowledge only juga aktif secara default dan merupakan pilihan yang lebih aman karena hanya record yang sudah melewati review yang dapat dipakai. Jika dimatikan, materi unreviewed yang tidak akurat, tidak lengkap, kedaluwarsa, atau adversarial dapat ikut dipertimbangkan.

Kedua opsi auto-save nonaktif secara default. Mengaktifkannya adalah pilihan eksplisit untuk menangkap informasi ke antrean review lokal; konten baru tidak otomatis dipercaya. Auto-save hasil web/Wikipedia/media menyimpan metadata hasil yang memenuhi syarat saja, bukan media yang diunduh atau ditranskripsikan.

Include extracted attachment text merupakan checkbox tingkat tindakan, bukan preferensi persisten. Nilainya tidak dipulihkan setelah halaman dimuat ulang. Checkbox ini hanya menyertakan teks terbaca yang sudah diekstrak parser yang tersedia; fitur ini tidak mengaktifkan OCR, pemahaman gambar, transkripsi audio, atau pemahaman video.

Aksi yang tersedia:
- **Save this conversation to shared memory** menyimpan pesan user/assistant yang terbaca dari percakapan aktif. Teks lampiran hasil ekstraksi dapat disertakan melalui checkbox di atas.
- **Search saved knowledge** mencari SQLite memori lokal dan menampilkan hingga delapan record yang cocok.
- **Mark reviewed** meminta konfirmasi sebelum mengubah record unreviewed menjadi reviewed.
- **Delete this memory** meminta konfirmasi lalu menghapus record. UI chat tidak dapat membatalkan penghapusan ini.

Baris status menampilkan jumlah record tersimpan, jumlah yang menunggu review, backend pencarian aktif (FTS5 atau fallback SQLite), dan keterangan bahwa penyimpanan memakai SQLite lokal. Konfigurasi konservatif adalah mempertahankan retrieval dan reviewed-only dalam keadaan aktif serta membiarkan kedua auto-save nonaktif sampai penangkapan otomatis memang dibutuhkan. Baca [Continuous Learning and Knowledge Memory](18-Pembelajaran-Berkelanjutan-dan-Memori-Pengetahuan.md) untuk siklus consent dan trust lengkap.

## 4. Penyimpanan browser dan privasi

UI menyimpan dua nilai terpisah di localStorage browser:

| Key | Isi |
|---|---|
| sifo-webchat-prefs-v1 | Appearance, generasi, toggle memori, dan status sidebar desktop |
| sifo-webchat-v1 | Riwayat chat browser dan record percakapan UI |

Nilai ini milik profil browser dan origin SIFO saat ini. Data tidak otomatis disinkronkan ke browser atau komputer lain. Menghapus site data browser dapat menghapus preferensi dan riwayat chat lokal.

**Export chats** mengunduh percakapan browser dalam format JSON. Ekspor ini bukan backup SIFO lengkap dan tidak menggantikan backup basis data SQLite model, lampiran, atau knowledge memory.

Untuk mereset preferensi saja, buka developer console browser pada halaman SIFO, jalankan perintah berikut, lalu reload:

~~~javascript
localStorage.removeItem("sifo-webchat-prefs-v1");
location.reload();
~~~

Jangan menghapus sifo-webchat-v1 kecuali memang ingin menghapus riwayat chat lokal browser tersebut. Reset preferensi tidak menghapus record yang sudah tersimpan di SQLite knowledge memory SIFO.

Preferensi tersimpan di localStorage dan tidak dienkripsi oleh lapisan UI ini. Lindungi akun Linux dan profil browser; hindari memakai profil browser bersama yang tidak tepercaya untuk percakapan privat.

## 5. Pengaturan launcher layanan Linux

Variabel ini terpisah dari panel Settings browser. Helper layanan terpasang membaca:

| Variabel | Default | Fungsi |
|---|---|---|
| SIFO_HOST | 127.0.0.1 | Alamat bind HTTP |
| SIFO_PORT | 11435 | Port HTTP |
| SIFO_BACKEND | vulkan | Backend inferensi model wajib. `auto` dan `cpu` tidak didukung; GPU fisik Vulkan diutamakan, Mesa software Vulkan hanya digunakan jika GPU fisik kompatibel tidak tersedia. |
| SIFO_START_TIMEOUT | 120 | Integer positif, detik untuk menunggu kesiapan HTTP |
| SIFO_REQUIRE_VULKAN | 0 | Flag preflight installer legacy. Flag ini tidak mengizinkan inferensi CPU atau mengesampingkan kebijakan wajib Vulkan. |

Contoh:

~~~bash
SIFO_PORT=11436 sifo-start
SIFO_REQUIRE_VULKAN=1 ./install.sh
~~~

Arti backend: **vulkan** adalah satu-satunya backend inferensi model yang didukung. SIFO mengutamakan GPU fisik kompatibel Vulkan dan hanya memakai Mesa Lavapipe/llvmpipe jika GPU fisik kompatibel tidak tersedia. Jika kedua jalur Vulkan tidak dapat menjalankan workload dengan aman, inferensi berhenti (fail-closed). `auto` dan `cpu` tidak didukung sebagai selector inferensi.

Secara default layanan bind ke 127.0.0.1. Jangan set SIFO_HOST ke 0.0.0.0 atau antarmuka eksternal lain kecuali autentikasi, firewall, TLS, atau reverse proxy terlindungi telah disiapkan. SIFO terutama dirancang untuk penggunaan lokal.

SIFO_START_TIMEOUT mengatur lamanya helper menunggu, bukan kecepatan model atau batas generasi. Jika SIFO sudah berjalan, sifo-start dapat melaporkan proses yang ada. Hentikan proses lama sebelum memulai ulang dengan host, port, atau backend berbeda.

### Catatan direktori data

Installer paket dan helper layanan terpasang saat ini menggunakan:

~~~text
~/.local/share/sifo
~~~

Python CLI mengambil default data home dari SIFO_HOME, tetapi helper sifo-start yang terpasang meneruskan direktori default installer secara eksplisit. Karena itu, export SIFO_HOME saja tidak memindahkan layanan paket yang sudah terpasang atau basis data modelnya. Jangan memindahkan direktori data secara manual tanpa menyelaraskan launcher, path basis data, path PID/log, dan izin.

## 6. Pemecahan masalah

**Tema/font tidak berubah:** pastikan perubahan dilakukan pada halaman SIFO, refresh tab, dan periksa apakah font terpilih masih terpasang.

**Font sistem tidak muncul:**

~~~bash
command -v fc-list
fc-list --format '%{family}\n' | sort -u | head -30
curl -fsS http://127.0.0.1:11435/api/fonts
~~~

Gunakan port yang dikonfigurasi jika bukan 11435.

**Browser storage penuh:** gunakan Export chats untuk menyimpan salinan JSON. localStorage browser terbatas dan terpisah dari penyimpanan lampiran serta knowledge memory SQLite.

**Layanan gagal setelah variabel diubah:** periksa ejaan variabel, pastikan port tersedia, hentikan proses lama, lalu periksa:

~~~bash
sifo-status
sifo-logs --lines 200
~~~

Lihat [Instalasi dan Operasional](03-Instalasi-dan-Operasional.md) dan [Pemecahan Masalah](11-Pemecahan-Masalah.md) untuk diagnostik layanan.
