# Orkestrasi Jawaban SQLite-Git SIFO

## Tujuan

Native Chat SIFO menggunakan subsistem orkestrasi jawaban khusus untuk memilih strategi respons sebelum inferensi model. Sistem mengenali keluarga pertanyaan, memuat strategi yang versinya dikelola Git, menyusun blueprint dari dimensi variasi yang kompatibel, lalu mencatat keputusan routing di SQLite dengan meminimalkan data pribadi.

Subsistem ini terpisah dari planner tindakan Git yang sudah ada. Orkestrasi jawaban tidak melakukan stage file, membuat branch, commit perubahan, menjalankan shell, atau mengeksekusi tindakan buatan model.

## Arsitektur: Git mengelola versi kebijakan; SQLite mencatat keputusan runtime

- **Git** mengelola versi katalog intent, pola pertanyaan, blueprint respons, dimensi variasi, pengujian, dan dokumentasi.
- **SQLite** menyimpan katalog terpasang, versi skema/katalog, intent terpilih, pilihan variasi, estimasi confidence, penanda pertanyaan lanjutan, dan timestamp.
- **Native Chat** memasukkan blueprint terpilih ke system context sebelum inferensi.
- **Knowledge Memory** tetap menjadi layanan retrieval terpisah. Layanan ini menyediakan referensi Wiki/Wikipedia, dokumen, dan percakapan yang telah ditinjau ketika retrieval diaktifkan. Orkestrasi jawaban mengatur cara menjawab; Knowledge Memory menyediakan bukti yang relevan.

Database routing menggunakan file yang sudah dipakai orkestrasi utama, yaitu **~/.local/share/sifo/orchestration.sqlite3** atau **$SIFO_HOME/orchestration.sqlite3**. Subsistem memakai tabel tersendiri dengan awalan **answer_**; tabel repositori, task, dan audit Git yang sudah ada tidak digantikan.

## Keluarga pertanyaan

Versi sekarang menyediakan enam belas keluarga strategi:

| Keluarga | Bentuk jawaban utama |
|---|---|
| Orang | Identitas, biografi, peran, kontribusi, kronologi |
| Tempat | Konteks geografis, orientasi, akses jika terverifikasi |
| Sebab / mengapa | Jawaban langsung, penyebab utama, faktor pendukung, mekanisme |
| Pemrograman | Kebutuhan, implementasi, kode, error, pengujian |
| Troubleshooting | Gejala, diagnosis, pemeriksaan aman, perbaikan reversibel, verifikasi |
| Cara melakukan | Prasyarat, langkah berurutan, hasil, pemulihan |
| Perbandingan | Kriteria, perbandingan setara, trade-off |
| Rekomendasi | Batasan, shortlist, kecocokan, risiko, pilihan bersyarat |
| Definisi | Definisi sederhana, mekanisme, contoh, pembedaan konsep |
| Ringkasan | Gagasan inti, poin utama, kualifikasi, panjang sesuai permintaan |
| Analisis | Bukti, asumsi, alternatif, implikasi |
| Matematika | Hasil, satuan, rumus, perhitungan bertahap |
| Terjemahan | Terjemahan yang menjaga makna dan lokalisasi |
| Penulisan | Draft siap pakai, audiens, nada, placeholder |
| Kreatif | Brief, genre, batasan, materi orisinal yang koheren |
| Faktual | Jawaban langsung, konteks relevan, ketidakpastian |

Aturan klasifikasi memahami frasa bahasa Inggris dan Indonesia. Petunjuk pemrograman dan troubleshooting yang lebih spesifik diprioritaskan dibanding pola pertanyaan yang terlalu umum. Pertanyaan lanjutan dapat memakai ulang keluarga pertanyaan pengguna sebelumnya ketika pertanyaan terbaru berisi kata ganti atau rujukan konteks yang jelas.

Nilai confidence merupakan estimasi routing, bukan probabilitas yang telah dikalibrasi. Pertanyaan ambigu atau dengan confidence rendah harus dijawab dengan hati-hati atau diklarifikasi oleh model, bukan dipaksakan masuk ke kategori yang tidak sesuai.

## Variasi jawaban komposisional

Sistem ini tidak membuat atau menyimpan miliaran template lengkap. Sistem menyusun satu blueprint saat permintaan diproses dari dimensi respons:

- Kedalaman: singkat, seimbang, terperinci, pembahasan mendalam, ahli, tutorial, eksekutif.
- Audiens: umum, pemula, pelajar, profesional, spesialis, pengembang, eksekutif.
- Nada: netral, analitis, pengajar, teknis, empatik, hati-hati, ringkas.
- Struktur: jawaban langsung, profil, kronologi, rantai sebab, langkah, perbandingan, FAQ, panduan keputusan, serta struktur khusus setiap keluarga.
- Contoh: tanpa contoh, contoh singkat, praktis, worked example, atau beberapa contoh.
- Bukti: sumber terlebih dahulu, fakta dan kualifikasi, bukti perbandingan, ketidakpastian, sadar-kutipan.
- Pembuka dan penutup: variasi cara memulai jawaban dan mengakhirinya dengan kesimpulan, langkah berikutnya, batasan, checklist, atau aturan keputusan.
- Lensa penalaran: kronologi, sebab-akibat, mekanisme, trade-off, kualitas bukti, implementasi, atau konsep.
- Interaksi dan register bahasa: menjawab langsung, mempertahankan konteks lanjutan, memverifikasi langkah, dan mengikuti bahasa pengguna.

Katalog dimensi bersama memiliki batas atas teoritis Cartesian lebih dari **4,8 miliar kombinasi keluarga dan variasi** pada versi ini. Angka tersebut merupakan ruang desain teoritis, bukan 4,8 miliar template yang ditulis manual, bukan klaim bahwa semua kombinasi berguna, dan bukan jaminan kualitas jawaban. Router membatasi pilihan sesuai keluarga pertanyaan dan petunjuk dalam permintaan. Dimensi serta opsi kompatibel baru dapat ditambahkan melalui perubahan Git yang ditinjau.

## Alur Native Chat

1. Menerima percakapan dan mengenali pertanyaan pengguna terbaru.
2. Memeriksa pesan pengguna sebelumnya untuk konteks pertanyaan lanjutan.
3. Mengklasifikasikan pertanyaan ke keluarga strategi.
4. Memilih struktur khusus keluarga dan dimensi komposisi yang kompatibel.
5. Menyimpan event routing dan pilihan variasi ke SQLite.
6. Memasukkan blueprint ke system context model native.
7. Mengambil pengetahuan tersimpan yang relevan secara terpisah jika pengaturan memori pengguna mengizinkannya.
8. Menghasilkan jawaban, merender Markdown, dan menampilkan label strategi terpilih.
9. Mengembalikan metadata route bersama respons chat untuk observabilitas.

Metadata route mencakup intent, label, estimasi confidence, penanda pertanyaan lanjutan, variasi terpilih, dan jumlah kombinasi teoritis.

## Tabel SQLite dan privasi

- **answer_orchestration_meta**: versi skema dan katalog.
- **answer_intents**: definisi keluarga respons yang terpasang.
- **answer_variation_axes**: pilihan komposisi yang terpasang.
- **answer_route_events**: ID route, SHA-256 query, intent, confidence, variasi terpilih, bahasa, penanda follow-up, dan timestamp.

Router jawaban sengaja menyimpan fingerprint SHA-256 pertanyaan, bukan teks mentahnya. Riwayat chat browser dan Knowledge Memory yang disimpan secara eksplisit tetap mempunyai penyimpanan serta kontrol persetujuan masing-masing.

Endpoint hanya-baca **GET /api/answer-orchestration** menyediakan jumlah route, jumlah per intent, jumlah opsi setiap dimensi, dan versi katalog. Endpoint tersebut tidak mengembalikan pertanyaan pengguna.

## Batas kualitas dan keamanan

- Blueprint terpilih adalah panduan, bukan pengganti penalaran model atau pemeriksaan fakta.
- Model harus menjawab dalam bahasa pengguna dan tidak boleh menampilkan label strategi internal atau metadata route seolah-olah bagian dari jawaban.
- Sumber tersimpan tetap merupakan bahan referensi. Kutip hanya judul dan URL sumber persis yang diberikan retrieval; jangan mengarang provenance.
- Jawaban pemrograman tidak boleh mengklaim kode sudah dieksekusi jika tidak ada hasil eksekusi nyata.
- Fakta terkini tentang tempat, bisnis, hukum, harga, dan jadwal tetap membutuhkan sumber mutakhir.
- Router tidak memberikan kewenangan shell, penulisan Git, penulisan SQL, atau akses filesystem tanpa batas.
- Pencatatan route tidak melatih bobot model dan tidak mengubah teks chat menjadi data training.
- Jika database orkestrasi jawaban tidak tersedia, Native Chat tetap berjalan menggunakan panduan dasar chat dan tidak menggagalkan seluruh permintaan.

## Batasan dan pengembangan berikutnya

Router awal ini menggunakan pola versi-terkendali dan katalog komposisi terbatas. Sistem ini belum menjadi classifier semantik yang dilatih, model confidence terkalibrasi, atau mesin kebijakan yang memperbaiki dirinya sendiri secara otomatis. Peningkatan selanjutnya perlu didorong oleh contoh yang dievaluasi dan disetujui: ukur akurasi intent, akurasi penggunaan sumber, faktualitas, kegunaan, kualitas bahasa, dan perilaku refusal/clarification per keluarga sebelum mempromosikan versi katalog.

Jumlah kombinasi teoritis tidak boleh dipakai sebagai ukuran kualitas. Kualitas berasal dari strategi yang kompatibel, evaluasi, integritas sumber, serta umpan balik yang ditinjau manusia.
