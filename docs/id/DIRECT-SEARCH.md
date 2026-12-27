# Pencarian Langsung Web dan Media — SIFO Native

Perintah pencarian eksplisit ditangani router pencarian deterministik SIFO dan endpoint pencarian HTTP native. Permintaan tersebut tidak masuk ke prompt model OLMo dan tidak memanggil eksekutor inferensi native. Percakapan dan pertanyaan penjelasan biasa tetap menggunakan jalur chat AI.

## Pemasangan komponen pencarian

Jalankan install.sh di root repositori. Skrip tersebut meneruskan proses ke packaging/install.sh, yang memasang extra websearch ke virtual environment privat SIFO dan memeriksa paket yang diperlukan.

Extra mencakup DDGS, yt-dlp dengan extra default dan Deno, requests, serta py7zr. Extra default yt-dlp menyediakan yt-dlp-ejs; extra Deno menyediakan runtime JavaScript yang dibutuhkan ekstraksi YouTube terkini. Installer memeriksa DDGS, yt-dlp, yt-dlp-ejs, Deno, requests, dan py7zr secara eksplisit.

## Jenis pencarian langsung

| Permintaan | Rute | Penyedia/perilaku |
|---|---|---|
| Web | /api/web-search?type=web | Lima sudut paralel: subjek tepat, Wikipedia Inggris, Fandom/Wikia, Grokipedia, sumber resmi; DDGS otomatis lalu fallback gabungan Bing/Brave/Google |
| Berita | /api/web-search?type=news | Indeks berita DDGS dengan metadata publikasi/sumber jika tersedia |
| Wikipedia Inggris/Indonesia | /api/web-search dengan kueri site:*.wikipedia.org | API resmi MediaWiki dan DDGS secara paralel |
| Fandom/Wikia, Grokipedia, sumber resmi | /api/web-search dengan filter situs/sumber | Hasil indeks web terpisah; sumber bisa kosong/tidak tersedia |
| Gambar | /api/media-search?type=image | Unduhan gambar publik tervalidasi; target 201 file unik; arsip 7z diverifikasi sebelum dipublikasikan |
| Musik/audio/podcast | /api/media-search?type=audio | Penemuan YouTube, Odysee, Bilibili, PeerTube, Vimeo, Dailymotion dengan pemutar resmi yang didukung |
| Video | /api/media-search?type=video | Kartu hasil YouTube; yt-dlp utama, fallback DDGS/Invidious/Piped; embed dan tautan tonton YouTube resmi |
| Informasi game | /api/web-search?type=web | Riset web umum; bukan basis data game khusus |

## Pengambilan sumber Wikipedia

Pencarian Wikipedia memakai endpoint MediaWiki Action API bahasa Inggris atau Indonesia secara paralel dengan indeks metasearch. URL artikel diterima hanya dari host Wikipedia yang tepat dan namespace artikel. Aksi Read Page terlebih dahulu mengambil halaman publik; jika gagal, SIFO dapat meminta fragmen artikel yang dirender melalui action=parse resmi MediaWiki. Teks hasil API ditandai sebagai hasil render API, bukan diklaim sebagai HTML halaman asli byte-for-byte atau keseluruhan chrome situs Wikipedia.

## Pembacaan sumber inline dan fallback

Memilih judul hasil pencarian atau kontrol tampilkan artikel di chat memuat halaman yang dapat dibaca dalam percakapan SIFO saat ini; halaman baru tidak dibuka. Tautan sumber asli di pembaca yang telah disanitasi diarahkan ke pembaca inline yang sama.

Pembaca mendukung HTML, XHTML, teks biasa, JSON, XML, RSS, dan Atom dengan batas ukuran respons yang berlaku. Jika ekstraksi sisi server ditolak, tidak menghasilkan teks, atau halaman membutuhkan JavaScript sisi klien, chat menawarkan tampilan situs langsung dalam frame browser sandbox.

Situs dapat menolak tampilan melalui X-Frame-Options/CSP frame-ancestors, mewajibkan sign-in/cookie, memakai paywall, atau bergantung pada fitur browser yang tidak ada di sandbox. SIFO tidak melewati kontrol situs atau menjalankan skrip halaman tidak tepercaya dalam aplikasinya. Tampilan inline tidak dijamin selalu berhasil.

## Perilaku hasil media

- Pencarian gambar menyimpan salinan sementara yang tervalidasi ke cache pencarian media. Target saat ini 201 gambar unik. Arsip 7z diverifikasi; koleksi bersifat sementara dan kedaluwarsa mengikuti kebijakan cache (sekitar 24 jam).
- Pencarian video sengaja menampilkan kartu YouTube saja. Fallback dapat menemukan ID YouTube, tetapi tidak mengganti pemutar resmi. Halaman memuat hingga 50 hasil dan batas percakapan adalah 2.000 kartu.
- Pencarian audio terpisah dari video dan dapat menampilkan pemutar resmi penyedia yang didukung. Ketersediaan dan batas embed dikendalikan layanan penyedia.

## Keandalan dan keselamatan

Pencarian eksternal membutuhkan akses jaringan keluar. Penyedia dapat tidak tersedia, membatasi frekuensi, mengubah bentuk respons, atau tidak memberikan hasil relevan. Pencarian langsung tidak pernah fallback diam-diam ke hasil rekaan model. Kegagalan penyedia ditampilkan sebagai error.

Pratinjau halaman dan unduhan media tunduk pada validasi URL, pemeriksaan redirect, batas ukuran respons, pemblokiran jaringan privat, dan batas cache. Hasil pencarian adalah petunjuk; periksa sumber yang ditautkan sebelum mengandalkan klaim.

## Penegakan sisi server untuk klien lama/pihak ketiga

Router pencarian langsung ditegakkan dua kali. Browser menggunakan endpoint web/media khusus untuk kartu kaya. Sebagai penjagaan otoritatif kedua, backend kompatibel Ollama memeriksa hanya giliran pengguna terbaru sebelum resolusi model. Perintah pencarian eksplisit dialihkan ke penyedia eksternal meski klien keliru mengirimkannya ke /api/chat atau /api/generate.

Respons pencarian langsung membawa sifo.route=direct-search dan sifo.model_invoked=false. Jika penyedia gagal, backend mengembalikan HTTP error eksplisit; permintaan tidak dicoba ulang melalui model native. Pertanyaan biasa tetap pada jalur AI.
