# Model Data SQLite

Basis data operasional dan basis data tensor model dapat dipisahkan menjadi file SQLite tersendiri agar operasi I/O model tidak menghambat penulisan orkestrasi.

## Basis data operasional

- schema_migrations: versi migrasi yang telah diterapkan.
- runs: identitas eksekusi workflow, status, timestamp, dan metadata.
- tasks: status tugas, dependensi, percobaan, output, dan kesalahan.
- events: riwayat peristiwa/audit yang ditambahkan secara berurutan.
- locks: lease eksekusi dengan batas waktu.

## Basis data model

Basis data model adalah penyimpanan lokal kanonis untuk tensor pralatih yang diimpor.

- models: nama/revisi upstream, lisensi, manifes, referensi tokenizer/konfigurasi.
- tensors: nama tensor, dtype, shape, indeks layer, panjang byte, jumlah chunk, checksum penuh.
- tensor_chunks: BLOB berurutan, ukuran mentah, codec, checksum per chunk.
- model_store_meta: versi skema model store.

Implementasi awal berada di src/sifo/storage/model_store.py. Implementasi mendukung registrasi model, penyisipan tensor berbasis stream, chunk yang dikompresi dan diperiksa secara independen, pembacaan chunk berurutan, rekonstruksi, dan verifikasi integritas.

## Aturan penyimpanan

- Gunakan foreign key, WAL, transaksi terbatas, dan pemeriksaan integritas.
- Simpan basis data model, file staging checkpoint, cache, dan artefak hasil di luar Git.
- Git melacak source, migrasi, manifes model, revisi yang dipatok, dan workflow yang dapat direproduksi.
- Metadata kuantisasi harus eksplisit dan cukup dapat dibalik untuk mendekode representasi penyimpanan yang dipilih; jangan memberi label byte terkuantisasi seolah-olah dtype aslinya.
- SQLite hanya menyediakan penyimpanan. Adapter komputasi harus membaca chunk dan menjalankan model; penyimpanan BLOB saja bukan inferensi out-of-core.
