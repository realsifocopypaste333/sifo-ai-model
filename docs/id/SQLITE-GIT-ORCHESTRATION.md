# Mesin Orkestrasi SQLite-Git

## Gambaran umum

Mesin orkestrasi SQLite-Git SIFO mengubah tugas repositori dan basis data yang didukung menjadi tindakan bertipe yang dapat ditinjau. Mesin ini merupakan subsistem terpisah dari inferensi model native SIFO.

Komponen utama:
- **SQLite** menyimpan repositori terdaftar, workflow run, rencana tindakan, status tugas, hasil, kesalahan, dan peristiwa audit.
- **Git** memeriksa serta mengubah repositori terdaftar melalui kumpulan tindakan yang dibatasi.
- **Planner deterministik** menangani sejumlah kecil permintaan yang dikenali tanpa membutuhkan model AI.
- **Adapter perencanaan model opsional** menangani permintaan yang membutuhkan rencana bertipe hasil generasi model.

Jalur inferensi OLMo 3 native SIFO tidak membutuhkan daemon Ollama standar atau llama.cpp. Adapter planner model opsional yang dijelaskan di bawah ini merupakan integrasi terpisah dan saat ini menggunakan endpoint kompatibel Ollama jika dipilih secara eksplisit.

## Alur eksekusi

~~~text
Permintaan pengguna
       |
       v
Planner membuat tindakan bertipe
       |
       v
Validasi nama tindakan dan argumen
       |
       v
Simpan run + tugas + event audit di SQLite
       |
       v
Periksa rencana dan kebutuhan persetujuan
       |
       v
Perintah persetujuan eksplisit
       |
       v
Jalankan hanya tindakan Git / SQLite hanya-baca yang diizinkan
       |
       v
Simpan hasil, kesalahan, dan status akhir
~~~

Model tidak menerima akses shell arbitrer. Orkestrator menerima kosakata tindakan terbatas dan memvalidasi setiap tindakan sebelum disimpan.

## Kategori tindakan yang tersedia

### Pemeriksaan repositori

- status — memeriksa status working tree.
- diff — memeriksa perubahan yang belum di-stage.
- log — menampilkan ringkasan commit terbaru.
- branches — mencantumkan branch lokal.

### Pemeriksaan SQLite hanya-baca

- sqlite_tables — mencantumkan tabel dan view pengguna.
- sqlite_schema — memeriksa skema objek bernama.
- sqlite_select — menjalankan satu kueri SELECT/CTE yang hanya-baca.

Pemeriksaan SQLite membuka basis data yang diminta dalam mode read-only, mengaktifkan query-only, menerapkan pembatasan SQLite authorizer, serta batas sumber daya dan hasil. Kueri wajib hanya-baca; perintah tulis dan perubahan skema ditolak.

### Perubahan repositori

- create_branch — membuat dan berpindah ke branch baru.
- stage — menambahkan jalur tervalidasi yang relatif terhadap repositori ke staging.
- commit — membuat commit dari perubahan yang sudah di-stage.

Tindakan tulis ditandai memerlukan persetujuan dan hanya dijalankan melalui jalur persetujuan-eksekusi eksplisit. Orkestrator tidak menyediakan perintah shell arbitrer, force-push, hard reset, penghapusan branch, git clean, atau SQL tulis sebagai tindakan model.

## Mode planner

1. **Mode deterministik** bekerja tanpa model AI untuk sejumlah kecil maksud yang dikenali, seperti status, diff, branches, dan log.
2. **Mode generasi model opsional** dipilih secara eksplisit dengan memberikan model pada perintah perencanaan. Adapter saat ini mengirim permintaan ke endpoint kompatibel Ollama yang dikonfigurasi untuk menghasilkan tindakan bertipe.

Mode kedua merupakan titik integrasi terpisah. Mode ini tidak dibutuhkan oleh inferensi OLMo 3 native SIFO dan tidak boleh disebut sebagai planner yang sepenuhnya native SIFO. Mengganti adapter dengan eksekutor model native SIFO merupakan tujuan integrasi masa depan.

## Contoh CLI

Daftarkan dan periksa repositori:

~~~bash
sifo orch repo add /path/to/repository
sifo orch repo inspect /path/to/repository
~~~

Buat rencana deterministik:

~~~bash
sifo orch plan --repo /path/to/repository --request "check repository status"
sifo orch plan --repo /path/to/repository --request "list branches"
sifo orch plan --repo /path/to/repository --request "show recent log"
~~~

Periksa run dan setujui secara eksplisit:

~~~bash
sifo orch run show <run-id>
sifo orch run approve <run-id>
~~~

Planner model opsional memakai endpoint kompatibel Ollama yang dikonfigurasi terpisah. Jangan pilih mode ini ketika persyaratan Anda adalah menghindari Ollama sepenuhnya.

## Persistensi SQLite

Basis data orkestrasi bawaan:

~~~text
~/.local/share/sifo/orchestration.sqlite3
~~~

Basis data ini mencatat repositori terdaftar, rencana run, argumen tugas, kebutuhan persetujuan, status tugas, dan peristiwa audit. Ini adalah status runtime lokal dan harus tetap berada di luar Git.

Run yang direncanakan disimpan sebelum eksekusi. Setiap hasil atau kesalahan tugas dicatat. Tugas gagal menandai run sebagai gagal, bukan diulang diam-diam.

## Properti keselamatan

- Hanya nama tindakan yang dideklarasikan yang diterima.
- Argumen diperiksa terhadap skema dan divalidasi.
- Jalur repositori relatif terhadap root repositori dan diperiksa terhadap traversal.
- Tindakan SQLite hanya-baca menggunakan koneksi read-only dan pembatasan kueri.
- Jalur SQLite harus disebutkan secara eksplisit dalam permintaan pengguna untuk tindakan terkait.
- Tindakan Git yang mengubah data membutuhkan persetujuan eksplisit.
- Rencana dan peristiwa audit disimpan di SQLite.
- Model tidak dapat meminta eksekusi shell arbitrer melalui rencana tindakan.

Kontrol ini mengurangi risiko, tetapi tidak menggantikan backup Git, code review, atau pertimbangan operator. Tinjau rencana sebelum menyetujuinya.

## Catatan fine-tuning dan pelatihan

Korpus seed atau skrip training bukan bukti bahwa model OLMo 3 saat ini telah di-fine-tune atau adapter hasilnya telah dimuat oleh runtime native. Perlakukan eksperimen training sebagai workflow terpisah dengan input yang dipatok, dependensi yang dapat direproduksi, hash dataset, dan evaluasi eksplisit.

Target inferensi bermemori rendah bukan janji bahwa backpropagation atau pelatihan LoRA dapat berjalan pada mesin yang sama. Training membutuhkan perangkat keras dan lingkungan teruji yang disediakan secara terpisah.

## Status implementasi secara jujur

Repositori saat ini mencakup subsistem orkestrasi SQLite-Git, perencanaan deterministik untuk sejumlah kecil maksud, validasi tindakan bertipe, persetujuan eksplisit untuk operasi tulis, dan catatan run/tugas/audit yang persisten.

Planner berbasis model opsional saat ini menggunakan endpoint kompatibel Ollama ketika dipilih secara eksplisit. Planner tersebut belum sepenuhnya native SIFO. Status ini terpisah dari inferensi OLMo 3 native yang memiliki jalur eksekusi CPU berbasis SQLite sendiri.

Koordinator federasi penuh lintas database/repositori dan Model Council produksi pada dokumen arsitektur masa depan belum diterapkan sebagai subsistem produksi lengkap.

## Orkestrasi jawaban untuk Native Chat

Repositori ini juga memiliki orkestrator jawaban terpisah yang didukung SQLite. Subsistem ini mengklasifikasikan pertanyaan pengguna ke keluarga respons (orang, tempat, sebab, pemrograman, troubleshooting, cara melakukan, perbandingan, rekomendasi, definisi, ringkasan, analisis, matematika, terjemahan, penulisan, kreatif, dan faktual umum), lalu menyusun blueprint respons yang versinya dikelola Git.

Subsistem jawaban ini bukan planner tindakan Git di atas. Subsistem ini tidak membuat tindakan Git dan tidak menjalankan shell. Git mengelola versi katalog strategi dan aturan respons; SQLite menyimpan keluarga yang dipilih, pilihan variasi, estimasi confidence, dan audit route dalam database orkestrasi lokal yang sama dengan tabel khusus berawalan answer. Teks pertanyaan mentah tidak ditulis ke event route; hanya fingerprint SHA-256 yang disimpan.

Katalog respons bersifat komposisional, bukan direktori jawaban siap pakai. Dimensi kompatibel seperti kedalaman, audiens, nada, struktur, contoh, gaya bukti, lensa penalaran, pembuka, penutup, interaksi, dan register bahasa membentuk ruang desain teoritis lebih dari 4,8 miliar kombinasi pada versi ini. Ini adalah batas atas, bukan miliaran template yang ditulis atau divalidasi satu per satu. Router membatasi pilihan berdasarkan keluarga pertanyaan dan permintaan pengguna.

Native Chat menerima blueprint terpilih sebelum inferensi. Referensi Wiki/Wikipedia dan dokumen tersimpan tetap berasal dari fitur retrieval Knowledge Memory yang terpisah; routing jawaban dan retrieval sumber saling melengkapi.

Ringkasan route tersedia melalui endpoint lokal hanya-baca `GET /api/answer-orchestration`. Lihat [Orkestrasi Jawaban SIFO](ANSWER-ORCHESTRATION.md) untuk taksonomi, skema SQLite, desain variasi, privasi, dan batasan.


## Koordinator utama jawaban: merencanakan, mengambil data, meriset, mengevaluasi

Planner tindakan Git dan koordinator jawaban Native Chat mempunyai tanggung jawab berbeda. Planner tindakan Git mengusulkan tindakan repositori/database bertipe dan mengunci operasi tulis dengan persetujuan eksplisit. Koordinator jawaban mengatur workflow penalaran untuk respons chat biasa; koordinator ini tidak mengeksekusi tindakan repositori.

Koordinator jawaban menggabungkan:
- Answer Orchestrator berversi Git untuk keluarga pertanyaan, struktur jawaban, dan variasi respons;
- Knowledge Memory SQLite lokal sebagai sumber bukti pertama, mengikuti preferensi reviewed-only pengguna;
- adapter pencarian publik yang sudah ada ketika informasi terkini dibutuhkan, bukti eksternal diminta, atau cakupan lokal lemah;
- pembaca halaman publik yang sudah ada untuk maksimal dua ekstraksi halaman terbatas ketika cuplikan belum memadai;
- inferensi Native OLMo 3 dengan blok bukti terbatas yang secara eksplisit tidak tepercaya;
- audit route/riset SQLite dan feedback pengguna yang eksplisit.

Pencarian otomatis bersifat kondisional. Secara default koordinator menjalankan maksimal satu query pencarian per giliran; pertanyaan orang/tempat dapat mencari Wikipedia dan indeks web secara paralel. Koordinator menyimpan maksimal enam hasil web dan lima referensi lokal. Pembacaan halaman asli dibatasi dua halaman, masing-masing 1 MB, dan timeout lima detik. Pertanyaan kode dan troubleshooting tetap lokal kecuali pengguna meminta dokumentasi eksternal terkini; permintaan yang menyerupai kredensial tidak dikirim ke pencarian publik. Cuplikan pencarian tidak pernah dinyatakan sebagai halaman yang telah dibaca atau diverifikasi penuh.

Koordinator mencatat route ID, fingerprint pertanyaan SHA-256, keputusan pencarian, cakupan bukti, jumlah halaman yang dibaca, hasil feedback, latensi, dan versi kebijakan. Teks pertanyaan mentah tidak disimpan dalam audit koordinator. Sinyal feedback dapat merekomendasikan keluarga pertanyaan untuk ditinjau manusia, tetapi tidak otomatis menulis ulang katalog atau melatih model.

Kegagalan route, provider pencarian yang tidak tersedia, atau kegagalan pembacaan halaman tidak menghalangi inferensi native. Model diarahkan untuk menyatakan kekurangan bukti, memakai hanya fakta yang didukung, dan meminta klarifikasi ketika bukti yang hilang bersifat penting. Cakupan bukti adalah heuristik leksikal untuk routing, bukan skor kebenaran terkalibrasi. Lihat [Orkestrasi Jawaban](ANSWER-ORCHESTRATION.md) dan [pipeline pembelajaran yang ditinjau](LEARNING-PIPELINE.md).
