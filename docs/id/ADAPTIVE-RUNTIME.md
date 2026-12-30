# Pengendali Runtime Adaptif

> **Kebijakan backend inferensi wajib:** Utamakan GPU fisik kompatibel Vulkan; hanya jika tidak ada, gunakan Mesa Vulkan software (Lavapipe/llvmpipe). Vulkan tetap menjadi API komputasi. Jangan pindahkan komputasi model ke CPU biasa, OpenGL, atau SwiftShader. Jika Mesa Vulkan tidak tersedia atau admission/dispatch Vulkan gagal, hentikan dengan diagnostik jelas. CPU tetap menangani I/O SQLite/file, staging terbatas, tokenisasi/alur kontrol, dan pengujian referensi independen.

**Yang sudah diimplementasikan:** src/sifo/runtime/adaptive.py menyediakan perencanaan admission Vulkan deterministik dari pengukuran perangkat keras yang diinjeksi, estimasi KV cache, anggaran host/perangkat terpisah, admission UMA bersama, margin keselamatan, dan penolakan eksplisit. Modul ini tidak pernah memilih komputasi model CPU; jika GPU fisik tidak tersedia, pemanggil harus menginisialisasi Mesa Lavapipe/llvmpipe dan memasukkan anggaran kerjanya.

**Yang sudah diimplementasikan:** src/sifo/runtime/tiling.py mengestimasi buffer scratch A/B/C untuk tile matriks, ukuran elemen, workspace, dan double buffering opsional.

RAM host Linux dibaca dari /proc/meminfo. Anggaran/penggunaan perangkat Vulkan dan klasifikasi UMA harus berasal dari kueri Vulkan nyata yang disediakan adapter. Kode ini tidak memasang/mengonfigurasi Vulkan atau mengubah Ollama.

Dokumen sumber awal ditulis sebelum graf referensi CPU OLMo dan pekerjaan operator Vulkan native tersedia. Graf CPU kini hanya menjadi referensi kebenaran/fallback perangkat keras; inferensi produksi wajib memakai Vulkan setiap kali GPU fisik kompatibel tersedia. Status tersebut sudah berkembang pada branch saat ini: runtime OLMo 3 CPU native dan layanan HTTP lokal telah tersedia. Backend Vulkan tetap terbatas pada perkalian matriks padat. Periksa Wiki dan tes penerimaan terkini sebelum menggunakan catatan historis ini sebagai status sekarang.

Adapter backend harus memasok dimensi model yang diverifikasi dan estimasi workspace konservatif.


## Pemilihan backend wajib

Jika GPU fisik kompatibel Vulkan tersedia, Vulkan wajib menjadi backend inferensi model. Admission adaptif boleh mengatur ukuran buffer/tile Vulkan atau menolak workload yang tidak aman, tetapi tidak boleh memindahkan komputasi model ke CPU karena VRAM rendah atau alokasi/operator Vulkan gagal. Inferensi model CPU hanya diizinkan jika GPU fisik kompatibel Vulkan tidak terdeteksi. CPU tetap boleh menangani I/O, staging, tokenisasi, orkestrasi, dan tes referensi.
