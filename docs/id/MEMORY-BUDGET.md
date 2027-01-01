> **KEBIJAKAN RUNTIME ABSOLUT — SEMUA FASE P0–P6**  
> 1. Jika GPU fisik kompatibel Vulkan tersedia, runtime WAJIB memilih GPU fisik tersebut.  
> 2. Jika tidak ada GPU fisik kompatibel Vulkan, runtime WAJIB otomatis menggunakan Mesa Lavapipe/llvmpipe (Software Vulkan). Ini fallback operasional wajib, bukan opsi khusus CI.  
> 3. Jika kedua jalur Vulkan gagal diinisialisasi atau dieksekusi dengan aman, runtime WAJIB berhenti (fail-closed) dengan error yang jelas dan dapat ditindaklanjuti.  
> 4. Fallback komputasi aritmetika/inferensi model ke CPU DILARANG. CPU hanya untuk tokenisasi, I/O SQLite/bobot dan staging terbatas, scheduling/alur kontrol, API, serta decoding teks.  
> 5. Dilarang diam-diam beralih ke CPU untuk aritmetika model, OpenGL, SwiftShader, atau backend non-Vulkan lain.  
> 6. Aturan ini berlaku tanpa pengecualian pada P0, P1, P2, P3, P4, P5, P6, pengembangan, tes, CI, packaging, installer, dan runtime produksi.  
>
> Aturan ini normatif dan mengesampingkan teks historis atau instruksi fase yang bertentangan. Software Vulkan adalah fallback runtime wajib saat GPU fisik kompatibel tidak tersedia; hasilnya tidak boleh disebut akselerasi GPU fisik.

# Anggaran Memori Adaptif

Dokumen ini menjelaskan batas desain dan implementasi untuk inferensi pada perangkat terbatas.

- Kapasitas host berasal dari MemAvailable Linux, dengan margin keselamatan yang dapat dikonfigurasi.
- Kapasitas lokal perangkat diskret harus berasal dari kueri heap/budget Vulkan nyata; jangan menebak VRAM.
- UMA adalah satu pool fisik bersama. Jangan menjumlahkan kapasitas RAM dan VRAM seolah-olah terpisah.
- Backend memasok estimasi layer, aktivasi, dan workspace yang telah diverifikasi.
- Estimasi KV cache untuk penyimpanan K/V standar: 2 × layer × konteks × batch × KV heads × dimensi head × byte per elemen. Pastikan tata letak dan dtype cache OLMo yang tepat terlebih dahulu.
- Alokasi Vulkan tetap memvalidasi alignment, memoryTypeBits, kebutuhan alokasi, dan batas dispatch. Lolos admission bukan jaminan driver berhasil mengalokasikan memori.
- Jika tidak ada GPU fisik kompatibel Vulkan, gunakan Mesa Lavapipe/llvmpipe. Jika software Vulkan gagal atau anggaran memorinya tidak aman, hentikan dengan error admission; jangan beralih ke komputasi model CPU.

Benchmark secara terpisah pada beberapa tingkat RAM/VRAM representatif, termasuk RAM 4 GB + VRAM diskret 2 GB, RAM 2 GB + VRAM diskret 2 GB, dan UMA. Ini adalah konfigurasi pengukuran, bukan persyaratan minimum VRAM. Catat RSS, efek page-cache, anggaran/penggunaan heap perangkat, I/O SQLite, konteks, latensi prefill/decode, dan token per detik.

Angka tersebut adalah profil pengujian, bukan jaminan universal kemampuan perangkat.


## Optimasi eksekusi OLMo 3 untuk memori terbatas

Model OLMo 3 native memilih anggaran cache tensor dan tile proyeksi berdasarkan MemAvailable Linux. Cache tensor normalisasi dibatasi maksimal 32 MiB. Tile proyeksi mempertahankan word BF16 sumber bila checkpoint mendukung jalur ini, sehingga bobot cache menggunakan setengah RAM tile FP32 hasil decode. Anggaran cache proyeksi otomatis menyisakan cadangan minimal 768 MiB dan menyesuaikan cadangan dengan RAM tersedia (maksimal 1,25 GiB), kemudian menerima hingga 2 GiB tile proyeksi BF16 hanya jika seluruh working set muat setelah cache tensor dan cadangan dihitung. Pemanggil dapat mengatur kedua batas atau menonaktifkan cache dengan anggaran nol byte. Ukuran tile proyeksi default 8 MiB.

Tile proyeksi menggunakan kunci nama tensor dan rentang baris. Checkpoint mengisi cache metadata tensor dari inventaris yang sudah tersedia, sehingga query metadata tidak diulang untuk setiap tile dan token. Pembacaan rentang terbatas membangun dan menyimpan indeks offset chunk immutable setiap tensor satu kali. Tile proyeksi berikutnya memakai binary search untuk mencari chunk yang berpotongan lalu satu query SQL berindeks mengambil payload yang diperlukan, tanpa mengulang pemindaian window seluruh tensor untuk setiap tile. Cache metadata dibatalkan ketika tensor diganti atau model dihapus/dipromosikan. Pembacaan pertama memverifikasi SHA-256 chunk tersimpan. Tile BF16 native dapat dipertahankan dalam representasi sumber 16-bit untuk cache CPU atau upload Vulkan terkemas; shader GPU mengembangkannya secara tepat menjadi FP32 dan mengakumulasi hasil dalam FP32. Runtime mengaktifkan LRU tile proyeksi hanya jika seluruh working set representasi sumber dapat masuk ke anggaran RAM yang dikonfigurasi. Jika tidak muat, cache parsial dilewati: decode autoregresif melewati semua proyeksi dengan urutan yang sama untuk setiap token, sehingga LRU yang terlalu kecil akan membuang layer awal sebelum token berikutnya dapat menggunakannya kembali dan hanya menghabiskan RAM tanpa cache hit yang berguna. Statistik admission, bypass, hit, miss, eviction, dan byte resident tersedia melalui `cache_stats()`.

Inventaris layer untuk vektor normalisasi kecil dan bias attention opsional kini diindeks sekali saat checkpoint dibuka, bukan dengan query metadata layer pada setiap token. Selama prefill prompt, logits vocabulary hanya dihitung untuk token prompt terakhir karena logits sebelumnya tidak digunakan. KV ring sliding-window menyediakan satu atau dua span kronologis zero-copy; attention memproses span tersebut langsung dan hanya menggabungkan array skor yang lebih kecil, sehingga tidak perlu menyalin seluruh K/V setiap kali ring berputar. Attention kini menggunakan online softmax bertile pada blok K/V 256 token. Nilai maksimum berjalan, jumlah normalisasi, dan nilai berbobot diakumulasi dalam FP32, sehingga tidak memerlukan array skor/probabilitas seluruh konteks, penggabungan K/V, maupun salinan K/V FP32 berukuran penuh. Grouped-query attention tetap menyimpan K/V dalam kelompok KV head dan menghindari `numpy.repeat`. Pengurutan Top-P dibatasi pada kandidat nonzero setelah filter Top-K, bukan seluruh vocabulary.

Ini adalah optimasi kode pada memori dan I/O, bukan klaim tokens/detik yang sudah terukur pada setiap konfigurasi RAM/VRAM perangkat rendah. Residensi buffer perangkat Vulkan tetap dibatasi terpisah oleh backend dan harus divalidasi memakai data budget memori perangkat yang nyata. Ukur latensi cold-cache dan warm-cache, peak RSS, penggunaan VRAM, panjang konteks, dan tokens/detik pada perangkat target sebelum menyatakan profil ini lolos kualifikasi produksi.
