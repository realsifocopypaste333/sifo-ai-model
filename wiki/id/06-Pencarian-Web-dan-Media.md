# Pencarian Web dan Media

## Gambaran umum

SIFO menyertakan rute pencarian langsung pada web chat. Permintaan pencarian ditangani oleh router deterministik dan penyedia eksternal; permintaan tersebut tidak dikirim ke model sebagai prompt chat biasa.

Pemisahan ini disengaja:
- pertanyaan dan percakapan biasa menggunakan jalur model lokal SIFO;
- perintah pencarian web/berita/media yang eksplisit memakai rute pencarian terkait;
- hasil pencarian ditampilkan sebagai entri chat terpisah;
- konten pencarian tidak diam-diam diperlakukan sebagai pengetahuan yang dihasilkan model.

Pencarian membutuhkan akses internet keluar. Mutu dan ketersediaan hasil bergantung pada penyedia eksternal, kondisi jaringan, serta kebijakan penyedia.

## Kategori pencarian

| Kategori | Perilaku saat ini |
|---|---|
| Web | Pencarian dari beberapa sudut melalui kueri topik, Wikipedia bahasa Inggris, Fandom/Wikia, Grokipedia, dan sumber resmi bila tersedia. |
| Berita | Pencarian indeks berita langsung dengan metadata publikasi/sumber bila disediakan penyedia. |
| Wikipedia | API pencarian MediaWiki bahasa Inggris atau Indonesia yang digabung dengan pencarian web. |
| Gambar | Mengunduh dan memvalidasi gambar raster publik yang unik, membuat manifes, lalu membangun arsip 7z terverifikasi. |
| Video | Mencari hasil berorientasi YouTube serta menampilkan embed/tautan tonton resmi YouTube. |
| Musik dan audio | Menemukan hasil publik dari penyedia yang didukung dan menyematkan pemutar resmi penyedia bila diizinkan. |
| Informasi game | Riset web umum untuk judul game, panduan, detail rilis, ulasan, dan halaman resmi; bukan basis data game khusus. |

## Paginasi web dan berita

Hasil web/berita disajikan dalam kelompok hingga 12 kartu. Chat menyediakan navigasi sebelumnya/berikutnya jika masih ada hasil lain.

Jalur DDGS mencoba backend otomatis terlebih dahulu dan dapat menggunakan fallback gabungan Bing, Brave, dan Google bila tersedia. Pencarian Wikipedia juga menggunakan API pencarian resmi MediaWiki. Tidak ada penyedia yang dijamin selalu mengembalikan hasil untuk setiap kueri.

## Wikipedia dan pembacaan halaman

Pencarian Wikipedia bahasa Inggris dan Indonesia menggunakan API publik MediaWiki Action bersama pencarian web. URL artikel diperiksa agar sesuai dengan host Wikipedia dan namespace artikel yang diminta.

Memilih hasil web dapat membuka pratinjau sumber yang dapat dibaca di dalam chat. Pembaca mendukung HTML publik dan format teks/feed umum dengan batas ukuran respons dan URL. Jika ekstraksi sisi server tidak tersedia, SIFO dapat menawarkan tampilan situs langsung yang disandbox di dalam chat.

SIFO tidak melewati kebutuhan login atau paywall, pembatasan akses situs, kontrol frame X-Frame-Options atau Content-Security-Policy, maupun fitur browser yang tidak tersedia di dalam sandbox. Karena itu, halaman dapat gagal ditampilkan inline meskipun tautan aslinya dapat dibuka di browser biasa.

## Pencarian gambar

Alur gambar saat ini menargetkan 201 file raster asli yang unik. Sistem memvalidasi URL HTTPS publik, tujuan redirect, tipe dan ukuran respons, menghapus duplikasi dengan SHA-256, dan mencatat sumber dalam manifes.

Arsip tidak dipublikasikan sebelum diekstrak ke lokasi sementara dan anggotanya diperiksa terhadap hash asli. Galeri menggunakan URL cache media lokal. Galeri ditampilkan dalam kelompok 24 gambar; arsip tetap menjadi koleksi lengkap dan tidak dibangun ulang untuk setiap halaman galeri.

Cache terpisah dari basis data model SQLite dan kedaluwarsa mengikuti kebijakan cache media. Pencarian gambar bukan perpustakaan foto permanen.

## Pencarian video

Hasil video berorientasi YouTube. SIFO mencoba yt-dlp terlebih dahulu, lalu menggunakan fallback pencarian/indeks independen seperti DDGS, Invidious, dan Piped bila tersedia.

- Hasil ditampilkan dalam kelompok hingga 50.
- Batas saat ini hingga 2.000 hasil video per kueri dan hingga 2.000 kartu video per percakapan.
- Embed YouTube dimuat saat dipilih; SIFO tidak mengganti pemutar resmi dengan video yang di-host ulang secara lokal.

Fallback penemuan tidak berarti setiap penyedia dapat di-embed atau setiap hasil dijamin dapat diputar.

## Pencarian musik dan audio

Pencarian audio menemukan sumber publik yang didukung, termasuk YouTube, Odysee, Bilibili, PeerTube, Vimeo, dan Dailymotion ketika hasil yang kompatibel tersedia. Penyedia dapat menyediakan embed pemutarnya sendiri. Pembatasan dan ketersediaan pemutaran ditentukan oleh penyedia.

Hasil audio dipaginasi terpisah dari hasil video. Implementasi saat ini menampilkan 12 hasil per halaman dan membatasi jendela hasil pencarian hingga 120.

## Keandalan dan kepercayaan

Penyedia eksternal dapat membatasi frekuensi permintaan, mengubah format respons, memberikan hasil yang tidak relevan, atau tidak tersedia. Kegagalan penyedia harus ditampilkan sebagai kegagalan, bukan disamarkan sebagai pencarian kosong yang berhasil atau hasil rekaan AI.

Hasil pencarian adalah petunjuk, bukan bukti. Buka sumber aslinya dan evaluasi akurasinya sebelum mengandalkan informasi tersebut. Lihat [Keamanan dan Privasi](08-Keamanan-dan-Privasi.md) untuk batas jaringan dan pembaca halaman.
