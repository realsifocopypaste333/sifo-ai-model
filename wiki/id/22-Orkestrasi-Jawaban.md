# Orkestrasi Jawaban SIFO

Native Chat SIFO menggunakan lapisan orkestrasi jawaban khusus untuk menentukan **bagaimana sebuah pertanyaan harus dijawab** sebelum model menghasilkan respons. Fitur ini melengkapi, tetapi tidak menggantikan, perencanaan tindakan repositori SQLite-Git atau Knowledge Memory.

## Keluarga pertanyaan

Katalog saat ini mengenali enam belas keluarga:

- Orang dan biografi.
- Tempat dan lokasi.
- Mengapa / sebab dan mekanisme.
- Pemrograman dan rekayasa perangkat lunak.
- Troubleshooting dan diagnosis.
- Cara melakukan dan prosedur.
- Perbandingan dan trade-off.
- Rekomendasi dan dukungan keputusan.
- Definisi dan konsep.
- Ringkasan dan sintesis.
- Analisis dan evaluasi.
- Matematika dan perhitungan.
- Terjemahan dan lokalisasi.
- Penulisan dan penyusunan draft.
- Karya kreatif dan ideasi.
- Pertanyaan faktual umum.

Pola bahasa Inggris dan Indonesia tersedia. Sinyal yang lebih spesifik, seperti kode pemrograman atau gejala troubleshooting, diprioritaskan daripada frasa pertanyaan yang terlalu umum. Pertanyaan lanjutan yang singkat dapat mewarisi keluarga pertanyaan pengguna sebelumnya ketika kata ganti dan rujukannya menunjukkan konteks dengan jelas.

## Blueprint jawaban profesional yang komposisional

Setiap keluarga dikombinasikan dengan pilihan kompatibel untuk kedalaman, audiens, nada, struktur, contoh, bukti, pembuka, penutup, lensa penalaran, gaya interaksi, dan register bahasa.

Katalog variasi bersama pada versi ini memiliki batas atas teoritis lebih dari 4,8 miliar kombinasi keluarga dan variasi. Kombinasi tersebut disusun saat runtime; proyek tidak menyimpan miliaran template lengkap. Angka ini bukan skor kualitas, dan kombinasi yang tidak kompatibel dibatasi berdasarkan keluarga serta permintaan.

Router menyesuaikan pilihan dengan pertanyaan. Contohnya, pertanyaan pemrograman mengutamakan lensa implementasi teknis dan contoh verifikasi; pertanyaan biografi mengutamakan identitas serta kronologi; pertanyaan sebab mengutamakan penalaran kausal; pertanyaan prosedural mengutamakan langkah berurutan.

## Pembagian SQLite-Git

- Git mengelola versi katalog, pola pertanyaan, blueprint, dimensi variasi, pengujian, dan dokumentasi.
- SQLite menyimpan katalog terpasang, route terpilih, variasi, estimasi confidence, status follow-up, dan timestamp.
- Native Chat menambahkan blueprint ke system context sebelum inferensi.
- Knowledge Memory secara terpisah mengambil referensi Wiki/Wikipedia, dokumen, atau percakapan yang telah ditinjau ketika diaktifkan.

Catatan route menyimpan fingerprint pertanyaan SHA-256, bukan teks mentah pertanyaan. Data runtime disimpan dalam database orkestrasi lokal yang sudah ada menggunakan tabel khusus dengan awalan answer.

Endpoint lokal hanya-baca **GET /api/answer-orchestration** mengembalikan agregat jumlah route, jumlah intent, ukuran opsi dimensi variasi, dan versi katalog. Respons chat juga menyertakan metadata route; web chat menampilkan label strategi terpilih.

## Keamanan dan batasan

Orkestrasi jawaban adalah planner respons, bukan eksekutor tindakan. Fitur ini tidak memberikan akses model ke shell arbitrer, penulisan Git, penulisan SQL, atau filesystem tanpa batas. Fitur ini tidak melatih bobot model dan tidak otomatis menyimpan percakapan sebagai data training. Model tetap bertanggung jawab atas akurasi fakta, penggunaan sumber, dan pengungkapan ketidakpastian yang tepat; confidence route merupakan estimasi heuristik, bukan probabilitas yang telah dikalibrasi.

Lihat [panduan implementasi](../../docs/id/ANSWER-ORCHESTRATION.md) untuk katalog lengkap, model kombinasi, tabel SQLite, privasi, integrasi, dan kebutuhan evaluasi selanjutnya.


## Koordinasi berbasis bukti

Koordinator memeriksa Knowledge Memory lokal sebelum mempertimbangkan riset web publik. Pertanyaan yang membutuhkan informasi terkini, permintaan sumber eksplisit, dan pertanyaan riset dengan cakupan lokal lemah dapat memicu pencarian yang dibatasi. Data pemrograman dan troubleshooting tetap lokal secara default; query yang menyerupai kredensial tidak dikirim ke pencarian publik.

Ketika bukti web dibutuhkan, Native Chat memakai satu query terbatas (Wikipedia dan indeks web secara paralel untuk orang dan tempat), menyimpan maksimal enam hasil, serta dapat membaca hingga dua halaman publik asli ketika cuplikan belum memadai. Pembacaan halaman memvalidasi URL, membatasi ukuran 1 MB dan timeout lima detik. Cuplikan pencarian dibedakan secara eksplisit dari ekstraksi halaman terbatas; keduanya tidak dianggap sebagai kebenaran yang dijamin.

Perhitungan cakupan bukti merupakan heuristik leksikal untuk routing, bukan skor confidence terkalibrasi atau verifikasi fakta. Ketika bukti tidak tersedia atau saling bertentangan, SIFO harus memberi kualifikasi pada jawabannya, bukan mengarang kutipan atau detail.

## Feedback dan pembelajaran yang ditinjau

Pengguna dapat memberi rating Helpful atau Needs improvement pada jawaban yang selesai. SQLite menyimpan route ID, hasil rating, dan tag tetap, bukan komentar bebas tambahan. Feedback agregat dapat menandai keluarga pertanyaan untuk ditinjau manusia setelah melewati ambang sampel minimum. Feedback tidak otomatis mengubah strategi atau melatih model.

Peningkatan memakai QA pipeline yang sudah ada: periksa kegagalan, kurasi contoh yang telah dikoreksi, setujui, ekspor data training/evaluation deterministik, lalu evaluasi adapter menggunakan contoh held-out. Materi pencarian baru tidak dipromosikan ke Knowledge Memory tepercaya tanpa persetujuan dan review eksplisit.

Endpoint status koordinator yang hanya-baca juga melaporkan pencarian web, halaman terbatas yang dibaca, feedback, dan keluarga yang ditandai untuk review.


Kebijakan web mempertahankan sapaan, pesan percakapan singkat, pertanyaan identitas asisten, pertanyaan lokasi pribadi, permintaan yang menyerupai kredensial, dan pertanyaan memori personal agar tetap lokal. Batasan ini mengurangi lalu lintas jaringan yang tidak perlu serta menghindari pengiriman konteks pribadi ke pencarian publik.


Koordinator memberi label timestamp revisi Wikipedia sebagai tanggal terakhir diperbarui, bukan tanggal publikasi. Jumlah keragaman domain tidak membuktikan bahwa sumber independen secara editorial. Antrean review di Settings dapat merekomendasikan keluarga pertanyaan maupun pilihan variasi tertentu untuk evaluasi manusia; sistem tidak pernah mengubah katalog atau melatih model secara otomatis.


## Profil biografi WikiPro

Route biografi tokoh publik yang substantif menggunakan bentuk profil WikiPro: satu judul kanonis, lead identifikasi, tabel fakta dua kolom, empat bagian biografi secara berurutan (latar belakang, karier, karya/kontribusi utama, serta pengaruh/warisan), dan bagian akhir Sources and limitations. TOC menautkan setiap H2. Fakta dan sitasi bergantung pada bukti yang benar-benar diambil; tanggal, afiliasi, penghargaan, dan informasi yang tidak diketahui tidak boleh ditebak. Jawaban percakapan singkat dan format non-artikel yang diminta secara eksplisit tetap terpisah dari route artikel.

Bridge native mengaudit jawaban yang selesai. Token streaming diteruskan segera dan tidak ditahan untuk retry format; hasil audit dikembalikan ketika stream selesai. Penulisan ulang nonaktif secara default. Fitur ini hanya dapat diaktifkan untuk permintaan non-streaming `/api/chat` atau `/api/generate` dengan route WikiPro melalui `SIFO_WIKIPRO_AUTO_RETRY=1` (juga menerima `true`, `yes`, atau `on`). Bridge lalu mengizinkan satu penulisan ulang penuh setelah audit gagal. Jika retry juga gagal, permintaan mengembalikan error. Jalur retry saat ini tidak otomatis mengganti jawaban gagal dengan respons ekstraktif Wikipedia atau artikel sintetis. Audit memeriksa struktur, bukan akurasi faktual atau dukungan sitasi.

## Daftar isi WikiPro untuk artikel referensi

Setiap H2 dalam artikel WikiPro yang dikenali dimasukkan ke TOC dua kolom sesuai urutan artikel; renderer tidak membatasi TOC menjadi tiga sampai enam entri. Anchor menggunakan normalisasi Unicode NFKC dan huruf kecil, mempertahankan huruf/angka Unicode beserta underscore, spasi, dan tanda hubung, menghapus tanda baca, mengubah spasi menjadi tanda hubung, serta menggunakan `section` jika tidak ada karakter yang tersisa. ID duplikat mendapat akhiran `-1`, `-2`, dan seterusnya. Python, audit native, dan renderer browser diuji terhadap kasus Unicode dan heading duplikat yang selaras.

Ketika mengenali artikel WikiPro, Web Chat dapat membangun ulang TOC yang hilang, malformed, tidak lengkap, atau salah urutan dari H2 yang benar-benar ada. Perbaikan ini hanya untuk tampilan: Markdown asli percakapan tetap tidak berubah. Jawaban umum dan konten yang gagal dikenali tidak diperbaiki. Pada layar lebar TOC mengambang di kanan; pada lebar 640 px atau kurang TOC menjadi selebar penuh di atas bagian artikel. Validasi struktur tidak membuktikan akurasi faktual.

## Jawaban cepat dengan kualitas WikiPro

Perilaku default Native Chat adalah **cepat dan langsung terlebih dahulu, lalu terperinci ketika pertanyaan memang membutuhkannya**. Kalimat pembuka harus menjawab pertanyaan terbaru, bukan memperkenalkan pengantar panjang atau menceritakan perencanaan internal.

- Fakta dan definisi sederhana: jawaban ringkas, diikuti konteks yang benar-benar diperlukan.
- Pertanyaan pengetahuan substantif: artikel referensi WikiPro profesional dengan lead yang jelas, ikhtisar berguna, bagian terstruktur, serta sumber dan batasan.
- Pertanyaan terkini atau diperdebatkan: ringkasan langsung yang didukung bukti bertanggal dan benar-benar diambil, dengan kualifikasi yang jelas.
- Pemrograman dan troubleshooting: diagnosis atau implementasi konkret terlebih dahulu, kemudian langkah verifikasi dan pernyataan jujur tentang apa yang sudah atau belum diuji.
- Pertanyaan lanjutan: pertahankan topik aktif dan konteks proyek yang sudah diketahui; jangan meminta pengguna mengulangi informasi yang masih tersedia.

Pencarian adalah alat untuk memperoleh bukti, bukan ritual. Gunakan pengetahuan lokal yang telah ditinjau terlebih dahulu ketika diaktifkan, dan gunakan riset web terbatas ketika kebaruan, permintaan sumber eksplisit, atau cakupan lokal yang lemah membuatnya perlu. Jangan menunda jawaban sederhana dengan pencarian yang tidak diperlukan. Jangan pernah mengarang kutipan atau menyiratkan bahwa cuplikan/halaman telah diperiksa jika kenyataannya tidak.

Model harus membedakan fakta, interpretasi, dan ketidakpastian. Jika hanya sebagian jawaban yang didukung, segera berikan bagian tersebut dan tunjukkan celah bukti secara tepat. Sesuaikan bahasa dan kedalaman dengan permintaan pengguna. Format artikel WikiPro berlaku untuk artikel referensi substantif, bukan untuk balasan percakapan singkat, terjemahan, output kode saja, perhitungan, atau draft siap salin.

Evaluasi performa harus mengukur waktu hingga jawaban berguna pertama dan latensi dari awal hingga akhir secara terpisah dari latensi routing sebelum inferensi, bersama akurasi faktual, integritas sumber, relevansi, kelengkapan, kualitas bahasa, dan kepatuhan format. Ini adalah target dan kontrak penerimaan yang terdokumentasi, bukan klaim bahwa seluruh target sudah tercapai.
