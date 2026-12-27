# Keamanan dan Privasi

## Local-first bukan berarti tanpa jaringan

Inferensi model native SIFO dirancang berjalan melalui proses lokal di komputer Anda. Namun, beberapa fitur memerlukan internet: instalasi mengunduh repositori dan aset rilis; pencarian web, berita, dan Wikipedia menghubungi layanan eksternal; pencarian gambar, video, dan audio menghubungi penyedia publik; pratinjau sumber eksternal mengambil konten situs tersebut.

Kueri pencarian atau permintaan yang dikirim ke penyedia eksternal bukan lagi operasi lokal sepenuhnya. Tinjau ketentuan dan kebijakan privasi penyedia sebelum mencari informasi sensitif.

## Bind jaringan bawaan

Layanan menggunakan alamat bawaan 127.0.0.1:11435. Dalam model jaringan loopback normal, pengaturan ini membatasi akses ke komputer lokal. Pertahankan nilai bawaan untuk penggunaan pribadi.

Layanan saat ini tidak menyediakan autentikasi pengguna. Jangan mengekspos port 11435 secara langsung ke internet publik atau LAN yang tidak tepercaya. Akses jarak jauh hanya boleh dipertimbangkan di balik reverse proxy yang memiliki autentikasi dan dikonfigurasi dengan aman, setelah model ancaman aplikasi ditinjau.

## Percakapan dan pengaturan lokal browser

Antarmuka browser menyimpan percakapan dan preferensi tampilan di local storage browser tersebut. Percakapan tidak otomatis disinkronkan antar-browser atau komputer; penyimpanan percakapan terpisah dari basis data model SQLite; menyembunyikan percakapan tidak menghapusnya; cadangan JSON dapat mencakup percakapan aktif dan tersembunyi; menghapus data situs browser dapat menghapus percakapan serta preferensi lokal.

Server saat ini tidak menggunakan percakapan lokal browser sebagai memori AI lintas-chat. Basis data model lokal menyimpan data model dan catatan runtime, bukan riwayat percakapan browser.

## Lampiran dan konten yang diunggah

File asli disimpan secara lokal dalam basis data lampiran SQLite khusus, terpisah dari basis data tensor model. File disimpan dalam chunk terbatas dan dihubungkan dengan ID percakapan. Browser menyimpan metadata lampiran dalam catatan percakapan; file biner tetap berada di SQLite lokal SIFO.

Parser teks/dokumen yang didukung mengekstrak teks secara lokal. Konten lampiran diperlakukan sebagai input tidak tepercaya dan hanya dimasukkan ke prompt model ketika ID lampiran dirujuk secara eksplisit oleh pesan pengguna. Model teks saat ini menerima teks hasil ekstraksi; model tidak otomatis menerima byte media mentah sebagai input multimodal.

Subsistem lampiran tidak mengirim file ke penyedia AI cloud. Pencarian web/media adalah fitur terpisah dan mengirim kueri ke penyedia eksternal hanya ketika diminta.

Fitur ekspor cadangan chat di browser saat ini mengekspor data percakapan dan metadata/referensi lampiran, bukan isi biner dalam basis data attachments.sqlite3. Cadangkan basis data lampiran secara terpisah bila membutuhkan salinan lengkap file asli. Menghapus data situs browser dapat menghapus metadata percakapan sementara basis data lampiran sisi server tetap ada.

Rute unggah memeriksa Origin browser jika tersedia, memvalidasi ekstensi dan tanda tangan biner yang diterima, menerapkan batas jumlah file, serta membatasi unduh/hapus berdasarkan ID percakapan. Layanan belum memiliki autentikasi pengguna; pertahankan server di localhost dan jangan mengeksposnya langsung ke jaringan tidak tepercaya.

Konten yang diunggah tetap merupakan data tidak tepercaya. Jangan menjalankan program, makro, atau skrip lampiran. Parser file bukan pemindai malware; file yang diterima pun harus diperlakukan dengan hati-hati. Lihat [Lampiran Chat dan Input Multimodal](16-Lampiran-Chat-dan-Input-Multimodal.md) untuk batas parser dan modalitas.

## Pratinjau sumber dan media

Pembaca sumber dan pengunduh media menerapkan validasi URL, pemeriksaan redirect, pemblokiran jaringan privat/lokal, dan batas ukuran respons. Keduanya tidak menjalankan skrip halaman sumber yang tidak tepercaya di dalam aplikasi SIFO.

Situs dapat menolak tampilan inline karena header keamanan, autentikasi, paywall, atau persyaratan browser. SIFO tidak melewati pembatasan tersebut. File media sementara disimpan dalam cache kedaluwarsa yang terpisah dari basis data model SQLite. Arsip gambar diperiksa integritasnya sebelum tersedia.

## Batas installer dan sistem

Installer berjalan sebagai pengguna biasa dan memasang SIFO di lingkungan milik pengguna. SIFO tidak perlu memasang, menghentikan, memulai ulang, atau mengonfigurasi daemon Ollama yang sudah ada. SIFO juga tidak otomatis mengubah driver Vulkan atau mengaktifkan autostart saat boot/login.

Uninstaller standar mempertahankan basis data model SQLite dan basis data lampiran, termasuk file asli serta teks hasil ekstraksi. Opsi --purge bersifat destruktif: setelah konfirmasi, opsi tersebut menghapus direktori data SIFO, termasuk kedua basis data dan seluruh lampiran tersimpan. Cadangkan file penting sebelum menggunakan opsi tersebut.

## Melaporkan kerentanan

Laporkan masalah keamanan secara privat kepada pemilik repositori. Sertakan branch atau revisi yang terdampak, dampak, dan reproduksi minimal. Jangan sertakan token akses, kata sandi, kunci privat, atau data pribadi.

Lihat [Kebijakan Keamanan repositori](../../SECURITY.md).
