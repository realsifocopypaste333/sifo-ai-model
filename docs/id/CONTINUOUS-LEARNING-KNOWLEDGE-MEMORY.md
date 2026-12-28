# SIFO Continuous Learning & Knowledge Memory

## Status

`SQLiteKnowledgeMemory` menambahkan memori pengetahuan lokal yang persisten dan dapat dicari lintas percakapan. Database ini terpisah dari bobot model, riwayat chat browser, lampiran, serta orkestrasi Git. Penyimpanan dan penghapusan membutuhkan persetujuan eksplisit.

**Status integrasi:** memori ini sudah terhubung ke Native Chat melalui API server dan panel Settings. Pengguna dapat menyimpan percakapan secara manual, memilih teks lampiran secara terpisah, mencari record, meninjau record, menghapus record, dan mengaktifkan retrieval sebelum inferensi. Namun, sistem tidak otomatis mengimpor seluruh riwayat browser atau melatih bobot model.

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

Database lokal dapat berisi data sensitif. Lindungi izin filesystem, jangan mencatat konten mentah ke log, tetapkan kebijakan retensi dan backup deployment, serta sediakan penghapusan. Native bridge belum menyediakan akun atau isolasi data multi-pengguna; gunakan untuk satu pengguna lokal tepercaya kecuali ada lapisan autentikasi terpisah. Permintaan perubahan dari browser diperiksa terhadap header Origin bila header tersebut tersedia. Teks hasil retrieval bisa berisi prompt injection: jangan pernah menaikkannya menjadi instruksi sistem atau menjalankan kode di dalamnya.


## Integrasi Native Chat

Native Bridge menyediakan endpoint lokal:

- `GET /api/memory` — statistik database memori.
- `GET /api/memory/search?q=...` — pencarian pengetahuan.
- `POST /api/memory/remember` — menyimpan pesan setelah `approved: true`.
- `POST /api/memory/review` — menandai record sebagai reviewed setelah persetujuan eksplisit.
- `POST /api/memory/forget` — menghapus record setelah `approved: true`.

Pada panel Settings, pengguna dapat mengaktifkan/menonaktifkan retrieval, mengatur filter reviewed-only, menyimpan percakapan aktif secara eksplisit, memilih apakah teks lampiran ikut disimpan, mencari record, menandai record sebagai reviewed setelah memeriksanya, dan menghapus record satu per satu. Jawaban yang menggunakan memori menampilkan jumlah serta judul sumber yang dipakai.

Retrieval hanya berjalan ketika klien mengirim `memory_enabled: true`. Maksimal empat record dan sekitar 7.000 karakter dimasukkan ke konteks sebelum inferensi, dengan provenance dan penanda data tidak tepercaya. Rute pencarian web/media langsung tidak menggunakan memori chat.

Lampiran hanya diindeks jika pengguna memilih opsi sertakan lampiran, ID lampiran valid dan berasal dari percakapan yang sama, serta ekstraksi lokal menghasilkan teks. File gambar/audio/video yang belum memiliki hasil ekstraksi tidak diklaim sudah dipahami.

## Batas Continuous Learning

Knowledge retrieval memberi model akses ke informasi baru tanpa mengubah bobot model. Fine-tuning/LoRA adalah jalur terpisah: dataset harus ditinjau dan divalidasi, training dijalankan eksplisit, hasil dievaluasi, dan versi model dipromosikan dengan mekanisme rollback. Percakapan tidak otomatis melatih bobot model.


## Peninjauan kualitas pengetahuan

Setiap record baru berstatus `unverified`. Native Chat secara default hanya mengambil record berstatus `reviewed`; pengguna dapat mematikan filter ini secara sadar untuk memakai juga data yang belum ditinjau. Dari hasil pencarian pada Settings, pengguna dapat menandai record sebagai reviewed setelah memeriksa isinya. Status reviewed berarti ditinjau manusia, bukan bukti kebenaran independen. Sistem tidak otomatis memberi status verified.
