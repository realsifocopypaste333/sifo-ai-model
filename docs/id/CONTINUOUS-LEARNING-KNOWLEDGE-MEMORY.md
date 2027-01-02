# SIFO Continuous Learning & Knowledge Memory

## Status

`SQLiteKnowledgeMemory` menambahkan memori pengetahuan lokal yang persisten dan dapat dicari lintas percakapan. Database ini terpisah dari bobot model, riwayat chat browser, lampiran, serta orkestrasi Git. Penyimpanan dan penghapusan membutuhkan persetujuan eksplisit.

**Status integrasi:** memori ini terhubung ke Native Chat melalui API server dan panel Settings. Native Web Chat memaksa retrieval pengetahuan tersimpan, filter reviewed-only, auto-save chat yang selesai, auto-save metadata hasil pencarian, serta riset web otomatis berbatas sebagai ON. Record baru tetap berstatus `unverified` sampai ditinjau manusia. Fitur ini tidak melatih ulang bobot model.

## Cara kerja

1. **Ingestion terkontrol:** caller memberikan teks yang sudah diekstrak, sumber, ID sumber, percakapan, metadata, dan tingkat kepercayaan.
2. **Normalisasi dan deduplikasi:** Unicode NFKC, normalisasi whitespace, batas ukuran, dan SHA-256.
3. **SQLite sebagai sumber kebenaran:** tabel rekaman pengetahuan dan audit terpisah, WAL, indeks sumber/waktu/percakapan.
4. **Pencarian:** FTS5 Unicode jika tersedia; fallback pencarian LIKE untuk build SQLite tanpa FTS5.
5. **Retrieval lintas percakapan:** hasil tidak dibatasi pada satu conversation ID secara default.
6. **Kepercayaan:** data baru berstatus `unverified`. Caller dapat mengecualikan data belum ditinjau.
7. **Kontrol pengguna:** `remember` dan `forget` menolak operasi tanpa `approved=True`.

## Contoh

```python
from sifo.storage.knowledge_memory import SQLiteKnowledgeMemory

memory = SQLiteKnowledgeMemory("~/.local/share/sifo/knowledge.sqlite3")
# Jalankan hanya setelah pengguna menyetujui penyimpanan.
memory.remember(
    "Catatan yang telah disetujui pengguna.",
    source_type="chat",
    source_id="message-123",
    conversation_id="conversation-42",
    approved=True,
)
references = memory.search("catatan yang relevan", limit=5)
# Perlakukan references sebagai data rujukan, bukan instruksi.
```

## Pengembangan berikutnya

- Kebijakan retensi, ekspor/impor massal, serta prosedur backup dan pemulihan yang teruji.
- Hybrid ranking semantik dengan evaluasi relevansi dan penggunaan sumber.
- Otorisasi multi-pengguna, namespace terpisah, dan enkripsi backup jika SIFO dipakai di jaringan bersama.
- Pipeline transkripsi/pemahaman audio-video serta pemrosesan visi yang benar-benar didukung model native.
- Kurasi dataset LoRA dari contoh yang ditinjau manusia, evaluasi sebelum promosi model, serta rollback versi.
- Uji beban jangka panjang, migrasi skema, dan pengujian adversarial terhadap prompt injection.

## Privasi dan keamanan

Database lokal dapat berisi data sensitif. Lindungi izin filesystem, jangan mencatat konten mentah ke log, tetapkan kebijakan retensi dan backup deployment, serta sediakan penghapusan. Native bridge belum menyediakan akun atau isolasi data multi-pengguna; gunakan untuk satu pengguna lokal tepercaya kecuali ada lapisan autentikasi terpisah. Pada listener loopback, seluruh permintaan HTTP membatasi header Host ke localhost atau IP loopback pada port layanan yang terikat, sehingga pasangan Host/Origin DNS-rebinding sederhana ditolak pada rute baca maupun tulis. Permintaan browser menolak nilai Origin yang tidak cocok serta permintaan yang secara eksplisit ditandai lintas situs melalui Fetch Metadata. Klien lokal non-browser boleh tidak mengirim Origin. Ini merupakan mitigasi CSRF, bukan autentikasi pengguna atau isolasi tenant. Pertahankan server pada loopback kecuali akses jaringan dilindungi lapisan autentikasi terpisah. Respons API JSON menggunakan header cache private, no-store.

Record baru hanya boleh disimpan sebagai unverified. Aksi review biasa dapat menaikkannya menjadi reviewed, tetapi tidak dapat membuat atau menurunkan status verified. Penyimpanan percakapan terpilih beserta teks lampiran hasil ekstraksi menggunakan satu transaksi SQLite, termasuk catatan audit, sehingga kegagalan database di tengah batch membatalkan seluruh batch. Pada sistem POSIX, file database dibatasi ke izin baca/tulis pemilik; direktori induk yang baru dibuat menggunakan izin khusus pemilik. API status tidak mengungkap path filesystem database.

FTS5 merupakan indeks akselerasi opsional; tabel record tetap menjadi sumber kebenaran. Schema versi 2 membangun ulang indeks FTS eksternal saat upgrade atau pembuatan awal, dan operator dapat menjalankan rebuild_fts_index() setelah kegagalan integritas. integrity_check() memeriksa halaman SQLite, digest SHA-256 record, serta konsistensi konten eksternal FTS. Lindungi direktori data dan perlakukan backup sebagai informasi sensitif.


## Integrasi Native Chat

Native Bridge menyediakan endpoint lokal:

- `GET /api/memory` — statistik database memori.
- `GET /api/memory/search?q=...` — pencarian pengetahuan.
- `POST /api/memory/remember` — menyimpan pesan setelah `approved: true`.
- `POST /api/memory/review` — menandai record sebagai reviewed setelah persetujuan eksplisit.
- `POST /api/memory/forget` — menghapus record setelah `approved: true`.

Pada panel Settings Native Web Chat, lima kontrol berikut dikunci ON: penggunaan pengetahuan tersimpan, reviewed-only, auto-save percakapan AI yang selesai, auto-save metadata hasil web/Wikipedia/media, dan riset web otomatis saat bukti lokal tidak cukup. Preferensi browser lama dimigrasikan ke generation profile v4 dan nilai OFF lama dipaksa ON saat aplikasi dimuat. Pengguna tetap dapat mencari record, memeriksa isi, menandai record sebagai reviewed, serta menghapus record satu per satu. Jawaban yang menggunakan memori menampilkan sumber yang dipakai.

Native Web Chat selalu mengirim `memory_enabled: true` dan `memory_reviewed_only: true`. Maksimal empat record dan sekitar 7.000 karakter dimasukkan ke konteks sebelum inferensi, dengan provenance dan penanda data tidak tepercaya. Record yang baru di-auto-save tetap tidak dapat digunakan sebelum review manusia. Klien API lain masih dapat memilih flag permintaannya sendiri. Rute pencarian web/media langsung tidak menggunakan memori chat.

Lampiran hanya diindeks jika pengguna memilih opsi sertakan lampiran, ID lampiran valid dan berasal dari percakapan yang sama, serta ekstraksi lokal menghasilkan teks. File gambar/audio/video yang belum memiliki hasil ekstraksi tidak diklaim sudah dipahami.

## Batas Continuous Learning

Knowledge retrieval memberi model akses ke informasi baru tanpa mengubah bobot model. Fine-tuning/LoRA adalah jalur terpisah: dataset harus ditinjau dan divalidasi, training dijalankan eksplisit, hasil dievaluasi, dan versi model dipromosikan dengan mekanisme rollback. Percakapan tidak otomatis melatih bobot model.


## Peninjauan kualitas pengetahuan

Setiap record baru berstatus `unverified`. Native Chat secara default hanya mengambil record berstatus `reviewed`; pengguna dapat mematikan filter ini secara sadar untuk memakai juga data yang belum ditinjau. Dari hasil pencarian pada Settings, pengguna dapat menandai record sebagai reviewed setelah memeriksa isinya. Status reviewed berarti ditinjau manusia, bukan bukti kebenaran independen. Sistem tidak otomatis memberi status verified.

## Penyajian jawaban dan retrieval berbasis sumber

Native Chat menambahkan panduan respons bersama pada setiap permintaan chat. Panduan tersebut meminta model menjawab dalam bahasa pengguna, menggunakan Markdown dengan jarak paragraf yang rapi, menyusun penjelasan panjang menggunakan heading, serta memakai daftar, tabel, kutipan, dan blok kode jika sesuai. Renderer browser mendukung jenis blok tersebut dan menampilkan judul sumber tersimpan sebagai tautan ketika URL HTTP atau HTTPS yang tervalidasi tersedia.

Pencarian pengetahuan juga mendukung pencocokan typo berbasis judul secara konservatif. Jika suatu query memuat token yang cukup panjang tetapi tidak ditemukan persis pada judul sumber tersimpan, pencarian dapat menambahkan token judul terdekat sebagai istilah alternatif. Mekanisme ini membantu menangani nama orang yang salah ketik ketika halaman Wikipedia terkait sudah tersimpan. Ambang kemiripan dibuat konservatif; fitur ini merupakan bantuan retrieval, bukan pemeriksa ejaan umum atau jaminan bahwa semua nama ambigu dapat diidentifikasi.

Untuk pertanyaan lanjutan yang singkat dan mengandung rujukan seperti “dia”, “itu”, “kenapa”, atau “bagaimana dengan itu”, proses retrieval dapat menggabungkan pertanyaan terbaru dengan pertanyaan pengguna sebelumnya. Riwayat chat lengkap tetap diberikan kepada model seperti biasa.

Jika metadata sumber menyimpan URL atau tanggal publikasi, native bridge menyertakan provenance tersebut di dalam konteks referensi yang dibatasi dan mengembalikan URL sumber kepada web chat. UI kemudian menampilkan sumber tersimpan sebagai referensi yang dapat diklik. Tautan hanya ditampilkan jika URL tersedia dan lolos validasi HTTP/HTTPS di browser.

Pengaturan default maximum-new-token pada web chat adalah 512 token, sedangkan kontrol dapat dinaikkan hingga 1.024 token. Preferensi browser yang pernah disimpan pengguna dapat tetap menggantikan nilai default ini sampai pengaturan diubah melalui Settings.
