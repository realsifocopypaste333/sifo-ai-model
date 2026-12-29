# Kontrak Pipeline Inferensi OLMo

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

**Catatan status implementasi:** kontrak ini ditulis sebelum graf CPU OLMo 3 native dan jalur generasi token ditambahkan. Branch saat ini menyertakan graf CPU native SIFO sebagai referensi kebenaran dan fallback hanya jika tidak ada GPU fisik kompatibel Vulkan. Pada perangkat dengan GPU Vulkan, inferensi produksi wajib menggunakan Vulkan. Halaman ini menjelaskan perilaku prefill/decode dan persyaratan penerimaan; halaman ini bukan pernyataan bahwa setiap checkpoint, backend, atau target perangkat keras telah lulus kualifikasi produksi. Akselerasi Vulkan tetap terbatas pada perkalian matriks padat. Lihat Wiki dan referensi model khusus untuk bukti penerimaan terbaru.

Dokumen ini menjelaskan kontrak graf inferensi untuk implementasi native. Beberapa pernyataan pada dokumen sumber lama perlu dibaca bersama status runtime terkini di wiki.

## Prefill

1. Validasi panjang prompt ditambah generasi yang diminta terhadap batas konteks checkpoint.
2. Tokenisasi menggunakan aset dari revisi checkpoint immutable yang sama.
3. Lakukan embedding setiap token prompt dengan posisi yang tepat.
4. Jalankan setiap layer transformer dengan attention, causal mask, normalisasi, residual, dan MLP sesuai checkpoint.
5. Isi KV cache per layer untuk seluruh posisi prompt.
6. Terapkan normalisasi akhir dan proyeksi vocabulary; sampling token generasi pertama.

## Decode

Untuk setiap token berikutnya, lakukan embedding dengan posisi absolutnya, jalankan setiap layer terhadap KV cache yang ada, tambahkan K/V baru untuk layer tersebut, hitung logits, lakukan sampling, lalu berhenti pada EOS, pembatalan, atau batas konteks.

## Penerimaan

Validasi nama/bentuk/layout/dtype tensor terhadap implementasi upstream yang dipatok. Gunakan graf CPU sebagai oracle kebenaran untuk membandingkan keluaran operator dan logits dari jalur produksi Vulkan yang wajib. Hidden state bukan teks hasil generasi: penerimaan harus membuktikan generasi autoregresif berbasis tokenizer dengan bobot yang dibaca dari SQLite.

Pembatalan GPU harus menghentikan dispatch baru dan menunggu pekerjaan yang sudah dikirim selesai sebelum buffer digunakan ulang atau dibebaskan. Status KV dimiliki tiap request; bobot model dan pipeline dimiliki runtime.

