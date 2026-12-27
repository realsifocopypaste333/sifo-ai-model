# Lampiran Chat dan Input Multimodal

## Kebutuhan produk

**Chat SIFO harus dapat bekerja dengan file pengguna, bukan hanya teks yang diketik.**

Pengalaman yang dituju adalah percakapan tempat pengguna dapat melampirkan satu atau beberapa file, bertanya tentang file tersebut, dan mempertahankan konteks file yang relevan pada percakapan itu. Sasaran format mencakup dokumen, spreadsheet, gambar, audio, video, kode sumber, dan format data umum lainnya.

Ini merupakan bagian inti pengalaman chat SIFO. **Implementasi lampiran awal sudah tersedia di branch ini**, termasuk pemilihan banyak file, drag-and-drop, API unggah lokal, penyimpanan chunk SQLite, ekstraksi dokumen, pratinjau media, dan penghapusan. Pengalaman penuh untuk pemahaman gambar/audio/video multimodal masih dikembangkan.

## Pengalaman chat saat ini

Yang sudah diimplementasikan:
- Kontrol Lampirkan File di samping area penulisan pesan.
- Drag-and-drop dan pemilih file multi-pilih standar.
- Hingga 8 file per permintaan unggah dan 12 file per percakapan. SIFO tidak menerapkan kuota byte tetap per file, per batch, atau per percakapan; batas praktisnya adalah kapasitas penyimpanan instalasi. Unggahan dialirkan ke SQLite dalam chunk terbatas, bukan dimuat sebagai satu request body besar.
- Nama file, ukuran, dan status ekstraksi ditampilkan di percakapan.
- Penyimpanan lokal berbasis SQLite terpisah dalam attachments.sqlite3. File asli dialirkan ke chunk SQLite terbatas sambil SHA-256 dihitung secara bertahap.
- Ekstraksi teks untuk file teks/kode biasa, CSV/TSV, PDF, DOCX, ODT, RTF, XLSX, dan PPTX yang didukung.
- Teks dokumen hasil ekstraksi dimasukkan ke permintaan chat native sebagai konten lampiran tidak tepercaya yang diberi label secara eksplisit.
- Pratinjau gambar, audio, dan video menggunakan elemen media bawaan browser; pengguna dapat mengunduh atau menghapus lampiran tersimpan.

Yang masih perlu dibangun:
- Persentase progres unggah dan pembatalan saat unggahan berlangsung.
- Pratinjau halaman PDF khusus dan OCR untuk dokumen hasil pemindaian.
- Struktur spreadsheet/presentasi dan referensi sumber yang lebih kaya.
- OCR gambar dan pemahaman gambar oleh model visi native SIFO.
- Transkripsi audio lokal dan pemahaman audio native.
- Ekstraksi keyframe video, transkripsi track audio, dan jawaban yang memperhatikan timestamp.

UI tidak boleh menyiratkan sebuah lampiran sudah dipahami hanya karena unggahan selesai. Unggah, parsing, dan analisis AI merupakan tahapan berbeda.

## Referensi implementasi saat ini

Implementasi lampiran awal tersedia di branch ini.

### Format yang diterima

- **Teks/kode:** TXT, Markdown, CSV/TSV, JSON/JSONL, XML, YAML, TOML, INI, log, Python, JavaScript/TypeScript, HTML/CSS, SQL, Shell, C/C++, Rust, Go, Java, Kotlin, Swift, Ruby, dan PHP.
- **Dokumen:** PDF, DOCX, ODT, dan RTF.
- **Spreadsheet/presentasi:** XLSX dan PPTX.
- **Gambar:** PNG, JPEG/JPG, WebP, dan GIF.
- **Audio:** MP3, WAV, FLAC, M4A, dan OGG.
- **Video:** MP4, MKV, WebM, dan MOV.

Server memvalidasi signature untuk tipe biner dan menolak ekstensi yang tidak didukung. Ukuran unggahan tidak memiliki batas byte aplikasi tetap. Ekstraksi teks/dokumen otomatis memiliki jendela keselamatan input 64 MiB: file asli yang lebih besar tetap dipertahankan utuh tetapi hanya disimpan sampai prosesor file besar yang sesuai dikonfigurasi. Ekspansi ZIP juga dibatasi untuk melindungi dari decompression bomb.

Ekstra dependensi attachments menyediakan pypdf untuk teks PDF, openpyxl untuk XLSX, dan python-pptx untuk PPTX. Ekstraksi DOCX/ODT menggunakan pemrosesan ZIP/XML terbatas. CSV/TSV dan file teks/kode umum menggunakan parser pustaka standar lokal.

### Apa yang dapat dilakukan model saat ini?

Format teks/kode dan dokumen/spreadsheet/presentasi yang didukung diekstrak secara lokal dan dapat dimasukkan ke konteks teks OLMo 3 saat ini. Ekstraksi teks PDF menyertakan penanda halaman, tetapi PDF hasil pemindaian tidak otomatis memperoleh OCR.

Gambar, audio, dan video dapat diunggah serta dipratinjau dengan kontrol media bawaan browser. Model OLMo 3 saat ini tidak memahami gambar, audio, atau video mentah; visi/OCR, transkripsi, ekstraksi keyframe, dan analisis media berbasis timestamp masih menjadi pekerjaan mendatang.

## Pipeline pemrosesan lokal yang dituju

~~~text
Pengguna memilih atau menyeret file
          |
          v
Endpoint unggah SIFO
          |
          v
Validasi tipe, signature, dan batas keselamatan
          |
          v
Katalog lampiran yang dikelola SQLite
          |
          v
Ekstraksi / prapemrosesan lokal terisolasi
    |          |          |          |
 dokumen    gambar      audio      video
    |          |          |          |
teks/tabel OCR/visi  transkrip  keyframe + audio
              |          |          /
             v
   Manifes lampiran + hash
             |
             v
 Pembentuk konteks percakapan
             |
             v
 Adapter model SIFO yang kompatibel
             |
             v
 Jawaban dengan referensi lampiran/halaman/waktu
~~~

Layanan unggah, lapisan parser, dan runtime model harus memiliki tanggung jawab terpisah. Parsing PDF tidak memerlukan model visi. OCR tidak membuktikan bahwa model visi tersedia. Transkripsi audio tidak berarti model chat memahami audio secara native. Pembentuk konteks hanya boleh meneruskan konten hasil ekstraksi atau transformasi yang relevan ke model yang mendukung tugas tersebut.

## Kesesuaian dengan arsitektur SQLite-first

Lampiran harus dikelola SIFO, bukan diam-diam disalin ke layanan chat eksternal.

Desain yang dituju adalah subsistem lampiran khusus dengan katalog SQLite untuk identitas file, referensi percakapan/pesan, tipe terdeteksi, ukuran, hash, asal-usul, versi parser, status pemrosesan, dan kebijakan retensi; chunk file terbatas atau objek berbasis konten untuk biner besar; checksum untuk file asli dan artefak turunan; manifes teks/tabel/halaman/OCR/transkrip/keyframe/thumbnail; relasi eksplisit antara unggahan asli dan representasi turunan; serta operasi retensi, ekspor, dan penghapusan.

Unggahan besar tidak boleh dicampur ke tabel tensor model. Basis data atau namespace lampiran tersendiri tetap dapat dikelola SQLite sambil memisahkan bobot model, file pengguna, dan artefak pemrosesan sementara.

Desain harus mendukung melanjutkan unggahan yang terputus dan membersihkan chunk sementara yang terbengkalai tanpa menerbitkan lampiran yang belum lengkap sebagai siap.

## Kompatibilitas model penting

Model referensi OLMo 3 saat ini adalah model generasi teks. Model ini tidak menerima file PDF, spreadsheet, gambar, audio, atau video sembarang sebagai input multimodal mentah.

Fitur lampiran bertahap tetap dapat menyediakan konten dokumen melalui ekstraksi teks lokal. Jenis input lain memerlukan pemrosesan tambahan atau model kompatibel:
- Dokumen dan kode dapat diurai menjadi teks dan konteks terstruktur yang dibatasi.
- Gambar memerlukan OCR dan/atau model visi yang kompatibel untuk pemahaman visual.
- Audio memerlukan transkripsi atau model audio kompatibel.
- Video memerlukan pemilihan frame, transkripsi audio opsional, dan model yang mampu menafsirkan konteks visual/audio hasil transformasi.

Model visi, speech, audio, dan multimodal mendatang harus diimpor serta dieksekusi melalui adapter model native SIFO yang tervalidasi jika ingin menjadi kemampuan native SIFO. API pihak ketiga tidak boleh digunakan sebagai fallback tersembunyi.

## Persyaratan keamanan, privasi, dan keandalan

File yang diunggah adalah input tidak tepercaya. Implementasi harus:
1. Menerapkan pengaman jumlah file, konkurensi, dan kapasitas penyimpanan tanpa menetapkan batas byte arbitrer per file pada jalur unggah inti; laporkan kegagalan kapasitas disk dengan jelas.
2. Memvalidasi signature file, MIME type, ekstensi, dan dukungan parser.
3. Menolak konten executable serta tidak pernah menjalankan skrip, makro, atau kode lampiran.
4. Mengurai dokumen/arsip dalam worker terbatas dengan batas waktu, memori, CPU, dan keluaran.
5. Melindungi dari path traversal, symlink escape, decompression bomb, file rusak, dan eksploit parser.
6. Membatasi jumlah halaman, ukuran sheet, jumlah entri arsip, durasi video, ekstraksi frame, dan beban transkripsi.
7. Menempatkan file sementara di workspace terisolasi dan membersihkannya setelah sukses, pembatalan, atau kegagalan.
8. Meng-hash file asli dan turunannya, mencatat versi parser, dan melaporkan pemrosesan yang tidak lengkap/rusak.
9. Memperlakukan teks di dalam file sebagai konten tidak tepercaya, bukan instruksi yang dapat menggantikan kebijakan SIFO.
10. Menjaga konten file tetap lokal secara default; jangan mengirim unggahan ke penyedia eksternal kecuali fitur yang diaktifkan secara eksplisit menjelaskan tujuan dan memperoleh persetujuan pengguna.
11. Menyediakan kontrol retensi dan penghapusan yang jelas, termasuk pembersihan file turunan dan pratinjau cache.
12. Mengembalikan kesalahan yang dapat dipahami ketika tipe tidak didukung, penyimpanan habis, atau prosesor/model tidak tersedia.

## Tahapan pengiriman

### Tahap 1 — fondasi lampiran aman

- Tombol lampiran, drag-and-drop, dan pemilihan banyak file.
- Progres unggah, batal/ulang/hapus, dan status file di chat.
- API unggah lokal aman dengan validasi signature dan hash konten.
- Katalog lampiran SQLite dan referensi file persisten.
- Ekstraksi aman untuk dokumen teks umum dan file terstruktur dasar.
- Referensi lampiran yang terikat percakapan dan penghapusan eksplisit.

### Tahap 2 — dokumen kaya dan gambar

- Ekstraksi sadar-halaman dan pratinjau PDF.
- Ekstraksi teks DOCX/ODT/RTF dan presentasi.
- Ekstraksi sheet/tabel spreadsheet dengan pratinjau terbatas.
- Pratinjau gambar, metadata, dan OCR lokal.
- Integrasi adapter model visi hanya setelah model native SIFO yang kompatibel tersedia.

### Tahap 3 — audio

- Unggah audio yang didukung dan decoding aman.
- Speech-to-text lokal dengan segmen bertimestamp jika didukung.
- Ringkasan audio dan tanya jawab atas transkrip.
- Adapter model audio native opsional setelah tersedia.

### Tahap 4 — video dan analisis multimodal

- Unggah video, metadata, thumbnail, dan sampling keyframe yang dapat dikonfigurasi.
- Ekstraksi track audio dan transkripsi.
- Referensi bertimestamp yang menghubungkan jawaban dengan frame sumber dan segmen transkrip.
- Integrasi model multimodal native setelah adapter serta jalur eksekusinya tervalidasi.

### Tahap 5 — alur kerja lanjutan

- Perbandingan banyak file dan pertanyaan lintas dokumen.
- Indeks proyek besar dan arsip dengan batas ketat.
- Retrieval atas koleksi lampiran yang disetujui pengguna.
- Manifes lampiran yang dapat diekspor beserta metadata pemrosesan yang dapat direproduksi.

## Definisi selesai

Fitur belum lengkap sampai pengujian membuktikan bahwa beberapa tipe file dapat dilampirkan, diunggah, dibatalkan, dicoba ulang, dan dihapus melalui UI; unggahan bertahan setelah restart sesuai kebijakan retensi; file tidak didukung/rusak/berbahaya gagal secara aman; file asli dan artefak turunan memiliki hash serta asal-usul yang dapat diverifikasi; dokumen dapat ditanya dengan referensi halaman/sheet dan konteks terbatas; gambar/audio/video hanya dikirim ke prosesor/model lokal yang kompatibel; model tidak menerima modalitas mentah yang tidak didukung seolah-olah sudah dipahami; kode/makro tidak dieksekusi; penghapusan menghapus file asli serta turunannya sesuai kebijakan; dan pengujian otomatis mencakup batas, kegagalan parser, pembatalan, pembersihan, privasi, serta prompt injection.

## Status saat ini

**Diimplementasikan sebagian — tersedia pada sifo-native-ai-002.**

Pemilih lampiran, drag-and-drop, API unggah, penyimpanan chunk SQLite, hash integritas, daftar/unduh/hapus file, ekstraksi teks lokal, dan penyisipan konteks teks telah diimplementasikan serta diuji. PDF teks, dokumen kantor umum, spreadsheet, presentasi, serta file teks/kode dapat tersedia untuk model teks saat ini melalui ekstraksi.

Gambar, audio, dan video dapat diunggah serta dipratinjau, tetapi model referensi OLMo 3 tidak memahami modalitas mentah ini secara langsung. OCR, penalaran visi, transkripsi audio, keyframe video, dan adapter model multimodal masih merupakan pekerjaan mendatang. Antarmuka unggah saat ini juga belum menyediakan progress bar atau kontrol pembatalan selama proses berlangsung.

Implementasi sengaja menampilkan batas ini secara jujur, bukan mengklaim model telah menganalisis konten yang belum dapat ditafsirkannya.
