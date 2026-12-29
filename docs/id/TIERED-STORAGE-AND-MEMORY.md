# Pengelola Penyimpanan Bertingkat, Kompresi, dan Memori SIFO

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Tujuan

SIFO harus menjaga model lengkap dan status runtime persisten di luar memori kerja yang langka sejauh memungkinkan. SQLite-Git menjadi control plane untuk tata letak penyimpanan, integritas, kebijakan cache, siklus hidup, dan pemulihan. Penyimpanan berbasis disk tidak menghilangkan kebutuhan memori bagi komputasi aktif; runtime harus menganggarkan memori itu secara eksplisit.

## Tier penyimpanan

1. **Arsip dingin (.7z):** representasi opsional untuk arsip, backup, dan transportasi. Bukan format tensor random-access live. Pemulihan harus mengalirkan anggota satu demi satu; jangan mengekstrak seluruh model ke RAM.
2. **Penyimpanan chunk tensor terkompresi:** representasi model live yang dibagi menjadi chunk independen. Utamakan Zstandard setelah benchmark; tiap chunk memiliki codec/versi, panjang terkompresi/tidak terkompresi, checksum, identitas tensor, offset, dan asal-usul. Baca/dekompresi hanya chunk yang diminta.
3. **Katalog dan controller SQLite:** metadata otoritatif manifes model, pemetaan tensor-ke-chunk, tier penyimpanan, integritas, frekuensi akses, cache residency, pin count, prefetch, eviction, dan pekerjaan migrasi. Hindari BLOB raksasa dan materialisasi seluruh model.
4. **Cache host panas:** cache RAM yang benar-benar dibatasi untuk chunk tensor terdekode, staging buffer, dan operasi yang sedang berjalan.
5. **Cache perangkat panas:** alokasi VRAM Vulkan yang dibatasi untuk bobot, aktivasi, dan buffer kerja yang sedang diperlukan; Vulkan wajib untuk inferensi jika GPU kompatibel tersedia.

Git memberi versi pada kode, skema, manifes, kebijakan, konfigurasi codec, dan metadata reproduksibel. Git tidak boleh menyimpan bobot model, database SQLite runtime, sesi privat, atau isi cache.

## Kebijakan 7-Zip

7-Zip berguna untuk arsip offline yang ringkas, bundel distribusi, dan backup. Jangan menganggapnya menyediakan pembacaan tensor sembarang secara efisien. Arsip solid dapat memerlukan dekompresi data sebelumnya untuk mengakses sebuah anggota, sehingga tidak cocok untuk random access yang sensitif latensi.

Pipeline impor/pemulihan harus mengalirkan entri arsip, memvalidasi keamanan path, inventaris anggota, ukuran dan hash, lalu menulis chunk yang dapat dialamatkan independen. Ekstraksi wajib menerapkan kuota disk dan menolak traversal path, anggota duplikat/konflik, serta file tak terduga. Arsip .7z adalah artefak sumber/backup opsional, bukan dependensi runtime.

## Kebijakan codec chunk live

- Benchmark level Zstandard dan alternatif memakai blok tensor OLMo yang representatif.
- Optimalkan pembacaan acak terbatas dan throughput dekompresi, bukan rasio kompresi arsip maksimum saja.
- Catat codec serta versinya per chunk agar codec dapat berkembang tanpa menulis ulang seluruh model sekaligus.
- Pertahankan dtype, shape, byte order, dan hash sumber tensor asli; tensor terkuantisasi harus diidentifikasi sebagai artefak turunan dengan kalibrasi/asal-usul sendiri.
- Verifikasi hash terkompresi dan tidak terkompresi saat impor, serta saat baca sesuai kebijakan integritas.
- Dukung impor chunk transaksional/resumable dan garbage collection chunk sementara yang tidak direferensikan.

## Kebijakan cache yang dikelola SQLite

SQLite memiliki kebijakan dan telemetri; bukan berarti setiap byte cache harus disimpan di SQLite.

- Pisahkan anggaran cache halaman SQLite, cache halaman OS, cache tensor terdekode, buffer host yang dipin, alokasi perangkat Vulkan, aktivasi, dan KV cache.
- Terapkan batas keras, high/low watermarks, admission control, dan backpressure.
- Gunakan kebijakan sadar-biaya yang mempertimbangkan recency, frequency, biaya dekompresi, latensi disk, ukuran tensor, dan penggunaan ulang yang diharapkan. LRU dasar hanya fallback.
- Pin chunk hanya selama operasi membutuhkannya; lepaskan pin saat sukses, batal, atau error.
- Evict hanya entri yang tidak dipin. Hindari salinan terdekode ganda lintas worker.
- Prefetch hanya bila pola akses dan memori membenarkan; batalkan baca spekulatif saat tekanan memori.
- Sesuaikan konkurensi, prefetch, dan target cache dengan tekanan memori terukur serta batas perangkat.
- Tampilkan RSS saat ini/puncak, hit/miss cache, eviction, waktu dekompresi, throughput disk, alokasi Vulkan, dan penggunaan KV.

## KV cache dan konteks

KV cache adalah status inferensi mutable, bukan bobot model immutable. KV cache membutuhkan anggaran dan kebijakan tersendiri. Pertahankan working set aktif pada memori tercepat yang layak; penyimpanan spill ke host/disk hanya setelah benchmark kebenaran dan latensi. Jangan mengklaim panjang konteks arbitrer dapat dimuat hanya karena bobot model berbasis disk. Admission control harus memperkirakan KV, aktivasi, workspace, dan konkurensi sebelum menerima pekerjaan.

## Siklus hidup penyimpanan

Temukan sumber -> verifikasi -> impor/arsip streaming -> chunk -> kompres -> hash -> commit transaksi katalog -> validasi inventaris -> tandai model tersedia.

Pembacaan:

resolve tensor -> cari peta chunk -> periksa cache terbatas -> baca chunk terkait -> verifikasi -> dekompresi -> pin/gunakan -> lepaskan -> perbarui telemetri.

Migrasi tier dan compaction harus resumable serta transaksional. Model tidak boleh runnable selama chunk wajib hilang atau belum diverifikasi.

## Kriteria penerimaan

- Tidak mengekstrak seluruh model atau men-staging seluruh model di RAM pada saat impor/inferensi.
- Pembacaan irisan tensor hanya menyentuh chunk yang diperlukan, bukan seluruh arsip.
- Semua kelas cache memiliki batas keras yang dapat dikonfigurasi secara terpisah dan penggunaan puncak yang dapat diamati.
- Pembatalan dan error melepaskan pin serta buffer.
- Chunk rusak/hilang/tidak cocok gagal secara aman dengan diagnostik yang dapat ditindaklanjuti.
- Pemulihan arsip bersifat streaming, dibatasi kuota, dan aman terhadap path.
- Benchmark kompresi melaporkan rasio, latensi random read, CPU dekompresi, peak RAM, dan I/O disk.
- Benchmark workload melaporkan peak RSS/VRAM termasuk KV cache, aktivasi, runtime, dan buffer.
- Target RAM 2 GB + VRAM 2 GB adalah target penerimaan yang harus diukur, bukan jaminan.

## Status

Dokumen ini mendefinisikan desain yang diperlukan. Dokumen ini tidak mengklaim integrasi 7-Zip, pengelolaan cache adaptif, migrasi tier, atau jalur inferensi memori terbatas lengkap sudah diterapkan.


## Penempatan komputasi wajib

Penyimpanan bertingkat boleh melakukan paging tensor model dari SQLite melalui staging RAM yang dibatasi, tetapi tidak boleh memindahkan komputasi model ke CPU ketika GPU fisik kompatibel Vulkan tersedia. Tekanan VRAM mengubah ukuran tile/residensi cache atau menyebabkan kegagalan admission yang jelas; tekanan tersebut tidak mengizinkan fallback inferensi CPU diam-diam. Inferensi CPU hanya untuk mesin tanpa GPU fisik kompatibel Vulkan.
