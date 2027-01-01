> **KEBIJAKAN RUNTIME ABSOLUT — SEMUA FASE P0–P6**  
> 1. Jika GPU fisik kompatibel Vulkan tersedia, runtime WAJIB memilih GPU fisik tersebut.  
> 2. Jika tidak ada GPU fisik kompatibel Vulkan, runtime WAJIB otomatis menggunakan Mesa Lavapipe/llvmpipe (Software Vulkan). Ini fallback operasional wajib, bukan opsi khusus CI.  
> 3. Jika kedua jalur Vulkan gagal diinisialisasi atau dieksekusi dengan aman, runtime WAJIB berhenti (fail-closed) dengan error yang jelas dan dapat ditindaklanjuti.  
> 4. Fallback komputasi aritmetika/inferensi model ke CPU DILARANG. CPU hanya untuk tokenisasi, I/O SQLite/bobot dan staging terbatas, scheduling/alur kontrol, API, serta decoding teks.  
> 5. Dilarang diam-diam beralih ke CPU untuk aritmetika model, OpenGL, SwiftShader, atau backend non-Vulkan lain.  
> 6. Aturan ini berlaku tanpa pengecualian pada P0, P1, P2, P3, P4, P5, P6, pengembangan, tes, CI, packaging, installer, dan runtime produksi.  
>
> Aturan ini normatif dan mengesampingkan teks historis atau instruksi fase yang bertentangan. Software Vulkan adalah fallback runtime wajib saat GPU fisik kompatibel tidak tersedia; hasilnya tidak boleh disebut akselerasi GPU fisik.

# Pengendali Runtime Adaptif

> **Kebijakan backend inferensi wajib:** Utamakan GPU fisik kompatibel Vulkan; hanya jika tidak ada, gunakan Mesa Vulkan software (Lavapipe/llvmpipe). Vulkan tetap menjadi API komputasi. Jangan pindahkan komputasi model ke CPU biasa, OpenGL, atau SwiftShader. Jika Mesa Vulkan tidak tersedia atau admission/dispatch Vulkan gagal, hentikan dengan diagnostik jelas. CPU tetap menangani I/O SQLite/file, staging terbatas, tokenisasi/alur kontrol, dan pengujian referensi independen.

**Yang sudah diimplementasikan:** src/sifo/runtime/adaptive.py menyediakan perencanaan admission Vulkan deterministik dari pengukuran perangkat keras yang diinjeksi, estimasi KV cache, anggaran host/perangkat terpisah, admission UMA bersama, margin keselamatan, dan penolakan eksplisit. Modul ini tidak pernah memilih komputasi model CPU; jika GPU fisik tidak tersedia, pemanggil harus menginisialisasi Mesa Lavapipe/llvmpipe dan memasukkan anggaran kerjanya.

**Yang sudah diimplementasikan:** src/sifo/runtime/tiling.py mengestimasi buffer scratch A/B/C untuk tile matriks, ukuran elemen, workspace, dan double buffering opsional.

RAM host Linux dibaca dari /proc/meminfo. Anggaran/penggunaan perangkat Vulkan dan klasifikasi UMA harus berasal dari kueri Vulkan nyata yang disediakan adapter. Kode ini tidak memasang/mengonfigurasi Vulkan atau mengubah Ollama.

Dokumen sumber awal ditulis sebelum graf referensi CPU OLMo dan pekerjaan operator Vulkan native tersedia. Graf CPU kini hanya menjadi oracle referensi kebenaran. Inferensi produksi mengutamakan GPU fisik kompatibel Vulkan, kemudian Mesa Lavapipe/llvmpipe hanya jika GPU fisik kompatibel tidak tersedia. Backend adapter harus memasok dimensi model terverifikasi dan estimasi workspace konservatif.

Adapter backend harus memasok dimensi model yang diverifikasi dan estimasi workspace konservatif.


## Pemilihan backend wajib

Utamakan GPU fisik kompatibel Vulkan; hanya jika tidak tersedia, Mesa Lavapipe/llvmpipe boleh menyediakan komputasi Vulkan. Admission adaptif boleh mengatur ukuran buffer/tile Vulkan atau menolak workload yang tidak aman, tetapi tidak boleh memindahkan komputasi model ke CPU biasa karena VRAM rendah atau alokasi/operator Vulkan gagal. CPU tetap boleh menangani I/O, staging, tokenisasi, orkestrasi, dan tes referensi independen.
