# Status Runtime Inferensi

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Target utama: OLMo 3 1B Stage 4 Instruct SFT

Checkpoint utama adalah ArchSpace-Collection/OLMo3-1B-stage4-instruct. Arsitekturnya Olmo3ForCausalLM, bukan arsitektur legacy hf_olmo / OLMoForCausalLM yang dipakai engine inferensi SIFO awal.

Semantik OLMo 3 yang harus dipertahankan runtime:
- Jadwal attention [SWA, SWA, SWA, Full].
- Sliding window 4.096 token untuk layer SWA.
- RoPE asli pada layer SWA.
- YaRN hanya pada layer Full-Attention.
- Kapasitas konteks model 65.536.
- Tokenizer dan template chat OLMo 3 yang tepat.

Importer OLMo 3 khusus dapat menyimpan checkpoint yang dipatok ke SQLite. Hal tersebut dengan sendirinya tidak membuktikan bahwa checkpoint dapat menghasilkan teks. Runtime CPU native OLMo 3 dan alur penerimaan checkpoint penuh telah dikembangkan secara terpisah; periksa pengujian penerimaan pada branch aktif untuk status terkini.

## Engine OLMo-1 lama — bukan untuk OLMo 3

src/sifo/runtime/olmo_engine.py menerapkan blok OLMo sequential lama: proyeksi Q/K/V gabungan, penamaan tensor OLMo lama, asumsi normalisasi dan MLP, causal KV cache, dan output projection. Engine ini memvalidasi model_type=hf_olmo dan hanya untuk checkpoint OLMo-1 legacy.

Jangan berikan checkpoint OLMo 3 kepada OLMoEngine. CLI mencegah ID model OLMo 3 terpilih masuk jalur generasi legacy ini.

## Adapter Vulkan yang ada

VulkanComputeBackend adalah backend inferensi produksi wajib ketika GPU fisik kompatibel Vulkan tersedia. Semua operator model yang telah didukung wajib dijalankan melalui Vulkan; operator yang belum tersedia merupakan error penghambat, bukan fallback CPU. Graf CPU hanya untuk referensi kebenaran dan fallback perangkat keras jika GPU Vulkan kompatibel tidak ada. Attention mask, sliding-window attention, RoPE/YaRN, KV cache, normalisasi, orkestrasi MLP, sampling, dan tokenisasi tidak otomatis dipercepat GPU oleh backend ini.

Vulkan wajib digunakan setiap kali GPU fisik kompatibel tersedia. Adapter, perangkat, alokasi memori, atau operator wajib yang gagal harus menghasilkan error eksplisit; inferensi CPU hanya boleh digunakan jika GPU fisik kompatibel Vulkan tidak tersedia.

## Urutan penerimaan OLMo 3

1. Kunci dan verifikasi revisi HF, config, tokenizer, template chat, bobot, dan metadata lisensi.
2. Impor Safetensors ke SQLite dan verifikasi checksum setiap tensor/chunk.
3. Terapkan checkpoint reader dan pemetaan nama tensor khusus OLMo 3.
4. Terapkan semua operator OLMo 3 dan pola attention SWA/full berulang.
5. Cocokkan logits dengan implementasi Transformers resmi yang dipatok pada prompt deterministik.
6. Validasi tiap operator Vulkan terhadap referensi.
7. Hasilkan teks nyata dari prompt melalui SQLite pada perangkat target Vulkan bila graf GPU lengkap telah tersedia.
8. Ukur peak RSS, heap Vulkan, KV cache, latensi, dan token per detik.
9. Validasi chat multi-giliran dan perilaku tool call melalui API SIFO/Hermes bridge bila fitur tersebut diaktifkan.

## Batas sumber daya

Benchmark desain utama adalah RAM sistem 4 GB + VRAM diskret 2 GB; RAM 2 GB + VRAM 2 GB hanya target peregangan. UMA adalah memori fisik bersama. Bobot BF16, aktivasi, KV cache, scratch attention, cache halaman SQLite, dan overhead driver harus dihitung. Tidak ada jaminan model muat atau performa sebelum pengukuran.

## Generasi OLMo-1 legacy

Jalur generasi CLI lama tetap tersedia hanya untuk checkpoint hf_olmo legacy yang diimpor sesuai format tersebut. Jalur ini bukan model terpilih dan bukan fallback untuk OLMo 3.

## Anggaran konteks native dan default server

Manifest model Stage 4 yang dipatok mencatat panjang sequence pelatihan 32.768 token dan kapasitas konteks maksimum 65.536 token. CLI native dan server kompatibel Ollama milik SIFO sekarang menggunakan default **32.768 token context**, bukan 2.048. Ini menaikkan kapasitas graph/KV-cache yang sesungguhnya, bukan hanya memotong prompt atau mengubah metadata di sisi klien.

Gunakan `--context-tokens 65536` untuk meminta batas arsitektur penuh checkpoint, atau setel `SIFO_CONTEXT_TOKENS=65536` saat menjalankan `sifo-start`. Restart proses server setelah mengubah pengaturan. Graph tetap menolak nilai yang melampaui maksimum konfigurasi checkpoint. Context yang lebih besar membutuhkan memori KV-cache lebih besar; 32K adalah default yang direkomendasikan, sedangkan 64K hanya dipilih bila RAM/VRAM perangkat mencukupi. Opsi `num_ctx` dari klien boleh menurunkan context untuk satu request, tetapi tidak dapat menaikkan kapasitas graph di atas nilai saat server dijalankan.

## Optimasi inferensi native untuk memori terbatas

Jalur Vulkan native mendukung cache bobot proyeksi INT8 per-output-channel yang hanya berlaku saat runtime. Checkpoint SQLite yang menjadi sumber utama tetap BF16; tile BF16 dikuantisasi saat pertama kali dimasukkan ke cache perangkat, didekuantisasi di shader, lalu diakumulasi dalam FP32. Perhitungan kapasitas cache mencakup seluruh proyeksi transformer dan vocabulary head. Pada GPU diskret, anggaran cache default adalah 1.280 MiB; gunakan `SIFO_VULKAN_WEIGHT_CACHE_MIB` untuk menurunkannya bila perlu menyisakan ruang bagi tampilan dan driver.

Saat prefill prompt, runtime tetap memakai proyeksi fused secara batch. Saat decode satu token, runtime menggunakan kembali tile INT8 fused yang sudah berada di GPU dan menghindari pembacaan ulang proyeksi dari SQLite atau cache file-backed. Ukuran tile default vocabulary projection dinaikkan dari 2.048 menjadi 8.192 baris untuk mengurangi dispatch dan readback pada setiap token. Mode backend otomatis dapat mengulang request dengan CPU hanya bila error Vulkan terjadi sebelum teks jawaban dikirim. Mode eksplisit `--backend vulkan` tetap fail-closed.

Mode cache INT8 adalah jalur bobot aproksimasi, bukan inferensi BF16 yang identik bit demi bit. Jalur ini memakai skala simetris per output-channel dan akumulasi FP32. Bandingkan kualitas jawaban dengan referensi kebenaran CPU BF16 pada prompt yang representatif sebelum menganggapnya akurat untuk produksi. Setel `SIFO_VULKAN_WEIGHT_FORMAT=bfloat16` untuk memilih jalur GPU BF16 bila memori mencukupi. Kuantisasi tidak mengubah checkpoint sumber ataupun bobot model yang tersimpan.


Untuk perangkat dengan RAM kecil, LRU proyeksi hasil decode di host dibatasi default 128 MiB, bukan memakai hampir seluruh memori yang sedang tersedia. Setel `SIFO_HOST_PROJECTION_CACHE_MIB` untuk menaikkan batas pada sistem CPU-only dengan RAM lebih besar, atau gunakan `0` agar tile BF16 tetap file-backed. Cache projection mmap yang dapat dibangun ulang tetap diverifikasi checksum dan sumber otoritatifnya tetap SQLite.


### Prefill prompt dengan memori terbatas

Prefill prompt diproses dalam potongan 128 token. K/V untuk layer aktif disiapkan bertahap, lalu aktivasi query, output attention, dan MLP gate/up dihitung per potongan. K/V layer baru dimasukkan ke cache full-attention atau ring SWA setelah seluruh layer selesai. Posisi absolut query/key menjaga causal masking lintas batas potongan, dan sliding-window attention melewati tile key yang lebih tua dari jendela aktif. Cara ini mengurangi puncak penggunaan memori aktivasi; batas jumlah token prompt tidak dikurangi dan teks prompt tidak dibuang. Prefill bertahap diuji terhadap forward token sekuensial dan attention sliding-window full-sequence.
