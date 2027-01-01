# Gambaran Umum Proyek

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache, kegagalan alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Apa itu SIFO?

**SIFO adalah platform AI eksperimental dengan pendekatan local-first yang dirancang untuk mengelola siklus hidup model.** Alih-alih hanya menampilkan antarmuka chat di depan server inferensi terpisah, SIFO sedang membangun penyimpanan model, orkestrasi, dan jalur eksekusi native miliknya sendiri.

Model referensi native saat ini adalah **OLMo 3 1B Stage 4 Instruct**. SIFO mengimpor checkpoint ke SQLite dan mengeksekusinya melalui runtime milik SIFO. Platform ini juga mencakup mesin orkestrasi SQLite-Git, chat web lokal, pencarian web/media langsung, dan antarmuka HTTP eksperimental yang kompatibel dengan klien.

SIFO bukan layanan AI cloud, bukan distribusi Ollama yang sekadar diganti namanya, dan bukan klaim bahwa setiap model yang tersedia sudah dapat dijalankan.

## Arsitektur SIFO secara ringkas

~~~text
Checkpoint model
      |
      v
Importer + validasi SIFO
      |
      v
SQLite model store
      |
      v
Runtime model native SIFO
      |
      v
API lokal SIFO + chat browser

Orkestrasi SQLite <----> Repositori Git
       |
       +---- rencana, tugas, hasil, peristiwa audit
~~~

SQLite menyediakan data model terstruktur dan status orkestrasi yang persisten. Runtime native menjalankan komputasi jaringan saraf. Git memberi versi pada kode sumber, skema, manifes, kebijakan, dan riwayat rekayasa.

## Keunggulan yang sedang dikembangkan SIFO

1. **Penyimpanan model, bukan hanya basis data chat.** SQLite menyimpan tensor model, metadata, aset tokenizer/konfigurasi, dan informasi integritas.
2. **Eksekusi native.** Runtime OLMo 3 saat ini membaca data model dari SQLite dan wajib menggunakan Vulkan untuk inferensi model produksi setiap kali GPU Vulkan fisik yang kompatibel tersedia. CPU dipertahankan sebagai referensi kebenaran dan fallback perangkat keras hanya jika tidak ada GPU Vulkan kompatibel. Inferensi native tidak bergantung pada daemon Ollama standar atau llama.cpp.
3. **Orkestrasi persisten.** SQLite menyimpan rencana, status tugas, hasil, dan peristiwa audit, sementara Git menjalankan tindakan repositori dengan ruang lingkup terbatas.
4. **Operasi terkendali.** Tindakan bertipe divalidasi; pemeriksaan basis data bersifat hanya-baca; penulisan ke repositori memerlukan persetujuan eksplisit.
5. **Jalur menuju lebih dari satu model.** Rancangan Universal Model Factory bertujuan menambahkan keluarga model lain melalui adapter impor dan arsitektur khusus, bukan menganggap semua arsitektur model dapat dipertukarkan.

Lihat [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md) untuk penjelasan lebih terperinci.

## Yang dapat dicoba pengguna pada branch ini

| Kemampuan | Deskripsi saat ini |
|---|---|
| Chat AI lokal | Antarmuka browser yang disajikan oleh proses HTTP lokal SIFO. |
| Kontrol generasi | Pengaturan browser untuk temperature, top-p, dan jumlah maksimum token baru (1–1.024). |
| SQLite model store | Tensor model, aset, metadata, dan catatan integritas disimpan di SQLite untuk model referensi terpilih. |
| Inferensi model native | Vulkan wajib pada GPU fisik kompatibel; inferensi model melalui CPU hanya diizinkan jika tidak ada GPU fisik kompatibel Vulkan. |
| Komputasi Vulkan | Operator model wajib dijalankan melalui Vulkan pada GPU kompatibel. Operator yang tidak didukung, kegagalan alokasi, dan dispatch error menghentikan inferensi; kondisi tersebut tidak pernah memicu fallback inferensi model ke CPU. Residency penuh di perangkat masih dalam pengerjaan. |
| Orkestrasi SQLite-Git | Catatan run/tugas/audit persisten dan tindakan Git/SQLite yang divalidasi. |
| Pencarian web dan berita langsung | Pencarian ditangani penyedia eksternal secara terpisah dari prompt model. |
| Pencarian Wikipedia | API pencarian MediaWiki bahasa Inggris dan Indonesia bersama pencarian web. |
| Pencarian gambar | Koleksi gambar yang divalidasi dan dideduplikasi dengan arsip terverifikasi. |
| Pencarian video | Kartu hasil berorientasi YouTube dengan embed resmi dan paginasi. |
| Pencarian musik dan audio | Penelusuran melalui penyedia media publik yang didukung, bergantung pada ketersediaan penyedia dan aturan penyematan. |
| Kompatibilitas API | Subset eksperimental protokol HTTP Ollama yang dimiliki SIFO untuk klien kompatibel. |
| Paket model portabel | Dukungan impor/ekspor untuk format paket SIFO `.sifomodel`. |
| Unggah file chat | Unggah banyak file, penyimpanan chunk SQLite, ekstraksi dokumen, pratinjau media, unduh, dan penghapusan telah tersedia. Pemahaman mentah gambar/audio/video masih merupakan pekerjaan mendatang. |

Pencarian eksternal memerlukan koneksi internet. Ketersediaan penyedia, batas laju, pengalihan, dan izin penyematan dapat memengaruhi hasil.

## Hal yang belum dijanjikan SIFO

- Transformer/KV-cache yang sepenuhnya resident di perangkat atau graf Vulkan end-to-end yang telah selesai; keduanya masih merupakan gerbang penerimaan rekayasa yang eksplisit.
- Persyaratan minimum RAM/VRAM yang telah diverifikasi atau jaminan performa universal.
- Hosting multi-pengguna tingkat produksi atau deployment ke internet publik.
- Kompatibilitas penuh API Ollama.
- Dukungan untuk setiap arsitektur model atau setiap berkas model yang tersedia daring.
- Planner AI native SIFO penuh untuk setiap tugas orkestrasi. Mode orkestrasi yang menghasilkan rencana dari model saat ini memiliki adapter planner kompatibel Ollama yang terpisah dan opsional.
- Model Council federasi multi-basis-data/multi-repositori yang lengkap atau layanan konversi model universal.
- OCR dan pemahaman gambar, transkripsi audio, analisis keyframe video, dan dukungan model multimodal penuh.

Sebagian hal tersebut tercantum dalam dokumen desain dan roadmap. Hal itu bukan fitur yang sudah berfungsi hanya karena arsitekturnya telah dijelaskan. Implementasi lampiran pertama sudah tersedia: pengguna dapat mengunggah dokumen dan media yang didukung, menyimpan file asli sebagai chunk SQLite, mengekstrak teks dari format dokumen yang didukung, melihat pratinjau media, mengunduh lampiran, dan menghapusnya. Pemahaman gambar mentah dan OCR, transkripsi audio, serta analisis video masih merupakan pekerjaan mendatang.

## Tingkat kematangan proyek

Perlakukan SIFO sebagai pratinjau rekayasa. Lakukan pengujian pada mesin yang Anda kendalikan, simpan cadangan data penting, dan jangan membuka server lokal ke jaringan yang tidak tepercaya.

Untuk detail, baca [Inferensi dan Arsitektur](05-Inferensi-dan-Arsitektur.md), [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md), [Keamanan dan Privasi](08-Keamanan-dan-Privasi.md), dan [Rancangan Masa Depan dan Roadmap](10-Rancangan-Masa-Depan-dan-Peta-Jalan.md).
