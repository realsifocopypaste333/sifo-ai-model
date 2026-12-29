# Format Paket Model SIFO dan Jembatan Kompatibilitas Ollama

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Tujuan

SIFO memiliki format model portabel sendiri dan lapisan presentasi yang kompatibel dengan klien Ollama. Model tetap merupakan model SIFO. Ollama adalah permukaan kompatibilitas klien/protokol, bukan pemilik atau eksekutor model.

## Paket native: .sifomodel

Paket pertukaran kanonis berupa bundel direktori dengan akhiran .sifomodel:

~~~text
contoh.sifomodel/
  manifest.json
  tensors/
    shard-00000.sqlite
  integrity/
    SHA256SUMS
~~~

Exporter saat ini menyimpan bobot dan aset model sebagai catatan tensor yang terindeks secara independen di shard SQLite. Catatan aset memakai awalan khusus __asset__/ (contoh: __asset__/tokenizer.json). Kumpulan aset tepatnya bergantung pada arsitektur/tugas. Versi paket mendatang dapat membagi paket besar ke beberapa shard SQLite atau merujuk chunk berbasis konten yang sudah ada di penyimpanan terfederasi SIFO. Bobot model tidak dimasukkan ke Git.

## Kontrak manifes

manifest.json memakai skema sifo.model-package/v1 dan berisi:
- ID model SIFO immutable, nama tampilan, versi, dan revisi paket;
- sumber upstream, revisi sumber immutable, lisensi, dan asal-usul;
- keluarga arsitektur, ID arsitektur/config, tugas, dan modalitas;
- skema SIFO Model IR serta ID/versi adapter;
- inventaris tensor: nama, shape, dtype, layout, lokasi chunk/shard, jumlah byte, SHA-256;
- inventaris aset tokenizer/prosesor/template beserta hash;
- garis keturunan kuantisasi dan pemetaan tensor sumber bila berlaku;
- ABI runtime minimum, operator wajib, persyaratan Vulkan wajib dan klaim fallback CPU-only, dan fitur yang tidak didukung;
- profil sumber daya RAM/VRAM/konteks/KV yang diukur atau diestimasi;
- inventaris integritas paket dan metadata tanda tangan bila tersedia.

Impor bersifat transaksional pada tingkat registry model: staging, validasi setiap jalur manifes terhadap traversal/symlink, verifikasi ukuran/hash dan kontrak arsitektur, ingest chunk, verifikasi salinan tersimpan, baru kemudian terbitkan model sebagai tersedia. Impor terputus harus dapat dilanjutkan atau dibatalkan. Model tidak boleh diumumkan dapat dijalankan hanya karena paket berhasil diparse.

## Hubungan dengan penyimpanan

Bundel .sifomodel adalah unit pertukaran/ekspor portabel, bukan tata letak runtime live yang wajib. Saat impor, SIFO dapat mendistribusikan chunk tensor ke database/tier penyimpanan SQLite terfederasi dan mempertahankan asal-usul paket beserta hash konten. Pembacaan tensor live menggunakan chunk yang dapat dialamatkan independen dan cache terbatas.

7-Zip dapat membungkus paket untuk transportasi/backup dingin, tetapi tidak boleh menjadi mesin tensor random-access live.

## Jembatan Ollama: model tampak standar bagi klien

CLI Ollama biasa tidak memuat format tensor kustom sembarang dari disk. CLI berbicara dengan server HTTP Ollama; model runner daemon Ollama standar bukan backend pluggable untuk .sifomodel. Integrasi yang didukung:
1. SIFO mengimpor dan menjalankan .sifomodel sendiri.
2. SIFO memulai layanan kompatibilitasnya sendiri dengan sifo ollama-native-serve.
3. Layanan menerapkan endpoint HTTP kompatibel Ollama dan melaporkan ID model SIFO melalui GET /api/tags.
4. CLI/aplikasi Ollama terhubung ke endpoint layanan SIFO. Model muncul dalam ollama list dan dapat dipilih dengan ollama run.
5. Permintaan diarahkan ke eksekutor native SIFO dan penyimpanan tensor SQLite.

Contoh:

~~~bash
sifo ollama-native-serve --host 127.0.0.1 --port 11435 --backend vulkan
OLLAMA_HOST=http://127.0.0.1:11435 ollama list
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo/olmo3:stage4
~~~

Port dapat dikonfigurasi dan terpisah dari layanan Ollama pengguna. Jembatan tidak mengubah, menghentikan, memulai ulang, membungkus, atau mem-proxy ke layanan tersebut. Variabel lingkungan CLI memilih server; itu tidak mengubah daemon Ollama standar menjadi runtime SIFO.

## Dua arti “kompatibel Ollama”

- **Kompatibilitas protokol/klien (tujuan):** SIFO berbicara API HTTP Ollama; CLI resmi melihat nama model dan dapat menjalankannya dengan menghubungkan ke SIFO.
- **Kompatibilitas file model Ollama native (tidak diklaim):** menempatkan .sifomodel di direktori model Ollama atau menjalankan ollama serve standar tidak membuat Ollama mengeksekusi tensor SIFO. Itu membutuhkan antarmuka custom runner/plugin upstream yang benar-benar didukung dan tidak boleh dipalsukan dengan Modelfile menyesatkan atau menyerahkan eksekusi ke llama.cpp.

SIFO dapat menawarkan ekspor opsional ke format lain sebagai artefak interoperabilitas eksplisit; ekspor tersebut bukan model SIFO dan tidak boleh menjadi jalur inferensi ketika pengguna memilih model SIFO.

## Kriteria penerimaan

- Perintah model-export-sifo mengekspor paket dengan manifes, inventaris tensor, shard SQLite, dan hash.
- model-import-sifo memvalidasi serta mengimpor tanpa memuat seluruh model ke RAM.
- Hash rusak, path traversal, adapter tidak didukung, aset hilang, dan ABI runtime tidak kompatibel harus gagal secara aman.
- sifo ollama-native-serve mencantumkan model SIFO melalui /api/tags.
- CLI Ollama resmi list/show/run bekerja terhadap endpoint SIFO untuk operasi yang didukung.
- Trace generasi nyata membuktikan inferensi dilakukan graf Vulkan SIFO (fallback CPU-only hanya tanpa GPU fisik kompatibel Vulkan) dan pembaca tensor SQLite.
- Tidak ada subprocess inferensi Ollama/llama.cpp yang dimulai.
- Instalasi Ollama pengguna, model store, layanan, stack Vulkan, dan konfigurasi tidak berubah.

## Status

Fondasi yang telah diimplementasikan:
- Perintah impor/ekspor .sifomodel dengan shard tensor SQLite, inventaris checksum, validasi path relatif yang aman, streaming chunk tensor berbatas, staging, dan promosi model.
- Server protokol Ollama milik SIFO dengan perintah sifo ollama-native-serve, default localhost port 11435. Server tidak memanggil atau mengubah daemon Ollama standar.
- Graf referensi CPU OLMo 3 Stage 4 untuk tes kebenaran; inferensi produksi wajib Vulkan pada GPU kompatibel dan CPU hanya fallback tanpa GPU tersebut; template chat model native dirender dalam sandbox Jinja.
- CI mencakup round-trip paket, penolakan korupsi, eksekusi graf sintetis, dan perilaku protokol jembatan.

Belum terkualifikasi untuk produksi:
- Checkpoint OLMo 3 nyata yang dipatok belum lulus parity logits/prompt-output terhadap implementasi Transformers resmi.
- Vulkan belum menjalankan attention, RoPE, RMSNorm, atau KV cache pada perangkat.
- Streaming saat ini mengirim respons selesai sebagai satu content chunk; pembatalan, embedding, pull/create/delete/copy, dan endpoint Ollama lain belum selesai.
- Tes end-to-end CLI Ollama resmi dan coexistence dengan hardware Vulkan nyata masih belum tuntas.

Karena itu jembatan ini merupakan subset protokol eksperimental yang telah diimplementasikan, bukan klaim kompatibilitas Ollama penuh atau inferensi OLMo 3 siap produksi.
