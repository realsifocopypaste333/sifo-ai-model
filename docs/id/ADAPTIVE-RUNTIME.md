# Pengendali Runtime Adaptif

**Yang sudah diimplementasikan:** src/sifo/runtime/adaptive.py menyediakan perencanaan admission deterministik dari pengukuran perangkat keras yang diinjeksi, estimasi KV cache, anggaran host/perangkat terpisah, admission UMA bersama, margin keselamatan, fallback CPU hanya ketika kapasitas host mencukupi, serta penolakan eksplisit.

**Yang sudah diimplementasikan:** src/sifo/runtime/tiling.py mengestimasi buffer scratch A/B/C untuk tile matriks, ukuran elemen, workspace, dan double buffering opsional.

RAM host Linux dibaca dari /proc/meminfo. Anggaran/penggunaan perangkat Vulkan dan klasifikasi UMA harus berasal dari kueri Vulkan nyata yang disediakan adapter. Kode ini tidak memasang/mengonfigurasi Vulkan atau mengubah Ollama.

Dokumen sumber awal menyatakan bahwa inferensi OLMo CPU, kernel/manager perangkat Vulkan, runtime KV cache, prefill/decode, dan HTTP serving belum diimplementasikan pada saat dokumen ditulis. Status tersebut sudah berkembang pada branch saat ini: runtime OLMo 3 CPU native dan layanan HTTP lokal telah tersedia. Backend Vulkan tetap terbatas pada perkalian matriks padat. Periksa Wiki dan tes penerimaan terkini sebelum menggunakan catatan historis ini sebagai status sekarang.

Adapter backend harus memasok dimensi model yang diverifikasi dan estimasi workspace konservatif.
