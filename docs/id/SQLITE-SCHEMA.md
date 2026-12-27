# Skema Model Store SQLite

Penyimpanan tensor kanonis berada di src/sifo/storage/model_store.py, versi skema 1. SQLite menyimpan metadata dan chunk BLOB terkompresi dengan checksum independen; Git menyimpan kode, dokumentasi skema, manifes, dan workflow. Tidak diperlukan sidecar .data atau penyimpanan kanonis kedua.

Tabel:
- model_store_meta(key,value): versi skema.
- models(model_id, upstream_name, upstream_revision, license, manifest_json, created_at): asal-usul model.
- tensors(tensor_id, model_id, tensor_name, dtype, shape_json, layer_index, byte_length, chunk_count, sha256): katalog tensor.
- tensor_chunks(tensor_id, chunk_index, raw_size, codec, checksum, payload): byte chunk berurutan dan data integritas.

Setiap chunk diperiksa terhadap ukuran mentah dan SHA-256; verify_tensor memeriksa ukuran serta digest tensor penuh. Perubahan skema membutuhkan migrasi transaksional berversi. Kuantisasi masa depan harus mencatat skema, ukuran blok, scale/zero-point, axis, dan asal-usul sumber.

## Pembacaan acak dengan batas

API penyimpanan menyediakan read_tensor_range(model_id, tensor_name, offset, length). API memindai indeks chunk yang kecil, mengambil hanya BLOB yang beririsan dengan rentang yang diminta, memverifikasi checksum setiap chunk terpilih, serta menerapkan batas eksplisit ukuran baca dan ukuran dekompresi.

Ini adalah primitif penyimpanan untuk virtual GGUF reader berbasis SQLite; ini bukan parser GGUF atau integrasi Ollama dengan sendirinya.

## Artefak Virtual GGUF

GGUF hasil konversi diurai menjadi blok metadata asli dan payload tiap tensor. Metadata disimpan sebagai aset SQLite kecil; tiap tensor disimpan sebagai tensor terpisah dengan checksum, tipe GGML, dan dimensinya. File GGUF monolitik asli tidak dipertahankan.

SQLiteVirtualGGUF membangun ulang header serta deskriptor tensor dari metadata tersebut dan memetakan rentang byte file ke tensor SQLite individual. Mount FUSE read-only opsional menampilkan model.gguf hasil rekonstruksi tanpa menulis ekspor GGUF permanen.

Jembatan ini bukan backend native Ollama. Ollama standar tetap dapat menyalin file hasil mount ke penyimpanan modelnya sendiri; itu berbeda dari menjalankan tensor SQLite secara langsung.
