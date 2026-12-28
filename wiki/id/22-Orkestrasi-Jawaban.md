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
