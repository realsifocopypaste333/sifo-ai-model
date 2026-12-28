# SIFO Continuous Learning & Knowledge Memory

## Status

`SQLiteKnowledgeMemory` menambahkan memori pengetahuan lokal yang persisten dan dapat dicari lintas percakapan. Database ini terpisah dari bobot model, riwayat chat browser, lampiran, serta orkestrasi Git. Penyimpanan dan penghapusan membutuhkan persetujuan eksplisit.

**Batas implementasi yang jujur:** modul ini belum otomatis mengimpor seluruh riwayat browser, mengekstrak setiap lampiran, atau menyisipkan hasil retrieval ke prompt inferensi. Integrasi server/UI dan prompt masih merupakan tahap lanjutan. Gunakan API Python modul ini setelah persetujuan pengguna.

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

## Integrasi berikutnya

- Endpoint persetujuan, pencarian, statistik, ekspor, retensi, dan penghapusan massal.
- UI untuk menyetujui/menolak penyimpanan chat dan lampiran.
- Retrieval prompt dengan token budget, provenance, dan pemisahan instruksi.
- Ingestion multimodal berdasarkan extractor yang benar-benar tersedia.
- Pipeline dataset LoRA terkurasi yang terpisah dari knowledge memory.
- Evaluasi kualitas retrieval, prompt-injection, backup/pemulihan, migrasi, dan uji beban.

## Privasi dan keamanan

Database lokal dapat berisi data sensitif. Lindungi izin filesystem, jangan mencatat konten mentah ke log, tetapkan kebijakan retensi dan backup deployment, serta sediakan penghapusan. Teks hasil retrieval bisa berisi prompt injection: jangan pernah menaikkannya menjadi instruksi sistem atau menjalankan kode di dalamnya.
