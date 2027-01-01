# Rancangan Masa Depan dan Peta Jalan

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

Visi jangka panjang SIFO lebih luas daripada satu model chat. Proyek ini bertujuan menjadi platform AI local-first dengan siklus hidup model terpadu, penyimpanan dan orkestrasi berbasis SQLite, serta adapter eksekusi native untuk berbagai arsitektur model.

Halaman ini memisahkan visi tersebut dari implementasi saat ini.

## Fondasi yang sedang dibangun

Branch aktif berfokus pada penyimpanan model OLMo 3 berbasis SQLite, jalur referensi/kebenaran CPU OLMo 3 native SIFO dan alur penerimaan full-checkpoint, akselerasi Vulkan terbatas untuk perkalian matriks padat, orkestrasi SQLite-Git untuk tindakan repositori bertipe dan persisten, layanan lokal dan browser chat milik SIFO, pencarian langsung web/berita/gambar/video/audio, antarmuka klien kompatibel Ollama yang eksperimental, serta impor/ekspor .sifomodel portabel.

Jalur inferensi OLMo 3 native tidak membutuhkan daemon Ollama standar atau llama.cpp. Opsi perencanaan berbasis model pada modul orkestrasi merupakan adapter kompatibel Ollama yang opsional dan terpisah; lihat [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md).

## Visi Universal Model Factory

Tujuan jangka panjangnya adalah membuat model yang didukung mengikuti siklus hidup yang dikelola SIFO:
1. Memeriksa checkpoint sumber dan mengenali keluarga model, arsitektur, tugas, serta lisensinya.
2. Memilih importer khusus untuk format sumber dan arsitektur tersebut.
3. Memvalidasi nama tensor, bentuk, tata letak, aset tokenizer/prosesor, dan asal-usul model.
4. Mengonversi model menjadi manifes SIFO berversi serta penyimpanan tensor SQLite.
5. Memverifikasi hash, inventaris, dan data tersimpan sebelum model ditandai tersedia.
6. Memilih adapter arsitektur/tugas native untuk eksekusi.
7. Gunakan CPU sebagai oracle kebenaran dan validasi jalur produksi Vulkan yang wajib terhadap keluaran referensi tepercaya.
8. Menerbitkan tingkat kompatibilitas yang jujur dan profil sumber daya terukur.

Tujuannya bukan memaksa semua model menjadi graf jaringan saraf yang identik. Penyimpanan, metadata, asal-usul, dan orkestrasi dapat berbagi kontrak umum, sedangkan tiap arsitektur tetap memiliki operator dan logika prosesor yang dibutuhkannya.

## Keluarga model yang berpotensi didukung

Keluarga adapter yang mungkin dikembangkan mencakup model bahasa decoder-only, model encoder-only untuk embedding/klasifikasi/reranking, model encoder-decoder, vision encoder dan vision-language, pengenalan ucapan, pemahaman audio, generasi suara, model multimodal, serta diffusion dan graf lain setelah kebutuhan runtime tersedia.

Daftar ini merupakan arah pengembangan, bukan daftar model yang saat ini sudah didukung. Setiap model/konfigurasi harus lulus pengujian impor, penyimpanan, eksekusi, parity, dan perangkat kerasnya sendiri. Safetensors, PyTorch state dictionaries, GGUF, ONNX, dan format sumber lain merupakan kandidat adapter impor khusus; penyebutannya dalam dokumen desain tidak berarti semuanya diterima oleh importer aktif.

## Lampiran chat dan input multimodal

Chat SIFO ditujukan agar pengguna dapat melampirkan PDF/dokumen, spreadsheet, presentasi, gambar, kode sumber, audio, dan video. Pengalaman yang dituju mencakup pemilihan banyak file, drag-and-drop, indikator progres dan pembatalan, pratinjau, validasi tipe file, ekstraksi lokal, konteks terikat percakapan, serta penghapusan yang dikendalikan pengguna.

Alur pemrosesan harus memahami modalitas: parser dokumen mengekstrak teks/struktur/tabel; prosesor spreadsheet menyediakan konteks sheet yang dibatasi; pemrosesan gambar menggunakan OCR lokal dan model visi kompatibel bila tersedia; audio menggunakan pengenalan suara lokal atau model audio; video mengekstrak keyframe dan track audio dengan timestamp.

Fondasi lampiran awal sudah tersedia: unggah banyak file, drag-and-drop, API unggah lokal, penyimpanan chunk SQLite, ekstraksi teks dokumen, referensi lampiran dalam chat, pratinjau media, dan penghapusan. Peta jalan selanjutnya mencakup progres/pembatalan unggahan, OCR dan visi, transkripsi serta pemahaman audio, keyframe video, dan respons multimodal berbasis timestamp. Model OLMo 3 saat ini tetap berfokus pada teks. Lihat [Lampiran Chat dan Input Multimodal](16-Lampiran-Chat-dan-Input-Multimodal.md).

## Menyelesaikan runtime native

Vulkan adalah backend inferensi produksi yang wajib ketika GPU fisik kompatibel tersedia; graf CPU hanya untuk referensi dan fallback jika GPU kompatibel tidak ada. Cakupan operator Vulkan dan residensi GPU masih harus diselesaikan. Runtime jangka panjang membutuhkan cakupan operator lengkap, benar, dan teruji, termasuk attention, positional encoding, normalisasi, operasi MLP, pengelolaan KV-cache, serta operasi lain yang dibutuhkan tiap arsitektur. Eksekusi Vulkan penuh, parity operator, anggaran memori, pemilihan perangkat, dan benchmark masih menjadi pekerjaan rekayasa.

## Perencana orkestrasi yang sepenuhnya native SIFO

Mesin orkestrasi SQLite-Git telah menyimpan rencana, tugas, hasil, dan peristiwa audit serta memvalidasi tindakan bertipe. Mode deterministiknya mendukung sejumlah kecil permintaan tanpa model AI.

Opsi perencanaan berbasis model saat ini menggunakan endpoint kompatibel Ollama yang dipilih terpisah. Tujuannya adalah mengganti koneksi perencana opsional itu dengan model native yang dikelola SIFO, sambil mempertahankan validator, tindakan allowlist, persetujuan eksplisit, dan jejak audit SQLite yang sama.

Aturan desain utamanya: model boleh mengusulkan rencana, tetapi kebijakan deterministik dan persetujuan pengguna yang eksplisit mengendalikan apa yang dapat dijalankan.

## Model Council dan federasi

Model Council di masa depan dapat memilih di antara model SIFO yang terpasang berdasarkan tugas, kemampuan, bahasa, modalitas, kualitas, dan anggaran sumber daya terukur. Desain yang lebih luas mengusulkan basis data SQLite terfederasi dan beberapa repositori Git untuk orkestrasi, model, memori, skill, penyimpanan, telemetri, dan integrasi. Koordinator multi-database/multi-repositori terfederasi sepenuhnya belum diterapkan.

## Skills dan plugin

Desain skill/plugin menjelaskan paket kemampuan berversi dengan manifes, input/output bertipe, izin, batas sumber daya, asal-usul, dan sandbox. Ini merupakan kontrak rekayasa dan arah masa depan, bukan klaim bahwa marketplace plugin publik atau ekosistem sandbox penuh sudah tersedia.

## Apa arti dukungan model yang nyata?

Model seharusnya melewati tingkat kompatibilitas eksplisit: diperiksa, dapat diimpor, penyimpanan terverifikasi, dapat diuji dengan referensi CPU, dapat dieksekusi di Vulkan, siap API, dan terkualifikasi untuk produksi.

Model tidak boleh dipasarkan sebagai dapat dijalankan hanya karena checkpoint dapat diunduh atau tensor dapat dimasukkan ke SQLite. Importer, graf eksekusi native, kebenaran keluaran, profil sumber daya, dan perilaku kegagalan semuanya membutuhkan bukti.

## Referensi desain

- [Universal Model Factory](../../docs/UNIVERSAL-MODEL-FACTORY.md)
- [Federated Orchestration dan Model Council](../../docs/FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md)
- [Sistem Skill dan Plugin](../../docs/SKILL-PLUGIN-SYSTEM.md)
- [Penyimpanan Bertingkat dan Memori](../../docs/TIERED-STORAGE-AND-MEMORY.md)
- [Runtime Vulkan–SQLite](../../docs/VULKAN-SQLITE-RUNTIME.md)
- [Orkestrasi SQLite-Git](../../docs/SQLITE-GIT-ORCHESTRATION.md)
- [Peta Jalan Rekayasa](../../ROADMAP.md)

Dokumen rancangan adalah spesifikasi atau usulan, kecuali implementasi dan pengujian penerimaan membuktikan perilaku yang dijelaskan.
