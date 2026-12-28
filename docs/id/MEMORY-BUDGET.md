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

Tile proyeksi menggunakan kunci nama tensor dan rentang baris. Checkpoint mengisi cache metadata tensor dari inventaris yang sudah tersedia, sehingga query metadata tidak diulang untuk setiap tile dan token. Pembacaan rentang terbatas menggunakan satu query SQL window untuk mencari dan mengambil seluruh payload chunk yang berpotongan, bukan memindai metadata chunk di Python lalu menjalankan satu query payload untuk setiap chunk. Pembacaan pertama memverifikasi SHA-256 chunk tersimpan dan mendekode BF16 menjadi FP32. Runtime kini mengaktifkan LRU tile proyeksi hanya jika seluruh working set dense-projection dapat masuk ke anggaran RAM yang dikonfigurasi. Jika tidak muat, cache parsial dilewati: decode autoregresif melewati semua proyeksi dengan urutan yang sama untuk setiap token, sehingga LRU yang terlalu kecil akan membuang layer awal sebelum token berikutnya dapat menggunakannya kembali dan hanya menghabiskan RAM tanpa cache hit yang berguna. Statistik admission, bypass, hit, miss, eviction, dan byte resident tersedia melalui `cache_stats()`.

Inventaris layer untuk vektor normalisasi kecil dan bias attention opsional kini diindeks sekali saat checkpoint dibuka, bukan dengan query metadata layer pada setiap token. Selama prefill prompt, logits vocabulary hanya dihitung untuk token prompt terakhir karena logits sebelumnya tidak digunakan. KV ring sliding-window menyediakan satu atau dua span kronologis zero-copy; attention memproses span tersebut langsung dan hanya menggabungkan array skor yang lebih kecil, sehingga tidak perlu menyalin seluruh K/V setiap kali ring berputar. Konversi K/V ke FP32 dibatasi dalam tile 256 token sehingga konteks panjang tidak memerlukan salinan sementara K/V FP32 berukuran penuh. Grouped-query attention tetap menyimpan K/V dalam kelompok KV head dan menghindari `numpy.repeat`. Pengurutan Top-P dibatasi pada kandidat nonzero setelah filter Top-K, bukan seluruh vocabulary.

Ini adalah optimasi kode pada memori dan I/O, bukan klaim tokens/detik yang sudah terukur pada setiap perangkat RAM 4 GB + VRAM 2 GB. Residensi buffer perangkat Vulkan tetap dibatasi terpisah oleh backend dan harus divalidasi memakai data budget memori perangkat yang nyata. Ukur latensi cold-cache dan warm-cache, peak RSS, penggunaan VRAM, panjang konteks, dan tokens/detik pada perangkat target sebelum menyatakan profil ini lolos kualifikasi produksi.
