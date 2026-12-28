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


## Optimasi eksekusi OLMo 3 untuk memori terbatas

Model OLMo 3 native kini memilih batas cache tensor hasil decode dan cache tile proyeksi berdasarkan MemAvailable Linux yang dibaca saat runtime, dengan batas atas konservatif. Cache tile proyeksi default dibatasi maksimal 320 MiB dan diisi secara lazy; cache tensor normalisasi yang lebih kecil dibatasi maksimal 32 MiB. Pemanggil dapat mengatur kedua batas secara eksplisit atau menonaktifkan cache dengan anggaran nol byte. Ukuran tile proyeksi dapat diatur terpisah dan default-nya 8 MiB.

Tile proyeksi menggunakan kunci nama tensor dan rentang baris. Pembacaan pertama tetap memverifikasi SHA-256 chunk tersimpan dan mendekode BF16 menjadi FP32. Cache hit saat warm-up memakai ulang tile hasil verifikasi untuk langkah decode berikutnya, sehingga pembacaan SQLite, dekompresi, dan hashing tidak diulang selama checkpoint tetap immutable. Statistik hit, miss, eviction, dan byte resident tersedia melalui `cache_stats()`. `close()` melepaskan kedua cache.

Grouped-query attention mempertahankan tensor K/V dalam kelompok KV head dan melakukan broadcasting kelompok query di operasi einsum; tidak lagi memperluas K/V dengan `numpy.repeat`. KV ring cache mengembalikan slice kronologis zero-copy sebelum wraparound, dan hanya menggabungkan dua span ketika ring telah berputar. Perubahan ini mengurangi alokasi sementara, khususnya ketika beberapa query head berbagi satu KV head.

Ini adalah optimasi kode pada memori dan I/O, bukan klaim tokens/detik yang sudah terukur pada setiap perangkat RAM 4 GB + VRAM 2 GB. Residensi buffer perangkat Vulkan tetap dibatasi terpisah oleh backend dan harus divalidasi memakai data budget memori perangkat yang nyata. Ukur latensi cold-cache dan warm-cache, peak RSS, penggunaan VRAM, panjang konteks, dan tokens/detik pada perangkat target sebelum menyatakan profil ini lolos kualifikasi produksi.
