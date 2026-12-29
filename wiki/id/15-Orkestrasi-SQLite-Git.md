# Orkestrasi SQLite-Git

## Gambaran umum

Mesin orkestrasi SQLite-Git SIFO dirancang untuk mengubah tugas repositori dan basis data yang didukung menjadi tindakan bertipe yang dapat ditinjau.

Komponen utamanya:
- **SQLite** untuk menyimpan repositori, eksekusi alur kerja, rencana tindakan, status tugas, hasil, kesalahan, dan peristiwa audit.
- **Git** untuk memeriksa dan mengubah repositori terdaftar melalui sekumpulan operasi yang dibatasi.
- **Planner deterministik** untuk sejumlah kecil permintaan yang dikenali tanpa membutuhkan model AI.
- **Adapter perencanaan model opsional** untuk permintaan yang membutuhkan rencana tindakan hasil generasi model.

Orkestrator terpisah dari runtime inferensi model native SIFO. Proyek dapat memakai jalur chat/inferensi OLMo 3 native tanpa bergantung pada daemon Ollama standar atau llama.cpp.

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
Simpan run + tugas + audit event di SQLite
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

Pemeriksaan SQLite membuka basis data dalam mode hanya-baca, mengaktifkan query-only, menerapkan pembatasan SQLite authorizer, serta membatasi sumber daya dan hasil. Kueri wajib hanya-baca; perintah tulis dan perubahan skema ditolak.

### Perubahan repositori

- create_branch — membuat dan berpindah ke branch baru.
- stage — menambahkan jalur tervalidasi relatif terhadap repositori ke staging.
- commit — membuat commit dari perubahan yang sudah di-stage.

Tindakan tulis ditandai sebagai memerlukan persetujuan. Eksekusi hanya dilakukan melalui jalur persetujuan dan eksekusi eksplisit. Orkestrator tidak menyediakan perintah shell arbitrer, force-push, hard reset, penghapusan branch, git clean, atau SQL yang dapat menulis sebagai tindakan model.

## Mode planner dan batas penting

Mesin saat ini memiliki dua mode:
1. **Mode deterministik** — berjalan tanpa model AI untuk sejumlah kecil maksud yang dikenali, seperti status, diff, branch, dan log.
2. **Mode generasi model opsional** — jika nama model diberikan secara eksplisit, adapter saat ini mengirim permintaan ke endpoint kompatibel Ollama untuk menghasilkan tindakan bertipe.

Mode kedua merupakan titik integrasi terpisah. Mode itu **tidak** diperlukan oleh jalur inferensi OLMo 3 native SIFO dan belum boleh disebut sebagai planner AI yang sepenuhnya native SIFO. Mengganti adapter opsional tersebut dengan eksekutor model native SIFO merupakan tujuan integrasi mendatang.

Pemisahan ini penting: kemandirian inferensi native inti SIFO dan integrasi planner opsional pada modul orkestrasi adalah dua kemampuan yang berbeda.

## Contoh CLI

Daftarkan dan periksa repositori:

~~~bash
sifo orch repo add /path/to/repository
sifo orch repo inspect /path/to/repository
~~~

Buat rencana deterministik hanya-baca:

~~~bash
sifo orch plan --repo /path/to/repository --request "check repository status"
sifo orch plan --repo /path/to/repository --request "list branches"
sifo orch plan --repo /path/to/repository --request "show recent log"
~~~

Periksa eksekusi dan berikan persetujuan secara eksplisit:

~~~bash
sifo orch run show <run-id>
sifo orch run approve <run-id>
~~~

Opsi model planner terpisah dan saat ini memakai endpoint kompatibel Ollama yang dikonfigurasi. Jangan gunakan opsi itu jika persyaratan Anda adalah tidak menggunakan Ollama sama sekali.

## Persistensi SQLite

Basis data orkestrasi bawaan berada di direktori data SIFO, pada file orchestration.sqlite3. Basis data ini mencatat repositori terdaftar, rencana run, argumen tugas, kebutuhan persetujuan, status tugas, dan peristiwa audit. Status runtime ini harus berada di direktori data lokal SIFO, bukan di Git.

Rencana run disimpan sebelum eksekusi. Setiap hasil atau kesalahan tugas dicatat. Tugas yang gagal menandai run sebagai gagal, bukan diulang secara diam-diam.

## Properti keselamatan

- Hanya nama tindakan yang dideklarasikan yang diterima.
- Argumen diperiksa terhadap skema dan divalidasi.
- Jalur repositori relatif terhadap root repositori dan diperiksa terhadap path traversal.
- Tindakan SQLite hanya-baca menggunakan koneksi read-only dan pembatasan kueri.
- Jalur SQLite harus disebutkan secara eksplisit dalam permintaan pengguna untuk tindakan tersebut.
- Tindakan Git yang mengubah data membutuhkan persetujuan eksplisit.
- Rencana dan peristiwa audit disimpan di SQLite.
- Model tidak dapat meminta eksekusi shell arbitrer melalui rencana tindakan.

Kontrol ini mengurangi risiko, tetapi tidak menggantikan backup Git, code review, atau pertimbangan operator. Tinjau rencana sebelum menyetujuinya.

## Langkah berikutnya: planner native SIFO penuh

Arah yang dituju adalah membuat model yang dikelola SIFO menghasilkan rencana bertipe yang sama dan mengirimkannya ke validator serta sistem persetujuan yang sama.

Model akan mengusulkan; lapisan kebijakan deterministik menentukan apa yang diizinkan; SQLite menyimpan rencana dan jejak audit; Git hanya menjalankan operasi yang diizinkan secara eksplisit setelah persetujuan.

Dengan demikian, penalaran AI tetap terpisah dari kewenangan untuk bertindak. Kebijakan orkestrasi tetap menjadi penjaga gerbang meskipun planner kelak menjadi sepenuhnya native.

Lihat juga:
- [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md)
- [Inferensi dan Arsitektur](05-Inferensi-dan-Arsitektur.md)
- [Catatan rekayasa Orkestrasi SQLite-Git](../../docs/SQLITE-GIT-ORCHESTRATION.md)
- [Orkestrasi Terfederasi dan Model Council](../../docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)

## Orkestrasi jawaban merupakan subsistem terpisah

Native Chat juga menggunakan katalog strategi jawaban yang versinya dikelola Git dan disimpan dalam tabel SQLite khusus. Sistem mengklasifikasikan pertanyaan (orang, tempat, sebab, pemrograman, troubleshooting, cara melakukan, dan keluarga lainnya), menyusun blueprint respons profesional dari dimensi variasi yang kompatibel, serta mencatat fingerprint pertanyaan SHA-256 bersama metadata route. Ini bukan planner tindakan Git dan tidak memberikan kewenangan shell, penulisan Git, atau SQL arbitrer. Ruang komposisi teoritis melampaui 4,8 miliar kombinasi pada katalog saat ini; variasi disusun dari dimensi saat runtime, bukan jawaban lengkap yang ditulis satu per satu. Lihat [Orkestrasi Jawaban](22-Orkestrasi-Jawaban.md) dan [panduan implementasi](../../docs/id/ANSWER-ORCHESTRATION.md).
