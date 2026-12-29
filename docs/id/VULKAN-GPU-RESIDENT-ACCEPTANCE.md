# Inferensi Vulkan GPU-Resident: Kontrak Rekayasa dan Rencana Penerimaan

> Status: kontrak implementasi dan rencana verifikasi. Dokumen ini **tidak** menyatakan bahwa transformer GPU-resident lengkap sudah diterapkan. Target aktif adalah branch `sifo-ai-native-004`.

## 1. Tujuan dan kebijakan backend wajib

SIFO memiliki jalur eksekusi inferensinya sendiri. Jika tersedia GPU fisik dengan perangkat komputasi Vulkan yang kompatibel, **seluruh aritmetika model wajib dijalankan melalui Vulkan**. Inferensi model melalui CPU hanya diizinkan jika tidak ada GPU fisik Vulkan yang kompatibel. VRAM rendah, alokasi gagal, kernel belum didukung, dispatch error, device loss, atau benchmark lebih lambat adalah error keras; tidak satu pun boleh memindahkan aritmetika model ke CPU secara diam-diam.

CPU tetap sah untuk I/O SQLite/file, verifikasi checksum, dekompresi dan staging RAM host terbatas, tokenisasi, sampling/alur kontrol yang memang dirancang demikian, logging, serta tes referensi CPU. Buffer staging host adalah batas transportasi, bukan backend inferensi CPU.

## 2. Definisi GPU-resident

Runtime tidak disebut GPU-resident hanya karena mengunggah bobot atau menjalankan satu matrix multiplication. Dalam proyek ini, istilah tersebut mensyaratkan:

1. Bobot model diunggah dari chunk SQLite terverifikasi ke buffer Vulkan yang dapat digunakan ulang.
2. Embedding dan seluruh hidden state perantara tetap berada di memori perangkat.
3. Proyeksi Q/K/V, perhitungan skor/nilai attention, mask/transformasi posisi, proyeksi output, normalisasi, residual, MLP, final norm, dan logits kosakata berjalan di Vulkan.
4. KV-cache dialokasikan, diperbarui, dan dibaca di perangkat selama prefill dan decode token demi token.
5. Output operator dikonsumsi operator GPU berikutnya tanpa readback host rutin.
6. Readback host dibatasi pada output yang memang diperlukan (misalnya logits akhir untuk sampler CPU jika sampling belum menjadi kernel GPU), diagnostik, dan instrumentasi pengujian/referensi. Batas ini harus didokumentasikan dan diukur.
7. Lifetime tensor, penyelesaian command, dan cancellation disinkronkan agar command yang masih berjalan tidak mengakses memori yang telah dibebaskan atau ditimpa.

Jika satu blok transformer masih melakukan aritmetika model di CPU, atau aktivasi disalin ke host antaroperator sebagai jalur normal, gerbang penerimaan GPU-resident belum lulus.

## 3. Target dan sumber kebenaran

Target referensi aktif adalah OLMo 3 1B Stage 4 Instruct. Konfigurasi yang dipatok, inventaris tensor, aset tokenizer, jadwal attention, aturan sliding-window, positional encoding, normalisasi, aktivasi, dan semantik cache menjadi acuan. Jangan menyimpulkan perilaku arsitektur dari deskripsi OLMo generik atau mengganti implementasi dengan engine OLMo-1 lama.

SQLite tetap menjadi penyimpanan model kanonis. Jangan menambahkan sidecar mmap/data kedua yang menjadi sumber kebenaran alternatif. Runtime harus menggunakan antarmuka SQLite checkpoint/store yang ada, memverifikasi metadata serta checksum chunk, dan menjaga invariant dtype/bentuk/panjang byte.

## 4. Pipeline eksekusi dan kepemilikan

```text
Katalog tensor SQLite + chunk ber-checksum
       | pembacaan terbatas / backpressure
       v
staging host terbatas + buffer dekompresi
       | command transfer Vulkan
       v
buffer bobot device-local yang dapat digunakan ulang
       |
       v
GPU embedding -> blok transformer -> final norm -> logits
                  |                         |
                  +---- KV-cache perangkat -+
       |
       v
batas output minimal -> sampler/tokenizer -> teks
```

Aturan kepemilikan:

- Pembaca SQLite memiliki cursor database dan chunk host terbatas; tidak memiliki alokasi GPU.
- Scheduler upload memiliki slot staging sampai transfer selesai.
- Manajer resource Vulkan memiliki buffer perangkat, resource descriptor dan completion value.
- Eksekutor graf memiliki handle tensor logis serta dependensi operator, bukan alokasi mentah.
- Manajer KV-cache memiliki region cache per request dan metadata urutannya.
- Sesi generation memiliki status cancellation, riwayat token dan stop condition.
- Buffer hanya boleh digunakan ulang setelah fence/timeline semaphore membuktikan semua command yang merujuknya telah selesai.

Gunakan ownership eksplisit/RAII atau context manager pada native code. Hancurkan resource dalam urutan terbalik dependensi: tunggu/retire pekerjaan, lepaskan referensi descriptor, hancurkan pipeline/layout, hancurkan buffer, bebaskan memory, lalu pool/device/instance.

## 5. Streaming SQLite ke Vulkan

### Perilaku wajib

- Baca metadata tensor sebelum payload; validasi model ID, nama tensor, rank, dimensi, dtype, layout, panjang byte, dan inventaris chunk.
- Baca hanya chunk/ubin terbatas yang dibutuhkan layer/operator aktif.
- Verifikasi checksum setiap chunk sebelum digunakan untuk upload.
- Dekompresi ke alokasi staging terbatas; jangan merekonstruksi seluruh tensor di RAM saat inferensi normal.
- Terapkan backpressure saat slot staging, anggaran RAM host, antrean upload atau alokasi perangkat penuh.
- Pertahankan database sumber tidak berubah selama inferensi, atau gunakan transaksi/snapshot yang menjamin pembacaan konsisten.
- Eviksi cache harus memperhatikan lifetime resource: jangan eviksi data yang masih dirujuk transfer/dispatch berjalan.
- Catat waktu baca, verifikasi, dekompresi, upload dan wait secara terpisah.

### Kontrak batas memori

Semua antrean dan cache harus memiliki batas byte dan jumlah item yang eksplisit, dapat dikonfigurasi, dan terlihat dalam diagnostik. Saat antrean penuh, produsen harus menunggu; jangan membuat daftar cadangan tanpa batas. Cancellation harus membangunkan produsen/konsumen yang terblokir dan menutup cursor secara deterministik.

### Integritas data

Tolak shape JSON rusak, dimensi negatif/overflow, dtype tak didukung, panjang byte tidak cocok, chunk hilang, checksum salah, dan referensi tensor tidak valid sebelum dispatch. Jangan gunakan `eval` untuk metadata bentuk. Representasi quantized harus menyatakan versi, packing, skema scale/zero-point, dan perilaku rekonstruksi; impor lossless tetap menjadi sumber referensi.

## 6. Persyaratan device dan resource Vulkan

Pemilihan device harus menginventarisasi physical device dan queue family compute, lalu mengevaluasi fitur, limit, extension, heap memori, serta tipe memori device-local/host-visible. Jangan mengasumsikan device pertama, queue family nol, atau memory type nol.

Untuk setiap buffer:

- Buat buffer dengan usage flag transfer/storage/uniform yang benar.
- Query `VkMemoryRequirements`; patuhi ukuran alokasi, alignment dan `memoryTypeBits`.
- Terapkan anggaran memori eksplisit dengan ruang cadangan untuk driver/runtime.
- Utamakan memori device-local untuk data compute yang sering diakses bila tersedia.
- Gunakan alokasi staging host-visible untuk transfer; flush/invalidate rentang mapped non-coherent sesuai kebutuhan.
- Perlakukan UMA sebagai satu anggaran memori fisik bersama, bukan pool RAM dan VRAM terpisah.
- Gunakan ulang alokasi dan resource descriptor; hindari churn setiap token/layer.
- Laporkan nama device, versi API/driver, queue family, heap, fitur dan keputusan anggaran.

Swapchain/window surface tidak dibutuhkan untuk headless compute. Kegagalan inisialisasi Vulkan, pemuatan shader, alokasi dan dispatch harus menghasilkan error yang dapat ditindaklanjuti serta mempertahankan penyebab aslinya.

## 7. Cakupan operator dan kontrak numerik

Graf OLMo yang dipatok memerlukan implementasi terverifikasi untuk:

- lookup embedding token;
- normalisasi input/final yang persis sesuai checkpoint;
- proyeksi Q, K dan V;
- transformasi posisi/rotary sesuai model;
- causal mask dan sliding-window attention;
- skor attention, scaling, softmax dan agregasi value;
- proyeksi output attention dan residual;
- proyeksi gate/up/down MLP dan aktivasi yang tepat;
- append, indexing, masking dan read KV-cache;
- normalisasi final dan proyeksi kosakata/logits.

Kontrak setiap operator harus menentukan bentuk input/output, stride, layout, dtype, dimensi yang didukung, alignment, geometri dispatch, presisi numerik, batas error dan aturan aliasing. Pemeriksaan batas shader harus mencakup dimensi yang bukan kelipatan workgroup. Jangan mengasumsikan layout contiguous tunggal atau ukuran matriks hard-coded.

Mulai dengan implementasi yang mengutamakan kebenaran sebelum optimasi tiling/shared memory. Kompilasi GLSL/HLSL ke SPIR-V secara reproducible; catat versi compiler, flags dan hash sumber, validasi SPIR-V, dan perlakukan binary hasil generate sebagai build artifact. Kernel yang belum didukung tidak boleh diganti diam-diam.

## 8. KV-cache dan siklus hidup generation

KV-cache adalah state per sesi generation yang resident di perangkat. Metadata harus mencakup model/revisi, layer, batch, layout head, posisi urutan, kebijakan context/window, dtype/quantization dan generasi alokasi.

Perilaku wajib:

- Prefill menulis K/V prompt dengan semantik attention model yang tepat.
- Decode menambahkan tepat satu posisi per token dan hanya membaca posisi causal/window yang valid.
- Posisi urutan dan panjang cache konsisten setelah EOS, stop sequence, cancellation atau error.
- Kapasitas cache diterima sebelum generation; context overflow menghasilkan error jelas atau mengikuti kebijakan truncation yang terdokumentasi.
- Memori cache tidak digunakan ulang sampai seluruh GPU work yang merujuknya selesai.
- Sesi yang dibatalkan melepaskan atau menyimpan state secara deterministik; request lain tidak boleh mewarisi entri K/V lama.

Jangan menyebut estimasi KV-cache generik sebagai kebutuhan pasti. Hitung dari konfigurasi yang dipatok (layer, KV heads, head dimension, dtype, batch dan context), lalu tambahkan alignment, metadata dan overhead allocator.

## 9. Cancellation, error dan pemulihan

Cancellation bersifat kooperatif dan terikat pada satu generation. Sistem harus menghentikan pembacaan SQLite baru, menghentikan penjadwalan dispatch baru, membuka antrean yang terblokir, menunggu atau mengamankan GPU work yang sedang berjalan, mempertahankan metadata sesi/percakapan yang valid, dan melepaskan resource milik request. Cancellation tidak boleh menghancurkan bobot model bersama atau merusak buffer request lain.

Definisikan dan uji: pembatalan pengguna, timeout, SQLite read failure, checksum failure, allocation failure, operator tak didukung, shader/pipeline failure, device loss dan shutdown proses. Output parsial tidak boleh dilaporkan sebagai jawaban selesai. Diagnostik sebaiknya memuat tahap, operator, identitas tensor/model bila aman, device, anggaran diminta/tersedia dan correlation ID; jangan mencatat rahasia atau prompt privat secara default.

## 10. Observabilitas performa dan memori

Laporkan secara terpisah:

- RSS proses dan peak RSS;
- cache SQLite serta observasi OS page cache jika tersedia;
- byte chunk/dekompresi/staging host;
- penggunaan heap Vulkan dan anggaran yang dikonfigurasi;
- alokasi bobot, aktivasi, KV-cache, logits dan workspace sementara;
- byte transfer host-to-device dan device-to-host;
- waktu transfer/dispatch/wait per layer dan token;
- latensi prefill, latensi decode dan token/detik;
- hit/miss/eviction cache dan jumlah backpressure antrean.

Pada UMA, laporkan memori fisik bersama; jangan menjumlahkan RAM dan VRAM sebagai kapasitas independen. Tidak ada klaim minimum RAM/VRAM, kecepatan atau keunggulan universal tanpa pengukuran pada hardware dan workload yang disebutkan.

## 11. Strategi pengujian

### Unit test (tanpa GPU fisik)

- validasi metadata tensor dan overflow;
- iterasi chunk, checksum failure dan batas dekompresi;
- cache terbatas dan backpressure antrean;
- kalkulasi anggaran alokasi dan akuntansi UMA;
- validasi bentuk/layout graf;
- state machine cancellation dan mock kepemilikan resource.

### Tes integrasi Vulkan

- enumerasi/pemilihan device dan compute queue;
- pemilihan memory type dan alignment alokasi;
- upload/readback buffer uji serta flush/invalidate non-coherent;
- dependensi transfer-to-compute dan compute-to-compute;
- penggunaan ulang aman berbasis fence/timeline;
- setiap shader pada dimensi tepi dan perbandingan hasil referensi;
- diagnostik device-loss dan allocation-failure.

### Tes parity tingkat model

- bandingkan setiap operator dengan tensor referensi tepercaya;
- bandingkan output transformer block penuh;
- bandingkan logits prefill dan decode token demi token;
- uji ekuivalensi KV-cache terhadap recomputation tanpa cache;
- bandingkan logits/teks end-to-end dengan setting referensi yang dipatok dan toleransi terdokumentasi;
- jalankan dari bobot model di SQLite, bukan checkpoint in-memory khusus tes.

Smoke test hanya membuktikan device, shader atau dispatch tertentu dapat diinisialisasi/dijalankan. Smoke test tidak membuktikan inferensi model, GPU residency, parity atau performa.

## 12. Gerbang penerimaan rilis

Jangan tandai inferensi Vulkan penuh selesai sampai semua gerbang berikut lulus:

1. GPU fisik Vulkan kompatibel dipilih dan dicatat.
2. Tidak ada fallback aritmetika model CPU pada mesin tersebut; kegagalan Vulkan yang diinjeksi harus fail closed.
3. Semua operator OLMo wajib berjalan di Vulkan.
4. Aktivasi perantara dan KV-cache tetap resident di perangkat sepanjang graf transformer.
5. Readback host rutin antaroperator tidak ada dan telemetri membuktikan batas transfer.
6. Streaming chunk SQLite terbatas, ber-checksum dan memiliki backpressure.
7. Tes KV-cache prefill/decode lulus.
8. Cancellation dan semua jalur kegagalan lulus tanpa state basi atau penggunaan ulang tidak aman.
9. Generation prompt-to-text penuh lulus dari data model yang tersimpan di SQLite.
10. Parity numerik, peak RAM/VRAM/UMA dan performa dicatat pada hardware yang disebutkan.
11. CI mencakup tes independen CPU dan integrasi hardware Vulkan bila tersedia; CI tanpa hardware harus ditandai skipped, bukan lulus palsu.
12. Dokumentasi, laporan capability dan release notes sesuai implementasi yang benar-benar diverifikasi.

## 13. Status saat ini dan istilah pelaporan

Status saat ini adalah **dalam pengerjaan / belum diterima sebagai GPU-resident penuh**. Branch dapat memuat pekerjaan device Vulkan, shader, smoke test, streaming SQLite atau sebagian operator, tetapi setiap milestone harus dilaporkan terpisah.

Gunakan label secara tepat:

- *Vulkan device terdeteksi*: enumerasi berhasil.
- *Vulkan smoke test lulus*: shader/dispatch smoke test terpilih berhasil.
- *Operator Vulkan diimplementasikan*: operator tersebut lulus tes referensi.
- *Eksekusi graf Vulkan lulus*: seluruh graf yang didukung berjalan di Vulkan.
- *Inferensi GPU-resident diterima*: seluruh gerbang rilis di atas lulus.

Jangan menggunakan label tersebut seolah-olah artinya sama.

## 14. Checklist verifikasi pengembang

Sebelum mengubah runtime, periksa implementasi dan tes pada branch yang benar-benar aktif. Pemeriksaan lokal yang disarankan (sesuaikan nama dengan konfigurasi tes repositori):

```bash
git status --short
git branch --show-current
python -m pytest -q
```

Jalankan workflow smoke Vulkan, validasi shader dan parity OLMo secara terpisah. Catat perintah, SHA commit, device/driver dan hasil tes secara tepat. Python test suite yang lulus saja tidak membuktikan kebenaran hardware Vulkan.

## Referensi terkait

- [Desain Runtime Vulkan–SQLite](../VULKAN-SQLITE-RUNTIME.md)
- [Spesifikasi Shader Vulkan](../VULKAN-SHADER-SPEC.md)
- [Anggaran Memori](../MEMORY-BUDGET.md)
- [Penyimpanan Bertingkat dan Memori](../TIERED-STORAGE-AND-MEMORY.md)
- [Pipeline Inferensi](../INFERENCE-PIPELINE.md)
- [Wiki Indonesia: Inferensi Vulkan GPU-Resident](../../wiki/id/23-Inferensi-Vulkan-GPU-Resident.md)
