# Pipeline Kinerja dan Integritas SHA-256 SIFO

## Tujuan

SIFO mempertahankan SHA-256 sebagai digest kanonis untuk chunk tensor hasil impor dan tensor lengkap. Tujuannya mempercepat jalur integritas tanpa melemahkan validasi, mengubah semantik digest, atau menambah dependensi kriptografi pihak ketiga yang wajib.

## Implementasi

- `src/sifo/storage/sha256.py` menjadi modul utilitas hash tunggal. Modul memakai `hashlib.sha256` dari CPython, yang menggunakan penyedia hashing native platform ketika tersedia, biasanya OpenSSL. Implementasi aktif dan versi OpenSSL dicatat agar benchmark dapat direproduksi.
- `TensorSHA256` memperbarui digest tensor lengkap dan digest chunk saat ini langsung dari buffer view yang sama. Tidak perlu menggabungkan seluruh tensor atau membuat objek bytes Python kedua khusus untuk hashing chunk.
- Pemecah chunk model store menghasilkan irisan memoryview read-only untuk chunk utuh yang sudah tersedia di buffer sumber. Alokasi hanya diperlukan saat chunk harus dirangkai dari batas beberapa sumber.
- Pembacaan rentang dan pembacaan chunk berurutan memakai helper `sha256_hex` yang sama agar perilaku verifikasi konsisten.
- Helper hashing file menggunakan pembacaan inkremental atau `hashlib.file_digest`; helper tidak memuat seluruh checkpoint ke RAM.

## Aturan integritas

Digest tensor lengkap dan digest per-chunk adalah nilai SHA-256 independen. Salah satunya tidak dapat direkonstruksi dari yang lain. Karena itu impor memperbarui kedua konteks digest saat setiap raw chunk sudah berada di memori. Pembacaan tetap memverifikasi setiap raw chunk yang disentuh sebelum mengembalikan byte. `verify_tensor` lengkap tetap memeriksa semua chunk dan digest tensor penuh.

Jangan mengganti SHA-256 dengan hash non-kriptografis, melewati verifikasi, atau menyimpan hasil verifikasi untuk storage mutable hanya demi throughput. Akselerasi opsional harus mempertahankan output SHA-256 kanonis dan gagal secara aman ketika terjadi error.

## Benchmark

Jalankan pada perangkat target, bukan hanya di CI:

```bash
python scripts/bench_sha256.py --mib 256 --chunk-mib 4 --iterations 7
```

Laporan mencakup provider aktif dan throughput median untuk hashing tensor penuh sekali jalan, hashing tensor penuh secara streaming, serta checksum tensor penuh dan per-chunk secara bersamaan. Bandingkan hasil pada CPU, build Python, mode daya, dan ukuran input yang sama. Ukur juga impor model dan pembacaan rentang secara end-to-end karena I/O SQLite dan kompresi dapat lebih dominan daripada waktu SHA-256 mentah.

## Penerimaan perangkat keras

Untuk profil perangkat terbatas, catat:
- Model CPU, dukungan set instruksi, versi Python, dan versi OpenSSL.
- MiB/detik SHA-256 untuk beberapa ukuran chunk.
- Throughput impor, latensi pembacaan rentang cold/warm, dan utilisasi CPU.
- Peak RSS serta pertumbuhan file database dan WAL SQLite.
- Penolakan yang benar terhadap chunk rusak dan metadata tensor penuh yang tidak cocok.

Target RAM 4 GB + VRAM 2 GB adalah profil benchmark, bukan jaminan kinerja universal. Ekstensi native atau provider alternatif hanya boleh ditambahkan jika pengukuran berulang mengungguli jalur hashlib native yang ada pada perangkat keras yang didukung dan menghasilkan vektor SHA-256 standar yang identik.
