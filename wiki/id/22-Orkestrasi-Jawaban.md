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

Biografi tokoh publik yang substantif menggunakan tata letak WikiPro yang stabil: judul dengan nama kanonis, lead singkat yang menjelaskan identitas, tabel fakta ringkas, lalu bagian berurutan tentang latar belakang, karier, karya atau kontribusi utama, serta pengaruh atau warisan. Tabel hanya memuat fakta yang didukung referensi yang benar-benar diambil. Tanggal, afiliasi, penghargaan, atau informasi lain yang tidak diketahui dihilangkan, bukan ditebak. Jawaban singkat dan format khusus yang diminta pengguna tetap diprioritaskan.

Audit format setelah generasi memeriksa judul, tabel Markdown, struktur bagian, dan code fence. Jika biografi dengan sumber tidak mengikuti struktur WikiPro atau hanya berisi permintaan maaf/jawaban tidak lengkap, bridge melakukan satu retry terkontrol. Jika retry tetap gagal, fallback ekstraktif yang konservatif hanya tersedia ketika ekstrak Wikipedia yang relevan benar-benar berhasil diambil. Dengan demikian tata letak menjadi konsisten tanpa mengklaim bahwa audit format membuktikan kebenaran faktual.


## Daftar isi WikiPro untuk artikel referensi panjang

Artikel WikiPro yang substantif menempatkan daftar isi ringkas dua kolom di kanan atas, setelah lead dan tabel fakta. Setiap entri menaut ke heading bagian yang benar-benar ada, dengan tiga hingga enam entri yang berguna. Pada layar sempit, blok berubah menjadi lebar penuh di atas bagian pertama. Jawaban singkat, terjemahan, draft siap salin, kode saja, dan format eksplisit dari pengguna tetap dikecualikan. Audit struktur memeriksa heading dan anchor saja; audit tidak membuktikan akurasi faktual.
