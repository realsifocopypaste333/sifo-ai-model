# Inferensi dan Arsitektur

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Perbedaan utama: SIFO menjalankan jalur inferensi native sendiri

SIFO bukan sekadar frontend untuk daemon Ollama standar atau peluncur llama.cpp. Model referensi OLMo 3 saat ini disimpan di SQLite dan dieksekusi melalui pembaca checkpoint serta graf model native milik SIFO.

Jalur native ini tidak membutuhkan daemon Ollama standar, ollama serve, llama.cpp/llama-server, atau API inferensi AI jarak jauh. Pernyataan tersebut berlaku untuk jalur inferensi OLMo 3 native SIFO saat ini; bukan berarti setiap integrasi opsional bebas dari seluruh alat eksternal.

## Rancangan tingkat tinggi

~~~text
Checkpoint OLMo 3
       |
       v
Impor + pemeriksaan integritas SIFO
       |
       v
SQLite model store
       |
       v
Runtime OLMo 3 native SIFO
       |
       +---- Graf referensi CPU (tes / fallback tanpa GPU Vulkan kompatibel)
       |
       +---- Jalur komputasi model Vulkan (wajib pada GPU fisik kompatibel)
       |
       +---- SQLite → staging RAM host terbatas → buffer Vulkan
       |
       v
Layanan HTTP lokal SIFO
       |
       v
Chat browser / klien kompatibel
~~~

Ini adalah jalur referensi saat ini, bukan janji bahwa semua subsistem yang diusulkan sudah selesai.

## Pemisahan SQLite-Git

| Lapisan | Tanggung jawab |
|---|---|
| SQLite model store | Chunk tensor, metadata tensor, aset tokenizer/konfigurasi, dan catatan integritas. |
| SQLite orchestration | Rencana, status tugas, hasil, kesalahan, dan peristiwa audit. |
| Git | Kode sumber, skema, manifes, kebijakan, pengujian, dan riwayat rekayasa. |
| Filesystem | Berkas basis data SQLite, artefak sementara, log, dan ruang kerja pengguna. |
| Layanan SIFO | Endpoint HTTP lokal dan perutean permintaan ke eksekutor model native. |
| Browser | Antarmuka chat serta data percakapan/pengaturan lokal browser. |

SQLite menyediakan data terstruktur dan persistensi. Git menyediakan version control. Runtime native mengeksekusi model.

## Model terpilih dan runtime native

Target native saat ini adalah **OLMo 3 1B Stage 4 Instruct** dari ArchSpace-Collection/OLMo3-1B-stage4-instruct.

Proyek mengimpor bobot Safetensors BF16 dan aset terkait ke SQLite. Arsitektur yang dipilih adalah causal language model OLMo 3; arsitektur ini tidak boleh disamakan dengan engine OLMo-1 lama di repositori.

Runtime harus mempertahankan konfigurasi model yang tepat, termasuk jadwal attention, perilaku sliding-window, positional encoding, tokenizer, template chat, dan semantik cache. Runtime membaca data model melalui antarmuka SQLite checkpoint. Matriks proyeksi besar dapat diproses sebagai ubin baris terbatas; cache tensor dengan batas byte mencegah pemuatan seluruh checkpoint sekaligus.

Alur penerimaan full-checkpoint menguji impor dan integritas checkpoint. Generasi CPU hanya jalur referensi/fallback perangkat keras; mesin dengan GPU Vulkan wajib menjalankan inferensi produksi melalui Vulkan. Ini merupakan pencapaian implementasi yang berarti, bukan jaminan kualitas produksi atau performa pada semua sistem.

## Batas CPU dan Vulkan

Vulkan adalah backend inferensi model yang wajib setiap kali GPU fisik kompatibel Vulkan tersedia. Semua operator komputasi model harus dieksekusi melalui Vulkan; shader yang belum tersedia, operator yang tidak didukung, kegagalan alokasi, atau error dispatch harus menghentikan inferensi, bukan menjadi alasan menjalankan operasi tersebut di CPU. Inferensi model melalui CPU hanya diizinkan jika tidak ada GPU fisik kompatibel Vulkan. CPU tetap boleh menangani I/O SQLite/file, staging RAM host terbatas, tokenisasi, alur kontrol permintaan, dan tes referensi CPU.

Tensor model dibaca dari SQLite dalam chunk terbatas, ditampung sementara dalam RAM host yang dibatasi, lalu diunggah ke buffer Vulkan yang dapat digunakan ulang. Ini memungkinkan akses bobot out-of-core tanpa mengharuskan seluruh model muat di VRAM. Staging RAM bukan berarti CPU mengerjakan aritmetika model: Vulkan tetap bertanggung jawab atas komputasi model. VRAM rendah harus mengurangi ukuran tile/anggaran cache atau menghasilkan error alokasi Vulkan yang jelas, bukan fallback inferensi CPU.

Graf saat ini belum sepenuhnya GPU-resident. Hidden state dan KV-cache yang resident di perangkat, attention/MLP/logits melalui Vulkan, serta penghapusan readback host rutin antaroperator masih menjadi gerbang implementasi dan acceptance. Jangan menyebut runtime saat ini sebagai transformer Vulkan yang sudah selesai. Belum ada minimum RAM/VRAM universal atau jaminan performa yang terverifikasi.

## Protokol kompatibel Ollama bukan inferensi Ollama

SIFO menyediakan subset eksperimental protokol HTTP Ollama untuk aplikasi klien yang kompatibel. Klien mengirim permintaan bergaya API Ollama ke layanan SIFO, lalu SIFO meneruskan permintaan ke eksekutor native miliknya.

Ini tidak berarti daemon Ollama standar memuat tensor SQLite SIFO, SIFO membutuhkan Ollama untuk menjalankan model native, atau setiap endpoint/fitur Ollama didukung. Antarmuka kompatibilitas bersifat opsional; chat browser SIFO dapat berkomunikasi langsung dengan layanan lokal SIFO.

## Orkestrasi merupakan subsistem terpisah

Mesin orkestrasi SQLite-Git menyimpan rencana bertipe, status tugas, hasil, dan peristiwa audit. Mode perencanaan deterministik mendukung sejumlah kecil maksud repositori tanpa model AI. Mode perencanaan berbasis model yang opsional saat ini menggunakan endpoint perencana kompatibel Ollama jika dipilih secara eksplisit.

Integrasi perencana opsional tersebut berbeda dari layanan inferensi OLMo native SIFO. Perencana orkestrasi yang sepenuhnya native SIFO masih menjadi tujuan integrasi mendatang. Lihat [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md).

## Perluasan keluarga model

Adapter OLMo 3 saat ini adalah jalur referensi. Dukungan model bahasa, embedding, visi, ucapan, audio, dan multimodal lainnya memerlukan importer khusus model, tokenizer/prosesor, graf arsitektur, operator native, serta pengujian kompatibilitas.

Tujuannya adalah satu siklus hidup model bersama dengan eksekusi yang sesuai arsitektur—bukan janji bahwa satu implementasi transformer generik dapat menjalankan semua model.

## Penanganan permintaan dan prompt

Percakapan biasa diarahkan ke model. Perintah pencarian web dan media yang eksplisit diarahkan ke penyedia khusus dan dikembalikan sebagai hasil terpisah. Implementasi pencarian langsung SIFO menghindari penyisipan diam-diam konten hasil pencarian ke prompt model.

Antarmuka browser menyimpan percakapan dan preferensi tertentu secara lokal di browser. Data tersebut bukan memori AI lintas-browser atau memori server.

## Referensi arsitektur

- [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md)
- [Penyimpanan Model dan Paket](04-Penyimpanan-Model-dan-Paket.md)
- [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md)
- [API HTTP dan Kompatibilitas Klien](07-API-HTTP-dan-Kompatibilitas-Klien.md)
- [Universal Model Factory](../../docs/UNIVERSAL-MODEL-FACTORY.md)
- [Catatan rekayasa Orkestrasi SQLite-Git](../../docs/SQLITE-GIT-ORCHESTRATION.md)
