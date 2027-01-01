# Pengaturan Web Chat — Referensi Implementasi

Dokumen ini merupakan pasangan teknis dari [bab Wiki Pengaturan dan Konfigurasi](../../wiki/id/20-Pengaturan-dan-Konfigurasi.md). Nilai diambil dari sumber browser chat dan launcher paket saat ini.

## Default preferensi front-end

| Properti | Default | Arti |
|---|---|---|
| theme | midnight | ID tema pada elemen root dokumen |
| accent | lime | ID aksen pada elemen root dokumen |
| font | system | Stack sistem generik atau nama keluarga fontconfig |
| fontSize | 15 | Ukuran font utama percakapan dalam CSS px |
| temperature | 0.7 | Temperature sampling |
| topP | 0.95 | Sampling top-p |
| tokens | 256 | Maksimum token baru |
| sidebarCollapsed | false | Status tata letak sidebar desktop |
| memoryEnabled | true | Apakah retrieval memori tersimpan diminta |
| memoryReviewedOnly | true | Apakah retrieval dibatasi pada record reviewed |
| autoSaveChats | false | Opt-in penangkapan giliran chat native yang selesai |
| autoSaveSearchSources | false | Opt-in penangkapan metadata pencarian yang memenuhi syarat |

Checkbox Include extracted attachment text sengaja tidak menjadi bagian objek preferensi. Checkbox dibaca sebagai opsi tindakan ketika request penyimpanan memori dikirim dan tidak dipulihkan setelah halaman dimuat ulang.

## Persistensi browser

Origin SIFO saat ini menggunakan localStorage:

| Key | Data |
|---|---|
| sifo-webchat-prefs-v1 | Appearance, generasi, toggle memori, status sidebar desktop |
| sifo-webchat-v1 | Riwayat percakapan browser dan record percakapan UI |

Ini merupakan nilai profil browser, bukan profil pengguna global di server. Ekspor chat mengunduh array percakapan sebagai JSON dan bukan backup SQLite model, lampiran, atau knowledge memory.

## Implementasi Appearance

### ID tema

Ke-26 nilai selector adalah: midnight, dark, graphite, ocean, forest, sakura, light, system, dracula, nord, one-dark, monokai, github-dark, github-light, catppuccin-mocha, catppuccin-latte, rose-pine, everforest, tokyo-night, gruvbox-dark, gruvbox-light, solarized-dark, solarized-light, kanagawa, ayu-dark, dan high-contrast.

Nilai terpilih ditulis ke document.documentElement.dataset.theme. Palet didefinisikan di stylesheet webchat.

### ID aksen

Nilai selector adalah lime, blue, violet, orange, sky, rose, teal, cyan, pink, red, amber, emerald, dan indigo. Nilai terpilih ditulis ke document.documentElement.dataset.accent.

### Endpoint font

Browser memulai dengan opsi generik system, serif, dan mono, lalu meminta GET /api/fonts dari origin SIFO yang sama.

Server mencari fc-list melalui PATH dan menjalankan:

~~~bash
fc-list --format '%{family}\n'
~~~

Proses memiliki timeout lima detik. Implementasi memisahkan alias yang dipisahkan koma, memangkas nilai, menyaring nama kosong/terlalu panjang/karakter yang tidak didukung, menghapus duplikat, dan mengurutkan tanpa membedakan kapitalisasi. JSON berisi available, source, families, dan count. Jika fc-list tidak ada, gagal, timeout, atau menghasilkan status bukan nol, available bernilai false dan families kosong. Opsi generik tetap tersedia. Keluarga font terpilih yang tidak lagi dikembalikan akan kembali ke System default.

### Skala ukuran font

Kontrak slider adalah min=13, max=48, step=1, default=15. Ukuran font root utama diatur dalam CSS pixel. Skala UI dihitung sebagai:

~~~javascript
Math.min(1.5, Math.max(1, fontSize / 22))
~~~

Nilai tetap 1 sampai 22 px lalu meningkat di atasnya dengan batas 1,5. Ini terpisah dari zoom browser.

## Pemetaan request generasi

Untuk chat native, browser mengirim POST /api/chat dengan:

- memory_enabled
- memory_reviewed_only
- options.temperature
- options.top_p
- options.num_predict

Batas saat ini:

| Field | Default | Clamp |
|---|---:|---:|
| temperature | 0.7 | 0–2 |
| top_p | 0.95 | 0.01–1 |
| num_predict | 256 | 1–1.024 |

Browser menetapkan identifier model sifo/olmo3:stage4. Tidak ada pemilih model di Settings. Kontrol token membatasi token baru yang dihasilkan; bukan pemilih jendela konteks.

Untuk /api/chat native, browser meneruskan conversation_id sebagai kunci sesi ke executor. SIFO hanya mempertahankan prefix token persis yang sudah tersedia di KV cache sesi, lalu melakukan prefill pada suffix baru. Ketidakcocokan token, pemadatan konteks, sesi yang tidak ada, atau pengusiran cache akan secara aman memicu prefill baru. Cache ini hanya berlaku selama proses server berjalan dan dibatasi oleh SIFO_SESSION_KV_CACHE_MIB (default 256 MiB) serta SIFO_SESSION_KV_CACHE_MAX_SESSIONS (default 8). Sesi tidak aktif yang paling lama digunakan akan diusir lebih dahulu; sesi aktif yang melampaui batas byte akan dibuang setelah respons saat ini. Cache ini menyimpan state KV sementara, bukan bobot model atau rekaman percakapan persisten.

### Ketidaksesuaian temperature nol

Pembentuk request menggunakan ekspresi yang setara dengan Number(input) || 0.7. Karena JavaScript memperlakukan angka nol sebagai falsy, nilai 0.0 menyebabkan request membawa 0.7. Input HTML mengizinkan nol, tetapi jalur request tidak mempertahankannya. Perbaiki bersama regression test sebelum mendokumentasikan dukungan nilai tepat nol sebagai berfungsi.

## Pemetaan request knowledge memory

| Kontrol UI | Request atau perilaku |
|---|---|
| Use saved knowledge in answers | Boolean memory_enabled |
| Use reviewed knowledge only | Boolean memory_reviewed_only |
| Auto-save completed AI chats | Setelah giliran native selesai, pesan chat terbaca dikirim ke endpoint remember |
| Auto-save web, Wikipedia and media search results | Metadata hasil yang memenuhi syarat dikirim ke endpoint ingest |
| Include extracted attachment text | Referensi/teks lampiran yang memenuhi syarat disertakan dalam aksi remember saat dicentang |

Opsi auto-capture nonaktif secara default. Aturan trust di server menentukan apakah konten baru berstatus unverified dan memenuhi syarat retrieval reviewed-only. Penyimpanan tidak melatih ulang bobot model.

Penyimpanan manual membaca percakapan aktif dan menyertakan pesan user/assistant yang terbaca. Referensi lampiran bersifat opsional berdasarkan checkbox tindakan. Pencarian memori meminta hingga delapan record. Review dan delete memerlukan konfirmasi browser.

Lihat [Continuous Learning and Knowledge Memory](../CONTINUOUS-LEARNING-KNOWLEDGE-MEMORY.md) untuk skema, aturan trust, dan pipeline retrieval lengkap.

## Variabel launcher layanan terpasang

| Variabel | Default | Validasi/efek |
|---|---|---|
| SIFO_HOST | 127.0.0.1 | Alamat bind HTTP native |
| SIFO_PORT | 11435 | Port HTTP native |
| SIFO_BACKEND | vulkan | Nilai yang didukung untuk inferensi model: `vulkan`; `auto` dan `cpu` tidak didukung |
| SIFO_START_TIMEOUT | 120 | Integer positif; waktu tunggu kesiapan HTTP |
| SIFO_REQUIRE_VULKAN | 0 | Flag preflight installer legacy; flag ini tidak mengaktifkan fallback inferensi CPU dan tidak boleh melemahkan kebijakan runtime wajib Vulkan |

Pengaturan ini terpisah dari localStorage browser. Secara default layanan bind ke loopback. Jangan mengaktifkan binding antarmuka publik tanpa rancangan keamanan jaringan yang disengaja.

Helper start paket memakai ~/.local/share/sifo dan meneruskan path tersebut ke layanan. Walaupun Python CLI mengambil default data home dari SIFO_HOME, export SIFO_HOME lain saja tidak memindahkan instalasi yang dikelola helper paket.

## Sumber kebenaran

- Kontrol browser, default, event handler, dan key localStorage: src/sifo/runtime/webchat.py
- Implementasi dan route /api/fonts: src/sifo/runtime/ollama_native_bridge.py
- Argumen CLI layanan native dan default data home: src/sifo/cli.py
- Variabel dan perilaku startup layanan terpasang: packaging/start.sh dan packaging/status.sh
- Preflight installer Vulkan: packaging/install.sh
