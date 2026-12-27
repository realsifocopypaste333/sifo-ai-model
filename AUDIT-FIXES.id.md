# Catatan Audit Keandalan dan Perbaikan Git SIFO Native AI

File ini merupakan ringkasan Bahasa Indonesia untuk catatan audit berbahasa Inggris. Workflow GitHub Actions untuk commit terkait merupakan sumber otoritatif status CI.

## 28 Desember 2026 — Pencarian langsung tidak boleh jatuh ke AI

### Celah yang direproduksi

Jaminan pemisahan pencarian sebelumnya hanya ada di browser. Bundle browser lama, klien lain melalui endpoint kompatibel Ollama, atau classifier UI yang tidak cocok masih dapat mengirim instruksi pencarian eksplisit ke /api/chat atau /api/generate. Permintaan itu bisa memilih model dan menjalankan native inference executor.

Tes sebelumnya hanya membuktikan bahwa /api/web-search dan /api/media-search terpisah dari inferensi, belum membuktikan bahwa instruksi pencarian yang masuk melalui endpoint chat ditangkap sebelum model dipilih.

### Perbaikan sisi server

- Tambahkan classifier intent pencarian deterministik kedua di native bridge.
- Periksa hanya giliran pengguna terbaru.
- Kenali permintaan web, Wikipedia, berita, informasi game, gambar, video, serta audio/musik dalam bahasa Inggris dan Indonesia.
- Intersep /api/chat dan /api/generate sebelum resolusi model.
- Gunakan provider web/media yang sudah ada dan bentuk respons kompatibel Ollama.
- Respons langsung membawa sifo.route=direct-search dan sifo.model_invoked=false.
- Kegagalan provider mengembalikan HTTP 502 dan tidak pernah memanggil model.
- Tambahkan tes endpoint dengan nama model sengaja tidak valid; tes hanya dapat lulus bila pencarian diproses sebelum registry model dipanggil.
- Pertanyaan percakapan/penjelasan biasa tetap berada pada jalur AI.

### Status verifikasi

Catatan sumber menyatakan tes matriks intent, isolasi endpoint, suite Python, shell, lint, dan OLMo3 parity masih menunggu CI commit terkait ketika entri itu ditulis. Periksa hasil Actions terkini sebelum menyatakan semua pemeriksaan lulus.

## 28 Desember 2026 — Pencarian langsung dan fallback Wikipedia diperluas

Perbaikan sebelumnya mencakup:
- Routing deterministik untuk perintah pencarian eksplisit, variasi awalan/akhiran Wikipedia, Fandom/Wikia, Grokipedia, sumber resmi, web/berita, informasi game, audio/musik, gambar, dan video.
- Pembersihan subjek kueri media, termasuk kata depan seperti by, on, dan in.
- API pencarian resmi MediaWiki dijalankan bersamaan dengan DDGS untuk kueri Wikipedia; salah satu sumber dapat menghasilkan hasil jika yang lain gagal.
- Fallback MediaWiki action=parse untuk pratinjau halaman artikel Wikipedia bila pengambilan HTML publik gagal; teks ditandai jelas sebagai hasil render API.
- Tes regresi memastikan jalur langsung tidak menjalankan native model executor.

### Riwayat CI yang tercatat pada sumber

Pada percobaan awal commit 1630f964eec8bc001243ee9c0b90b17a8bae592a, shell syntax, compileall, dan Ruff lulus. Pytest gagal: 177 passed, 1 failed, 1 skipped. Kegagalan adalah kueri “find anime videos on YouTube”; cleaner menghapus nama platform tetapi menyisakan kata “on”, sehingga kueri menjadi “anime on”. Perbaikan berikutnya menghapus preposisi tersebut dan mempertahankan tes regresinya.

Status parity OLMo 3 pada percobaan tersebut masih pending saat catatan ditulis. Jangan mengubah status historis “pending” menjadi “lulus” tanpa hasil Actions commit yang sesuai.

## 27 Desember 2026 — Pencarian Wikipedia langsung dan Stop yang jujur

Kegagalan yang direproduksi:
- Frasa Wikipedia tertentu tidak cocok classifier browser dan jatuh ke endpoint chat sehingga memanggil model.
- Handler Stop membatalkan fetch browser tanpa menunggu runtime mengakui pembatalan, sehingga UI dapat menampilkan “Generation stopped” padahal inferensi belum berhenti.
- /api/cancel tidak mengenali ID jika Stop tiba sebelum handler chat mendaftarkan permintaan.

Perbaikan:
- Routing bentuk prefix/suffix Wikipedia eksplisit ke endpoint web-search independen.
- Browser hanya abort langsung untuk provider search. Untuk AI, UI menunggu acknowledgement /api/cancel dan penutupan kooperatif runtime.
- Event pembatalan singkat berbatas disediakan jika Stop datang sebelum registrasi; event dipakai lagi saat permintaan chat masuk.
- Native OLMo executor menerima event dan graph memeriksanya pada batas token/prefill yang aman.
- Tes regresi ditambahkan untuk pola pencarian dan race pembatalan.

## Aturan audit dan privasi Git

Gunakan log CI untuk status setiap commit. Jangan mengedit catatan historis agar tampak seperti tes yang sebelumnya pending telah lulus. Jangan commit token, kata sandi, kunci privat, percakapan pengguna, file model besar, database SQLite runtime, atau cache. Audit harus mencatat reproduksi, commit perbaikan, dan hasil verifikasi sebenarnya.
