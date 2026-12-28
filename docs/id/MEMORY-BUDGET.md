# Anggaran Memori Adaptif

Dokumen ini menjelaskan batas desain dan implementasi untuk inferensi pada perangkat terbatas.

- Kapasitas host berasal dari MemAvailable Linux, dengan margin keselamatan yang dapat dikonfigurasi.
- Kapasitas lokal perangkat diskret harus berasal dari kueri heap/budget Vulkan nyata; jangan menebak VRAM.
- UMA adalah satu pool fisik bersama. Jangan menjumlahkan kapasitas RAM dan VRAM seolah-olah terpisah.
- Backend memasok estimasi layer, aktivasi, dan workspace yang telah diverifikasi.
- Estimasi KV cache untuk penyimpanan K/V standar: 2 × layer × konteks × batch × KV heads × dimensi head × byte per elemen. Pastikan tata letak dan dtype cache OLMo yang tepat terlebih dahulu.
- Alokasi Vulkan tetap memvalidasi alignment, memoryTypeBits, kebutuhan alokasi, dan batas dispatch. Lolos admission bukan jaminan driver berhasil mengalokasikan memori.
- Fallback CPU hanya diizinkan bila RAM host secara independen cukup untuk layer CPU aktif, aktivasi, KV cache, dan cadangan runtime.

Benchmark secara terpisah: RAM 4 GB + VRAM diskret 2 GB (utama), RAM 2 GB + VRAM diskret 2 GB (target peregangan), dan UMA. Catat RSS, efek page-cache, anggaran/penggunaan heap perangkat, I/O SQLite, konteks, latensi prefill/decode, dan token per detik.

Angka tersebut adalah profil pengujian, bukan jaminan universal kemampuan perangkat.
