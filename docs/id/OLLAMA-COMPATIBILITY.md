# Server SIFO Kompatibel Ollama — Antarmuka Klien

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Tujuan

SIFO menyediakan paket model native .sifomodel dan berperilaku seperti server Ollama bagi klien Ollama, sambil tetap menjadi mesin inferensi independen. CLI Ollama dan aplikasi kompatibel berbicara protokol HTTP Ollama ke layanan bridge SIFO melalui sifo ollama-native-serve.

SIFO mencantumkan model yang dikelola SIFO dari registry SQLite dan menjalankan permintaan melalui runtime native miliknya. Ollama standar tidak memahami file .sifomodel secara native; klien harus diarahkan ke endpoint bridge SIFO. Bridge tidak menjalankan, memanggil, mem-proxy, atau bergantung pada daemon Ollama atau llama.cpp.

**Kompatibilitas hanya pada batas klien/protokol.** Runtime model, scheduler, pengelola memori, penyimpanan, dan orkestrasi plugin tetap dimiliki SIFO.

## Pengalaman pengguna

Setelah SIFO berjalan pada alamat kompatibilitasnya, pengguna dapat mengarahkan CLI Ollama:

~~~bash
OLLAMA_HOST=http://127.0.0.1:11435 ollama list
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo/olmo3:stage4
~~~

CLI eksperimental saat ini menggunakan port default 11435 dan bind ke 127.0.0.1; keduanya dapat dikonfigurasi. Layanan Ollama yang telah terpasang dapat tetap berjalan pada portnya sendiri.

Model dicantumkan oleh bridge SIFO yang terhubung, bukan daemon Ollama lain yang tidak terkait. Bridge SIFO harus berjalan agar perintah ini menggunakan model SIFO. Ini bukan klaim bahwa semua perintah Ollama sudah didukung; kompatibilitas harus diterapkan dan diverifikasi per endpoint.

## Persyaratan server dan matriks endpoint

Server perlu bind address/port yang dapat dikonfigurasi, validasi permintaan, streaming/pembatalan, identitas model yang benar, metadata, parameter konteks, template, pelaporan kemampuan, pemetaan nama model ke manifes SIFO, serta error akurat untuk operasi yang tidak didukung.

Permukaan eksperimental saat ini:

| Endpoint | Tujuan | Status |
|---|---|---|
| GET /api/version | Versi server | Respons kompatibel |
| GET /api/tags | Daftar model | Diimplementasikan untuk model SIFO yang dimuat |
| GET /api/show | Metadata/template model | Diimplementasikan untuk model SIFO yang dimuat |
| POST /api/chat | Generasi chat | Graf SIFO eksperimental; perlu template chat model |
| POST /api/generate | Generasi teks | Graf SIFO eksperimental |
| POST /api/embed | Embedding | Hanya jika model/runtime embedding tersedia |
| POST /api/embeddings | Klien embedding legacy | Belum atau perlu error kompatibilitas terdokumentasi |
| POST /api/pull | Unduh model | Hanya melalui registry/impor SIFO yang aman |
| POST /api/create | Buat model dari Modelfile | Hanya subset yang secara eksplisit diterapkan |
| POST /api/copy dan DELETE /api/delete | Manajemen model | Belum didukung penuh |

Skema request/response harus dipatok terhadap perilaku API Ollama terdokumentasi dan dilindungi contract tests. Menerima JSON saja bukan bukti kompatibilitas.

## Jalur permintaan native

~~~text
CLI / aplikasi desktop Ollama
          |
          v
Server HTTP kompatibilitas SIFO
          |
          v
Adapter protokol + validasi skema
          |
          v
Runtime inferensi native SIFO
          |
       referensi CPU / backend Vulkan wajib (inferensi CPU hanya tanpa GPU Vulkan kompatibel)
          |
          v
Chunk tensor SQLite + cache terbatas
          |
          v
Respons kompatibel Ollama
~~~

Adapter protokol tidak boleh memanggil proses Ollama, llama-server, llama.cpp runner, atau server model eksternal.

## Nama model dan siklus hidup

Model SIFO dari impor .sifomodel muncul melalui /api/tags dengan nama/tag kompatibel Ollama. /api/show memberikan metadata jujur dari manifes SIFO. Nama model yang dijalankan harus dipetakan ke identitas model SIFO, tokenizer, template, dan konfigurasi generasi yang tepat.

Model tidak boleh ditampilkan sebagai runnable sebelum tokenizer, tensor wajib, dan implementasi inferensi tersedia. Impor adalah workflow akuisisi model eksplisit dan memverifikasi revisi sumber, lisensi, checksum, serta integritas SQLite.

Direktif Modelfile, format kuantisasi, atau tindakan lifecycle yang tidak didukung harus menghasilkan error yang jelas, bukan diabaikan diam-diam.

## Isolasi dan coexistence

- Jangan mengedit unit systemd, konfigurasi, model, environment, atau direktori data Ollama pengguna.
- Jangan menghentikan atau memulai ulang Ollama.
- SIFO memakai layanan, konfigurasi, model database, cache, dan log sendiri.
- Installer memakai port terpisah yang dapat dikonfigurasi dan memeriksa konflik.
- Pengguna memilih mengarahkan CLI/aplikasi ke SIFO dengan mengatur endpoint. Mengembalikan endpoint mengarahkan CLI kembali ke daemon Ollama normal.
- Uninstaller SIFO hanya menghapus file/layanan SIFO.

## Gerbang verifikasi

Contract tests harus mencakup setiap endpoint, field, status code, dan error yang didukung. Uji streaming/chunk terminal, smoke test CLI Ollama resmi dengan OLLAMA_HOST ke SIFO, metadata /api/tags, generasi nyata melalui ollama run, process tree tanpa subprocess Ollama/llama.cpp, trace runtime CPU/Vulkan native SIFO dan pembaca tensor SQLite, serta coexistence dengan daemon Ollama terpisah.

## Status implementasi

Fondasi yang tersedia:
- Impor/ekspor .sifomodel dengan shard tensor SQLite, inventaris checksum, validasi jalur aman, streaming chunk, staging, dan promosi.
- Server HTTP kompatibel Ollama milik SIFO dengan /api/version, /api/tags, /api/ps, /api/show, /api/chat, dan /api/generate.
- Perintah sifo ollama-native-serve, default localhost port 11435. Tidak menjalankan atau mengubah daemon Ollama standar.
- Graf referensi CPU OLMo 3 Stage 4 untuk tes kebenaran; inferensi produksi wajib Vulkan pada GPU kompatibel, dan CPU hanya fallback tanpa GPU tersebut; template chat dirender dalam sandbox Jinja.
- CI memeriksa fixture graf sintetis dan perilaku protokol.

Belum terkualifikasi produksi:
- Parity logits dan prompt-output checkpoint OLMo 3 nyata terhadap Transformers resmi masih belum diverifikasi.
- Cakupan operator Vulkan masih dikembangkan; operator yang belum tersedia harus gagal secara eksplisit dan tidak boleh dialihkan ke komputasi model CPU saat GPU Vulkan tersedia.
- Streaming mengirim respons selesai sebagai satu chunk, bukan token inkremental; pembatalan belum tersedia.
- Embedding, pull, create, copy, delete, dan endpoint Ollama lain belum diterapkan.
- Tes end-to-end CLI resmi dan coexistence Vulkan nyata masih belum tuntas.

Jangan mengiklankan kompatibilitas penuh. Bridge adalah subset protokol eksperimental yang telah diimplementasikan.
