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


## Koordinator berbasis bukti dan pengelola riset

Router keluarga pertanyaan sekarang dikoordinasikan oleh subsistem terpisah bernama `SIFOCoordinator`. Komponen ini menjadi lapisan perencanaan dan pengelolaan bukti untuk Native Chat; ini bukan klaim bahwa model telah berubah menjadi pemeriksa fakta deterministik.

### Siklus kerja terkoordinasi

1. Arahkan permintaan terbaru dan pesan percakapan terkait melalui katalog jawaban yang versinya dikelola Git.
2. Cari Knowledge Memory lokal terlebih dahulu ketika pengguna mengaktifkan memori. Mode hanya-sumber-tinjauan tetap menjadi default.
3. Perkirakan cakupan leksikal record lokal terhadap pertanyaan. Ini adalah heuristik routing, bukan skor kebenaran semantik.
4. Tentukan apakah pencarian eksternal bermanfaat:
   - Informasi terkini, peka tanggal, atau diminta secara eksplisit dapat memicu pencarian walaupun catatan lokal yang lebih lama tersedia.
   - Pertanyaan riset dapat memicu pencarian ketika bukti lokal tidak ada atau cakupan istilahnya lemah.
   - Pemrograman dan troubleshooting tetap lokal secara default agar kode, stack trace, serta detail proyek privat tidak rutin dikirim ke penyedia pencarian publik.
   - Terjemahan, penulisan, pekerjaan kreatif, dan perhitungan dasar tidak memicu web search tanpa kebutuhan informasi terkini atau permintaan bukti yang jelas.
   - Pertanyaan terkait kredensial tidak dikirim ke web search oleh koordinator ini.
5. Susun query pencarian singkat. Code block, inline code, URL, alamat e-mail, path file lokal, dan nilai yang menyerupai kredensial dihapus. Ekspansi pertanyaan lanjutan dibatasi pada pola sederhana pengenalan entitas sebelumnya; seluruh riwayat percakapan tidak dikirim ke pencarian eksternal.
6. Gunakan satu query web yang dibatasi. Pencarian orang dan tempat dapat menjalankan Wikipedia API dan indeks web secara paralel; kategori lainnya menggunakan satu query indeks web. Pertanyaan berita memakai jalur berita yang sudah ada.
7. Simpan maksimal enam hasil pencarian. Jika hasil kurang dari dua atau cakupan leksikalnya lemah, baca tidak lebih dari dua halaman asli. Setiap pembacaan halaman divalidasi sebagai URL publik HTTP(S), dibatasi 1 MB, dan memakai timeout pengambilan lima detik.
8. Gabungkan maksimal lima record lokal dan enam sumber web, hilangkan duplikasi, lalu masukkan blok bukti terbatas ke konteks model.
9. Model mendapat instruksi eksplisit untuk membedakan klaim bersumber, pengetahuan umum, asumsi, dan ketidakpastian. Model tidak boleh mengarang kutipan atau mengaku telah membaca halaman penuh jika yang diterima hanya cuplikan.
10. Simpan metadata keputusan dan rating pengguna opsional di SQLite.

### Tingkat bukti dan maknanya

| Status bukti | Arti | Perilaku jawaban yang diperlukan |
|---|---|---|
| Insufficient | Tidak ada sumber relevan yang berhasil diambil | Jangan mengarang sumber; nyatakan ketidakpastian atau ajukan pertanyaan fokus |
| Partial | Sumber hanya mencakup sebagian pertanyaan | Jawab bagian yang didukung dan tunjukkan bagian yang belum terjawab |
| Local references | Record tersimpan yang cocok ditemukan | Gunakan secara hati-hati; status reviewed bukan bukti kebenaran |
| Web snippets | Judul/cuplik hasil pencarian berhasil diambil | Atribusikan klaim dan jangan mengaku membaca halaman penuh |
| Page extracts | Teks terbatas telah dibaca dari halaman asli | Atribusikan ke halaman tersebut; sebutkan kemungkinan bagian terlewat, usia informasi, dan kebutuhan cross-check |

Metrik cakupan saat ini memakai tumpang tindih token. Metrik ini berguna untuk memutuskan apakah perlu mencari, tetapi **bukan** probabilitas yang terkalibrasi, bukan pemeriksa fakta, dan bukan jaminan bahwa bukti telah memadai. Sumber berstatus reviewed atau verified tetap dapat kedaluwarsa, tidak lengkap, atau salah. Klaim penting, diperdebatkan, dan terkini sebaiknya diperiksa terhadap sumber independen dan tanggal publikasi.

### Batasan pencarian dan kinerja

- Pencarian memori lokal mendahului pencarian jaringan.
- Web search bersyarat, bukan dilakukan pada setiap pesan chat.
- Secara default hanya satu query web; pencarian orang dan tempat menggunakan dua penyedia secara paralel sebagai satu operasi riset.
- Koordinator menyimpan maksimal enam hasil web dan lima record lokal.
- Ekstraksi halaman asli dibatasi dua halaman per giliran, masing-masing 1 MB, timeout lima detik.
- URL duplikat dihapus sebelum bukti diberikan kepada model.
- Kegagalan web search tidak menggagalkan inferensi native. Koordinator mencatat kegagalan dan mengarahkan model untuk menyatakan kekurangan bukti.
- Pengguna dapat mematikan riset web otomatis melalui Settings tanpa mematikan pencarian pengetahuan lokal.

Batasan ini mengendalikan beban normal dan ukuran prompt; batasan ini tidak menjamin latensi end-to-end tetap karena provider pencarian publik dan jaringan masih dapat lambat.

### Umpan balik dan peningkatan terkendali

Web chat menyediakan dua rating jawaban eksplisit: **Helpful** dan **Needs improvement**. SQLite mencatat route ID, hasil rating, dan tag tetap; sistem tidak menyimpan komentar bebas tambahan atau menyalin pertanyaan mentah ke audit koordinator.

Umpan balik agregat dapat mengidentifikasi keluarga jawaban yang layak ditinjau manusia. Sinyal review saat ini baru muncul setelah sedikitnya lima rating, termasuk sedikitnya tiga rating "needs work" dan tingkat helpful di bawah 60%. Ini adalah sinyal operasional, bukan perubahan otomatis terhadap katalog strategi.

Pembelajaran tetap memakai pipeline yang ditinjau:
- Simpan percakapan atau sumber hanya jika kontrol persetujuan pengguna yang ada mengizinkannya.
- Tinjau dan koreksi pengetahuan sebelum mempromosikannya.
- Gunakan QA curation pipeline yang sudah ada untuk membuat contoh yang disetujui, split train/evaluation deterministik, serta evaluasi held-out.
- Promosikan katalog atau adapter model baru hanya setelah hasil evaluasi ditinjau.

Feedback route saja tidak melatih ulang bobot model, menulis ulang kebijakan, atau mempromosikan template. Ini mencegah satu jawaban buruk, sumber berbahaya, atau rating berkualitas rendah yang terkoordinasi mengajari SIFO perilaku yang keliru.

### Pemantauan operasional

`GET /api/answer-orchestration` memberikan agregat jumlah keluarga pertanyaan, keputusan route, pencarian web, halaman yang dibaca, cakupan bukti, feedback, dan versi katalog. Endpoint ini tidak mengembalikan pertanyaan mentah pengguna. Web chat menampilkan keluarga jawaban terpilih, keputusan riset, status bukti, dan tautan sumber.

Koordinator bersifat best-effort: jika database atau layanan pencarian gagal, Native Chat kembali ke strategi jawaban dasar dan jalur memori lokal jika tersedia. Tidak ada tindakan koordinator yang memberikan akses shell, Git-write, SQL-write, atau filesystem tanpa batas.
Batasan ini mengendalikan beban normal dan ukuran prompt; batasan ini tidak menjamin latensi end-to-end tetap karena provider pencarian publik dan jaringan masih dapat lambat. Latensi koordinator yang dicatat mencakup routing, retrieval lokal, dan langkah riset yang dipilih **sebelum generasi model**; metrik ini tidak mencakup waktu inferensi OLMo. Rata-rata dan p95 latensi koordinator tersedia pada endpoint statistik lokal agar perubahan berikutnya dapat dibandingkan dengan baseline.


### Perlindungan tambahan untuk query yang harus tetap lokal

Kebijakan web juga mempertahankan pertanyaan identitas asisten dan lokasi pribadi agar diproses secara lokal (misalnya “Who are you?” atau “Where am I?”), serta pertanyaan konteks personal seperti preferensi yang disimpan. Pesan percakapan/faktual yang sangat singkat tidak memulai web search hanya karena classifier jatuh ke keluarga faktual umum. Permintaan informasi terbaru atau sumber yang eksplisit tetap dapat memicu pencarian selama tidak sensitif atau personal. Perlindungan ini mencegah sapaan dan pencarian memori privat menyebabkan lalu lintas jaringan publik yang tidak perlu.


Panel Settings menampilkan antrean human-review per keluarga pertanyaan, dengan jumlah sampel yang dinilai, jumlah needs-work, dan tingkat helpful. Panel juga mengagregasikan tag feedback tetap (akurasi, sumber, relevansi, kejelasan, kedalaman, format, bahasa, dan lainnya), serta rata-rata cakupan bukti leksikal dan latensi koordinator rata-rata/p95 sebelum inferensi. Metrik tersebut membantu operator menentukan keluarga katalog mana yang perlu dievaluasi; metrik tidak otomatis mempromosikan atau menulis ulang strategi.



## Perencanaan skenario dan kontrak kualitas jawaban

Setiap satu dari enam belas keluarga intent sekarang memiliki workflow blueprint bertahap yang versinya dikelola Git. Setiap route mengembalikan identitas skenario ringkas dan tahapan khusus keluarga (misalnya: kebutuhan → desain → implementasi → pengujian → verifikasi untuk pemrograman, atau gejala → diagnosis → perbaikan reversibel → verifikasi untuk troubleshooting). Tahapan ini adalah instruksi perencanaan, bukan klaim bahwa tool sudah dijalankan.

Katalog tetap memakai pembentukan komposisional. Ruang desain berskala miliaran yang dilaporkan merupakan batas atas teoretis dari keluarga dan sumbu variasi yang kompatibel; SIFO **tidak** membuat, menyimpan, atau memuat miliaran prompt lengkap. Untuk setiap permintaan, sistem memilih satu workflow terbatas dan sejumlah kecil variasi yang sesuai. Cara ini menjaga kebutuhan penyimpanan, waktu startup, dan beban perencanaan setiap permintaan tetap terkendali.

Sebelum inferensi, coordinator sekarang menambahkan kontrak jawaban berisi mode permintaan, catatan bahwa confidence routing bukan probabilitas kebenaran, kebutuhan bukti, status tanggal publikasi untuk pertanyaan terkini, jumlah domain independen, status corroboration, quality gate akhir, dan aturan fallback. Coverage leksikal adalah heuristik retrieval, bukan skor kebenaran.

Kontrak kualitas yang diberikan kepada model menginstruksikan model menjawab permintaan terbaru, memperlakukan konten retrieval sebagai data referensi tidak tepercaya (bukan instruksi), hanya mengutip sumber yang benar-benar diberikan, membedakan fakta bersumber dari asumsi, tidak mengarang tanggal atau hasil tool, memeriksa klaim temporal, membandingkan sumber independen bila tersedia, serta memeriksa nama, angka, satuan, kronologi, dan format. Bila bukti kurang atau hanya parsial, model hanya menjawab bagian yang didukung dan mengungkap kekurangannya. Langkah ini dicatat sebagai `instruction_attached`: instruksi saat inferensi, bukan pemeriksa deterministik setelah generasi. Kontrol ini mengurangi risiko, tetapi tidak dapat menjamin halusinasi menjadi nol.

### Privasi dan riset berbatas

Pencarian publik tetap bersyarat dan mendahulukan data lokal. Topik kredensial atau bentuk secret yang dapat dikenali (termasuk pola umum API token, bearer token, JWT, dan private key) diblokir dari pencarian publik. Ekspansi entitas pada pertanyaan lanjutan dibatasi pada pola perkenalan entitas yang sederhana dan dinonaktifkan bila pesan pengguna sebelumnya memuat konteks personal atau kredensial. Bila sanitasi tidak menghasilkan query aman, pencarian publik tidak dilakukan.

Batas operasional tetap: maksimal lima record lokal, satu query web terbatas (dengan provider paralel yang sudah ada untuk orang/tempat), maksimal enam hasil web, maksimal dua pembacaan halaman asli, batas satu megabyte per halaman, timeout lima detik, dan maksimal sembilan record bukti gabungan. Snippet pencarian tetap merupakan petunjuk yang belum diverifikasi, bukan bukti final.

### Belajar dari penggunaan tanpa mengubah diri secara liar

Rating eksplisit diagregasikan berdasarkan keluarga pertanyaan dan variasi yang dipilih. Hasil lemah yang berulang dapat menghasilkan sinyal review setelah sampel minimum (sedikitnya lima rating, sedikitnya tiga needs-work, dan tingkat helpful di bawah 60%). Ini membantu menemukan struktur, nada, kedalaman, atau reasoning lens yang perlu diperbaiki seiring sistem dipakai.

Sinyal tersebut bersifat diagnostik, bukan pembaruan kebijakan otomatis. Kandidat perubahan harus melalui human review, contoh terkurasi, train/evaluation split deterministik, serta held-out evaluation sebelum katalog atau model dipromosikan. Pertanyaan mentah tidak ditambahkan ke agregat feedback. Dengan demikian SIFO memperoleh siklus peningkatan yang terukur tanpa membiarkan rating bising, sumber berbahaya, atau satu interaksi buruk menulis ulang aturannya sendiri.

### Efisiensi dan observabilitas

Tahapan workflow berukuran kecil, dipilih saat request berjalan, dan tidak diperluas menjadi produk Cartesian yang disimpan. SQLite tetap menyimpan metadata route dan coordinator yang terbatas, bukan teks prompt mentah. Endpoint statistik kini juga melaporkan jumlah workflow blueprint dan total tahap workflow, selain metrik route, bukti, latensi, dan feedback. Latensi coordinator tetap merupakan pengukuran sebelum inferensi dan tidak mencakup waktu generasi model.


Setiap route kini menyimpan `scenario_id` virtual dan tahapan workflow keluarga yang persis digunakan ke dalam `answer_route_events`, bersama JSON variasi terpilih dan versi katalog. Scenario ID merupakan identitas singkat turunan SHA-256 dari katalog berversi, intent, sumbu variasi terpilih, dan workflow keluarga. ID ini tidak memuat pertanyaan pengguna. Mekanisme ini membuat route dapat direproduksi serta memungkinkan feedback dikelompokkan berdasarkan intent dan variasi tanpa menyimpan miliaran rencana lengkap.

Koordinator juga melampirkan kontrak kualitas jawaban tepat sebelum inferensi native. Kontrak mencatat mode permintaan, catatan bahwa confidence routing bukan kepastian faktual, kebutuhan bukti, status tanggal publikasi, keragaman domain, panduan corroboration, dan pemeriksaan akhir jawaban. Langkah rencana diberi status `instruction_attached`: ini merupakan kontrak kualitas yang diberikan kepada model, bukan verifier deterministik yang secara independen dapat membuktikan jawaban hasil generasi benar. Kontrak secara eksplisit melarang model mengaku melakukan pemeriksaan atau tindakan tool yang sebenarnya tidak dilakukan.


### Ketepatan provenance dan review tingkat variasi

Koordinator membedakan tanggal publikasi dari timestamp revisi sumber. Secara khusus, timestamp revisi dari Wikipedia API disimpan sebagai tanggal terakhir diperbarui dan **tidak** dihitung sebagai tanggal publikasi artikel untuk pemeriksaan informasi terkini. Domain berbeda dilaporkan sebagai keragaman domain saja; hal ini tidak membuktikan independensi editorial atau kepemilikan. Karena itu kontrak jawaban meminta model memeriksa kepemilikan bersama, teks sindikasi, dan sumber asli sebelum menyatakan corroboration.

Dashboard human-review dapat menandai keluarga pertanyaan maupun sumbu/nilai variasi tertentu setelah ambang feedback minimum yang sama terpenuhi. Misalnya, rating needs-work berulang dapat merekomendasikan pilihan kedalaman, nada, atau struktur tertentu untuk dievaluasi. Ini tetap merupakan sinyal review manusia; sistem tidak otomatis menonaktifkan, menulis ulang, atau melatih ulang variasi tersebut.

### Kontrak format profesional lengkap yang diteruskan ke OLMo Native

Bridge menyusun kontrak prompt terbatas berdasarkan route yang dipilih, bukan menyalin seluruh panduan planner secara verbatim. Kontrak ini membawa intent, kedalaman yang diminta, status bukti, aturan pertanyaan lanjutan, kontrak editorial universal, instruksi khusus keluarga jawaban, dan kerangka WikiPro wajib secara lengkap ketika route merupakan artikel. Pilihan variasi dan workflow blueprint yang terperinci tetap berversi dan dapat diaudit melalui katalog route serta event SQLite; semuanya tidak diperluas menjadi prompt besar pada setiap giliran.

Kontrak format memiliki dua lapisan:

- Kontrak editorial universal mengatur hierarki judul dan lead untuk jawaban referensi yang panjang, paragraf yang mudah dibaca, heading bagian, penggunaan daftar dan tabel, keabsahan kutipan sumber, bahasa, kedalaman yang diminta, serta pemeriksaan konsistensi akhir.
- Kontrak format khusus keluarga menentukan bentuk yang tepat untuk seluruh enam belas keluarga: biografi, profil tempat, penjelasan sebab, pemrograman, troubleshooting, panduan langkah, perbandingan, rekomendasi, definisi, ringkasan, analisis, matematika, terjemahan, penulisan, karya kreatif, dan jawaban faktual umum.

WikiPro wajib untuk setiap artikel pengetahuan substantif yang diarahkan oleh router dan setiap permintaan eksplisit membuat artikel/esai/biografi/profil, termasuk permintaan yang terklasifikasi sebagai keluarga penulisan. Permintaan singkat boleh mempersingkat isi bagian, tetapi tidak boleh menghapus kerangka artikel. Biografi wajib memiliki satu H1 nama kanonis, lead dua atau tiga kalimat, tabel fakta dua kolom, daftar isi dua kolom di dalam wrapper kanan yang menautkan setiap H2, empat bagian dalam urutan Background dan early life, Career, Major work and contributions, Influence and legacy, serta bagian penutup Sources and limitations. Artikel WikiPro lain wajib memiliki satu H1 subjek, lead langsung dua atau tiga kalimat, tabel ikhtisar dua kolom, daftar isi kanan lengkap, minimal tiga bagian substantif, dan bagian penutup Sources and limitations. Terjemahan, draft siap salin yang bukan artikel, output kode saja, karya kreatif, dan perhitungan tetap memakai format yang sesuai dan tidak dipaksa menjadi artikel.

Bridge menjaga payload instruksi tetap ringkas agar riwayat percakapan dan bukti hasil retrieval tetap memiliki ruang di jendela context. Ini adalah batas desain prompt, bukan pengurangan batas token output model atau kapasitas context checkpoint.

Format ini tetap diarahkan melalui instruksi model, bukan renderer Markdown deterministik. Pengujian memastikan setiap keluarga memperoleh kontrak formatnya dan kontrak terpilih benar-benar sampai ke Native Chat; pengujian tidak dapat menjamin model generatif selalu mengikuti setiap instruksi gaya pada semua jawaban. Kebenaran faktual dan verifikasi sumber tetap merupakan persyaratan kualitas yang terpisah.

### Audit format Markdown setelah generasi

Native Chat mengaudit Markdown yang selesai dibuat dan mengembalikan `sifo.answer_format_verification` untuk respons streaming maupun non-streaming. Audit mem-parsing heading ATX, mengabaikan fenced code backtick/tilde, mengenali tabel Markdown yang benar, dan membatasi blok `<nav align="right">` agar navigasi malformed tidak menelan bagian artikel. Untuk WikiPro, audit memeriksa satu H1, lead dua atau tiga kalimat, tabel fakta dua kolom sebelum TOC dan H2 pertama, TOC dua kolom lengkap, satu tautan berfungsi untuk setiap H2 sesuai urutan, jumlah/urutan bagian wajib, heading akhir Sources and limitations, keseimbangan code fence, dan hierarki heading. Respons yang dibatalkan/tidak lengkap ditandai `incomplete`; masalah struktur ditandai `review_required` dengan kode peringatan yang dapat dibaca mesin.

**Perilaku streaming dan retry:** token dari permintaan streaming langsung diteruskan saat dihasilkan. Bridge tidak menahan stream normal dalam buffer privat dan tidak menunggu audit WikiPro sebelum menampilkan token. Audit berjalan setelah generasi selesai dan hasilnya dikembalikan pada frame respons terakhir. Jadi, teks streaming mungkin sudah terlihat sebelum masalah struktur dilaporkan; jalur ini tidak otomatis menulis ulang atau menarik jawaban.

Penulisan ulang penuh adalah jalur pemulihan opt-in, bukan default. Fitur ini hanya aktif untuk permintaan `/api/chat` atau `/api/generate` dengan `"stream": false`, route WikiPro, dan `SIFO_WIKIPRO_AUTO_RETRY` bernilai `1`, `true`, `yes`, atau `on`. Nilai default `0` (nonaktif). Jika diaktifkan, bridge mengaudit jawaban pertama yang selesai dan meminta maksimal satu penulisan ulang penuh bila struktur gagal. Jika hasil penulisan ulang juga gagal, permintaan mengembalikan error; jalur retry saat ini **tidak** diam-diam mengganti jawaban dengan artikel sintetis atau otomatis menjalankan fallback ekstraktif Wikipedia. Operator harus memeriksa error/status yang dikembalikan, bukan melaporkan permintaan sebagai perbaikan yang berhasil.

Audit memahami keluarga jawaban: terjemahan, draft penulisan non-artikel, karya kreatif, output kode saja, dan perhitungan tidak dipaksa mengikuti format ensiklopedis. Audit hanya memverifikasi struktur Markdown, bukan kebenaran fakta, dukungan sitasi, independensi sumber, atau kelengkapan semantik. Pemeriksaan referensi/sumber dilakukan terpisah.

### Navigasi daftar isi WikiPro dan rendering browser

Untuk artikel yang dikenali sebagai WikiPro, TOC dua kolom memuat **setiap heading H2** sesuai urutan dokumen—bukan sampel tetap tiga sampai enam entri. Formatter Python, audit native, dan renderer browser menggunakan aturan ID heading yang selaras: normalisasi Unicode NFKC; konversi huruf kecil; mempertahankan huruf/angka Unicode, underscore, spasi, dan tanda hubung; menghapus tanda baca; mengubah spasi menjadi tanda hubung; serta ID fallback `section` jika tidak ada karakter yang tersisa. ID duplikat diberi akhiran berurutan `-1`, `-2`, dan seterusnya. Audit membandingkan target TOC dengan ID H2 yang diharapkan dalam urutan persis.

Renderer Web Chat mengenali artikel dari struktur heading/tabel/bagiannya. Jika TOC pada artikel yang dikenali hilang, malformed, tidak lengkap, atau salah urutan, browser dapat membangun ulang navigasi dari H2 yang benar-benar ada untuk tampilan. Perbaikan ini hanya untuk presentasi: Markdown yang tersimpan dalam riwayat percakapan tidak ditulis ulang dan TOC hasil perbaikan tidak dimasukkan ke konteks model berikutnya. Jawaban umum dan konten yang tidak dikenali sebagai WikiPro tidak diperbaiki. TOC mengambang di kanan pada layar lebar; pada viewport 640 px atau lebih sempit, TOC menjadi blok selebar penuh di atas bagian artikel.

Status lolos secara struktural hanya membuktikan bahwa hubungan heading/anchor sesuai. Status ini tidak boleh disebut verifikasi fakta atau digunakan untuk mengisi fakta yang tidak didukung. Lihat [Templat WikiPro dan komposisi massal](WIKIPRO-TEMPLATES-AND-BULK-COMPOSITION.md) untuk formatter yang dapat dipanggil dan batasnya secara tepat.


## Kontrak jawaban referensi profesional yang mengutamakan kecepatan

Native Chat harus menjawab dengan cepat tanpa mengorbankan akurasi. Pola interaksi default adalah **jawab terlebih dahulu, jelaskan setelahnya**:

1. Letakkan jawaban langsung atau kesimpulan pada kalimat pembuka. Jangan memulai dengan pengantar panjang, penenangan generik, atau narasi tentang perencanaan internal.
2. Sesuaikan panjang respons dengan permintaan. Pertanyaan sederhana dijawab ringkas; pertanyaan faktual yang substantif mendapat artikel referensi profesional yang terstruktur; permintaan eksplisit untuk kedalaman mendapat pembahasan lebih mendalam.
3. Gunakan prosa ensiklopedis yang jelas: definisikan subjek, jelaskan mekanisme atau konteks, bedakan konsep penting, dan susun jawaban substantif dengan heading, tabel, serta daftar yang bermakna ketika membantu pemahaman.
4. Untuk artikel referensi substantif, terapkan struktur artikel WikiPro yang telah ditetapkan dalam dokumen ini serta aturan biografi/daftar isi WikiPro di Wiki. Jangan memaksakan percakapan singkat, terjemahan, jawaban kode saja, perhitungan, atau draft siap salin ke dalam templat artikel.
5. Gunakan bukti hasil retrieval secara efisien. Utamakan referensi lokal yang paling relevan dan telah ditinjau; lakukan riset eksternal terbatas hanya jika kebaruan, permintaan sumber eksplisit, atau cakupan lokal yang lemah memang memerlukannya. Kutip hanya sumber yang benar-benar diambil. Jangan mengarang kutipan, tanggal publikasi, statistik, atau langkah verifikasi.
6. Pisahkan fakta yang telah ditetapkan, interpretasi yang wajar, dan ketidakpastian. Jika bukti tidak lengkap, segera jawab bagian yang didukung dan jelaskan batas spesifiknya, bukan menahan seluruh jawaban.
7. Jaga interaksi tetap fokus. Pertahankan bahasa pengguna dan konteks tindak lanjut, jawab permintaan terbaru, dan ajukan klarifikasi hanya ketika detail yang hilang benar-benar menghalangi jawaban yang benar.
8. Hindari latensi yang tidak perlu: jangan mencari di web untuk sapaan, definisi sederhana yang dapat dijawab dari pengetahuan tepercaya, perhitungan rutin, atau troubleshooting proyek privat yang seharusnya tetap lokal. Jangan mengulang pencarian atau pembacaan halaman tanpa kebutuhan bukti yang jelas.

### Mode respons

| Jenis permintaan | Respons default |
|---|---|
| Fakta atau definisi sederhana | Jawaban langsung, lalu penjelasan atau contoh singkat |
| Pertanyaan pengetahuan substantif | Artikel referensi WikiPro dengan fakta bersumber dan bagian yang jelas |
| Topik terkini atau diperdebatkan | Ringkasan langsung, lalu bukti bertanggal dan kualifikasi sumber |
| Troubleshooting teknis | Gejala, penyebab yang mungkin, perbaikan konkret, status verifikasi |
| Tindak lanjut proyek aktif | Lanjutkan dari repository, branch, keputusan, dan keadaan terverifikasi yang telah diketahui; jangan mulai ulang dengan latar belakang generik |

### Kriteria penerimaan

Evaluasi kontrak ini dengan prompt representatif berbahasa Indonesia dan Inggris untuk fakta sederhana, pertanyaan referensi mendalam, peristiwa terkini, tindak lanjut, pemrograman, dan troubleshooting. Ukur waktu hingga jawaban berguna pertama, latensi respons total, akurasi fakta/sumber, relevansi, kelengkapan, kualitas bahasa, dan kepatuhan format. Kecepatan tidak boleh ditingkatkan dengan menghilangkan bukti penting atau mengarang kepastian. Latensi routing planner jawaban tidak sama dengan latensi respons model dari awal hingga akhir; ukur keduanya secara terpisah.

Bagian ini menetapkan perilaku jawaban dan persyaratan evaluasi yang diinginkan. Bagian ini sendiri tidak membuktikan bahwa model atau runtime saat ini telah memenuhi setiap kriteria.
