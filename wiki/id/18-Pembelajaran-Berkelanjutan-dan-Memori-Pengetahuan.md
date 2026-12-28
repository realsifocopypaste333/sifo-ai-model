# Pembelajaran Berkelanjutan dan Memori Pengetahuan

Native Chat SIFO dapat menggunakan memori pengetahuan SQLite yang persisten lintas percakapan. Fitur ini membuat catatan dan teks dokumen yang telah disetujui dapat ditemukan kembali pada pertanyaan berikutnya tanpa mengubah bobot model.

## Alur kerja

1. Pengguna membuka Settings dan secara eksplisit menyimpan percakapan aktif.
2. Pengguna dapat memilih secara terpisah apakah teks hasil ekstraksi dari lampiran percakapan ikut disimpan.
3. SIFO menormalisasi teks dan menghapus duplikasi dengan SHA-256, lalu menyimpannya ke knowledge.sqlite3.
4. Record baru berstatus unverified. Pengguna dapat mencari memori dan menandai record sebagai reviewed setelah memeriksa isinya.
5. Saat retrieval diaktifkan, Native Chat mencari record yang tersimpan sebelum inferensi. Secara default hanya record reviewed yang digunakan. Hasil dibatasi dan diberi label sebagai data rujukan tidak tepercaya.

## Kontrol Settings

- **Use saved knowledge in answers:** mengaktifkan atau menonaktifkan retrieval memori untuk chat.
- **Use reviewed knowledge only:** aktif secara default; mencegah isi chat dan dokumen yang belum ditinjau masuk ke konteks model.
- **Include extracted attachment text:** persetujuan terpisah saat menyimpan percakapan.
- **Save this conversation:** menyimpan pesan user dan assistant yang memenuhi syarat setelah pengguna menekan tombol.
- **Search saved knowledge:** mencari memori lokal bersama serta menampilkan sumber dan tingkat kepercayaan.
- **Mark reviewed / Delete:** menandai record sebagai reviewed setelah konfirmasi atau menghapusnya setelah konfirmasi.

## API native

| Metode | Rute | Deskripsi |
|---|---|---|
| GET | /api/memory | Statistik memori |
| GET | /api/memory/search?q=... | Mencari record |
| POST | /api/memory/remember | Menyimpan chat yang disetujui dan teks lampiran opsional |
| POST | /api/memory/review | Menandai record sebagai reviewed |
| POST | /api/memory/forget | Menghapus record |

Permintaan API yang mengubah data wajib mengirim approved: true. Native bridge melakukan pemeriksaan same-origin bila header Origin tersedia. Bridge ini dirancang untuk layanan lokal, bukan sistem identitas multi-pengguna.

API chat mengaktifkan retrieval melalui memory_enabled: true. Default reviewed-only dapat dinyatakan dengan memory_reviewed_only: true; nilai false secara sadar menyertakan record yang belum ditinjau. Respons mencantumkan jumlah dan ringkasan sumber rujukan yang digunakan.

## Batas kemampuan

- Tidak semua chat disimpan otomatis.
- Sistem tidak menganggap semua jawaban assistant sebagai fakta.
- Menyimpan gambar tidak membuat model memahami piksel; menyimpan audio tidak berarti otomatis ditranskripsikan; menyimpan video tidak berarti otomatis dipahami. Hanya teks hasil ekstraksi yang dapat dimasukkan ke memori lampiran.
- Fitur ini tidak melatih ulang bobot model native. Pelatihan LoRA tetap merupakan proses terpisah yang dikurasi dan dievaluasi.
- Sistem saat ini belum menyediakan otorisasi multi-pengguna atau pemisahan tenant.

Lihat catatan implementasi teknis di ../../docs/id/CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md untuk API storage, batas ukuran, model kepercayaan, dan operasional.
