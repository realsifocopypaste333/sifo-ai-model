# P8 — Memori Hierarkis Adaptif & Inferensi Konteks Panjang

**Status:** Fondasi P8.1 sedang dikerjakan. Dokumen ini adalah kontrak desain dan implementasi, bukan klaim bahwa attention native jutaan token atau OLMo 3 GPU-resident penuh sudah tersedia.

**Basis:** `sifo-ai-native-004` setelah merge P7  
**Branch kerja:** `p8-adaptive-hierarchical-memory`

## Tujuan

1. Membatasi penggunaan RAM host, memori perangkat Vulkan, dan cache disk yang dapat dibangun ulang.
2. Memesan memori inferensi wajib sebelum cache opsional diterima.
3. Menerima cache opsional secara deterministik berdasarkan prioritas dan byte yang tersedia.
4. Memperlakukan UMA sebagai satu pool memori fisik bersama; jangan menjumlahkan tampilan RAM dan VRAM.
5. Gagal secara tertutup jika alokasi wajib inferensi Vulkan tidak muat. Jangan menurunkan aritmetika model ke CPU biasa.
6. Membangun dukungan koleksi pengetahuan besar melalui indeks dan retrieval tanpa memalsukan batas native attention checkpoint.

## Fondasi P8.1 yang ditambahkan

`src/sifo/runtime/memory_manager.py` menyediakan planner murni dan deterministik:

- Snapshot hardware memuat RAM tersedia, anggaran/penggunaan memori perangkat Vulkan, ruang disk bebas, klasifikasi UMA, dan identitas perangkat.
- Kebutuhan host wajib mencakup staging, dekompresi, dan cadangan runtime.
- Kebutuhan perangkat wajib mencakup KV, aktivasi, workspace, dan cadangan runtime.
- Kandidat cache opsional mendeklarasikan tier, ukuran byte, prioritas, dan tujuan.
- Admission stabil: prioritas menurun, lalu nama cache secara leksikografis.
- Admission cache disk menyisakan ruang bebas sebagai cadangan dan cache tetap bersifat disposable.
- Kekurangan memori wajib menghasilkan `MemoryAdmissionError`; planner tidak memilih fallback aritmetika model CPU.

Ini baru tahap perencanaan. Modul belum mengalokasikan buffer Vulkan, membuat isi cache, atau mengubah jalur inferensi yang ada. Integrasi produksi harus menggunakan query memori Vulkan yang aktual dan aturan fence/lifetime resource yang sudah berlaku.

## Tingkat memori

| Tier | Lokasi | Isi yang dituju | Status sumber |
|---|---|---|---|
| L0 | Memori perangkat Vulkan | Tile bobot/proyeksi aktif, aktivasi, KV per-request | State runtime yang dapat dibangun ulang |
| L1 | RAM host | Staging terbatas, dekompresi, metadata/vector cache kecil | State runtime yang dapat dibangun ulang |
| L2 | Disk lokal / mmap | Tile proyeksi terverifikasi dan cache disposable lain | Dapat dibangun ulang dari SQLite |
| L3 | SQLite knowledge store + indeks | Dokumen asli, metadata chunk, provenance, ringkasan | Data persisten kanonis |

Tensor model tetap bersumber dari checkpoint SQLite immutable yang checksum-nya diverifikasi. Attachment pengetahuan dan indeks dipisahkan dari record tensor model.

## Urutan milestone P8

### P8.1 — Fondasi admission
- Tambahkan perencanaan anggaran multi-tier deterministik.
- Uji reservasi wajib, prioritas opsional, cadangan disk, perhitungan UMA, dan perilaku fail-closed.
- Jangan hubungkan planner ke produksi sampai input adapter diverifikasi.

### P8.2 — Observabilitas dan lifecycle cache
- Identitas cache mencakup revisi model, tensor, dtype/kuantisasi, shape, rentang tile, dan versi skema cache.
- Catat requested/admitted/bypassed/hit/miss/evicted/corrupt secara terpisah, termasuk byte.
- Setiap eviction GPU harus menunggu pekerjaan Vulkan selesai; jangan mendaur ulang buffer yang masih dipakai.
- Tambahkan tes isolasi request konkuren dan cancellation.

### P8.3 — Admission cache projection/weight
- Telusuri jalur SQLite tile -> host staging -> Vulkan upload -> eksekusi proyeksi.
- Perbaiki ketidaksesuaian ketika pembacaan proyeksi native melewati sidecar/file cache atau admission cache tetap nonaktif.
- Gunakan ulang tile GPU kompatibel yang sudah resident saat decode.
- Pertahankan BF16 sebagai referensi kebenaran; uji cache INT8 per-output-channel secara terpisah dengan gerbang numerik dan kualitas tugas.
- Buktikan pengurangan nyata pada pembacaan SQLite dan byte upload host-ke-device.

### P8.4 — Paged KV per-request
- Pertahankan jadwal layer OLMo 3 3:1 sliding-window/full-attention yang tepat.
- Gunakan ring terbatas untuk layer SWA dan allocator blok/page untuk full-attention jika semantiknya memungkinkan.
- Beri tag blok dengan revisi model, ID request/generation, layer, posisi absolut, dtype, dan generasi alokasi.
- Uji wraparound, sesi konkuren, cancellation, reuse setelah fence, dan kesetaraan logits dengan tanpa cache.
- Jangan menganggap semua layer bisa memakai ring 4.096 token: layer full-attention mempertahankan histori yang dibutuhkan.

### P8.5 — Prefill adaptif dan tiled attention
- Pilih ukuran chunk berdasarkan headroom host/perangkat dan batas kernel terukur.
- Terapkan antrean terbatas dan backpressure pada pembacaan SQLite, dekompresi, upload, dan dispatch.
- Overlap read/upload hanya jika slot staging dan sinkronisasi Vulkan aman.
- Bandingkan chunked prefill dengan referensi untuk hidden state, logits, dan token ID yang dihasilkan.

### P8.6 — Memori pengetahuan jutaan token
- Simpan dokumen sebagai sumber immutable yang di-hash dengan provenance tiap chunk.
- Bangun indeks leksikal dan semantik dengan embedding berversi serta identitas model eksplisit.
- Ambil chunk relevan, konteks tetangga, dan sitasi sumber; lakukan reranking dan deduplikasi.
- Ringkasan hierarkis harus dapat ditelusuri ke chunk sumber; ringkasan buatan model bukan sumber kebenaran.
- Terapkan batas tenant/percakapan, semantik penghapusan, kuota, dan isolasi parser.
- Laporkan jumlah token korpus yang diindeks terpisah dari token yang masuk ke native attention model.

### P8.7 — Kualifikasi hardware dan rilis
- Jalankan software Vulkan dan physical Vulkan sebagai lingkungan terpisah dengan label yang jelas.
- Catat GPU, driver, fitur Vulkan, memory heap, revisi model, context, batch, anggaran cache, peak RSS/VRAM/UMA, byte transfer, TTFC, latensi prefill/decode, dan token/detik.
- Wajibkan parity, integritas cache, lifecycle, cancellation, keselamatan memori, dan gerbang regresi.
- Jangan mengklaim inferensi GPU-resident penuh sampai semua operator transformer dan gerbang residency aktivasi/KV lulus.

## Batas kebenaran untuk jutaan token

Batas arsitektur model OLMo 3 yang dipatok adalah 65.536 token. P8 tidak boleh mengklaim indeks memori eksternal mengubah checkpoint ini menjadi model native-attention satu juta token.

Target jutaan token berarti SIFO dapat mengindeks dan mencari korpus berisi jutaan token, mengambil bukti untuk pertanyaan, lalu menyusun prompt terbatas bagi model. Native attention tetap berada di bawah batas checkpoint yang dipilih, kecuali model lain dengan konteks lebih panjang benar-benar diimpor dan dikualifikasi.

## Invarian rilis

- SQLite tetap menjadi sumber otoritatif tensor model.
- Korupsi cache terdeteksi dan data cache dapat dibangun ulang.
- Tidak ada antrean tanpa batas atau pertumbuhan alokasi implisit.
- Kapasitas UMA tidak dihitung ganda.
- Tidak ada fallback aritmetika model CPU pada jalur yang mewajibkan Vulkan.
- Tidak ada reuse/free alokasi GPU sebelum pekerjaan yang dikirim selesai.
- Tidak ada truncation konteks atau retrieval omission secara diam-diam.
- Setiap jawaban dari pengetahuan eksternal dapat menunjuk chunk sumbernya.
- Klaim performa terikat pada hardware bernama dan workload yang dapat direproduksi.

## Batasan saat ini

P8.1 baru berupa fondasi planner dan tes. Tahap ini belum terhubung ke keputusan allocator Vulkan, belum memperbaiki admission projection cache, belum menambahkan paged KV, belum mengimplementasikan semantic retrieval, dan belum menyediakan native attention jutaan token. Semua itu merupakan milestone terpisah yang harus diukur sendiri.
