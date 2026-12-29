# API HTTP dan Kompatibilitas Klien

## Layanan SIFO

SIFO menjalankan layanan HTTP lokal miliknya sendiri. Alamat bawaan adalah http://127.0.0.1:11435.

Alamat bind bawaan adalah localhost sehingga layanan dapat dijangkau dari komputer yang sama tanpa otomatis diekspos ke jaringan lokal atau internet publik. Chat browser disajikan oleh layanan yang sama. Permintaan chat biasa diarahkan ke eksekutor model native SIFO; permintaan web dan media langsung menggunakan endpoint terpisah.

## Kelompok endpoint lokal

| Rute | Tujuan |
|---|---|
| GET / | Menyajikan antarmuka web chat SIFO. |
| GET /api/version | Melaporkan versi layanan. |
| GET /api/tags | Mencantumkan identitas model SIFO yang tersedia saat ini. |
| GET /api/ps | Melaporkan informasi model yang dimuat/berjalan jika didukung. |
| POST /api/show | Mengembalikan metadata model yang dimuat. |
| POST /api/chat | Mengirim percakapan ke runtime SIFO. |
| POST /api/generate | Mengirim permintaan generasi teks. |
| /api/web-search | Menjalankan pencarian langsung web/berita/Wikipedia. |
| /api/media-search | Menjalankan pencarian langsung gambar, video, atau audio. |
| POST /api/attachments | Mengunggah satu atau beberapa lampiran chat lokal dengan multipart/form-data. |
| GET /api/attachments?conversation_id=... | Mencantumkan metadata lampiran untuk percakapan. |
| GET /api/attachments/{id}?conversation_id=... | Mengunduh lampiran; view=1 mengaktifkan pratinjau inline gambar/audio/video. |
| DELETE /api/attachments/{id}?conversation_id=... | Menghapus lampiran dan chunk SQLite-nya. |

Field permintaan/respons yang didukung masih merupakan subset eksperimental. Periksa implementasi dan pengujian pada branch saat ini untuk skema tepat yang diterima.

## Mengunggah dan menggunakan lampiran chat

UI browser menangani permintaan multipart secara otomatis. API unggah mengharapkan field conversation_id dan satu atau beberapa field files:

~~~bash
curl -X POST http://127.0.0.1:11435/api/attachments \
  -F 'conversation_id=demo_chat_001' \
  -F 'files=@./catatan-proyek.txt'
~~~

Respons berisi ID lampiran opak dan metadata. Untuk menggunakan file tersebut dalam permintaan chat native, sertakan ID-nya pada pesan pengguna yang relevan:

~~~bash
curl http://127.0.0.1:11435/api/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "sifo/olmo3:stage4",
    "conversation_id": "demo_chat_001",
    "messages": [{
      "role": "user",
      "content": "Ringkas catatan ini.",
      "attachment_ids": ["<id-lampiran-dari-respons-unggah>"]
    }],
    "stream": false
  }'
~~~

Server memastikan setiap lampiran dimiliki percakapan yang disebutkan, mengambil teks hasil ekstraksi, lalu menambahkannya sebagai data tidak tepercaya yang diberi label secara eksplisit. Unggah file tidak berarti model otomatis memahami gambar/audio/video mentah.

## Batas unggah terkini

Antarmuka saat ini menerima hingga 8 file per permintaan unggah dan 12 file per percakapan. **SIFO tidak menetapkan batas byte aplikasi tetap per file, per batch, atau per percakapan**; kapasitas praktis dibatasi oleh ruang penyimpanan yang tersedia. Unggahan dialirkan ke SQLite dalam chunk terbatas.

Ekstraksi dokumen otomatis memiliki jendela input parser 64 MiB. File asli yang lebih besar tetap disimpan utuh tetapi tidak otomatis diekstrak ke konteks chat. Ekspansi ZIP dan arsip sejenis memiliki batas tersendiri untuk mitigasi arsip berbahaya. Basis data lampiran SQLite secara default berada di direktori data SIFO, pada file attachments.sqlite3; jika SIFO_HOME diatur, file berada di direktori tersebut.

## Memeriksa layanan

~~~bash
curl http://127.0.0.1:11435/
curl http://127.0.0.1:11435/api/version
curl http://127.0.0.1:11435/api/tags
~~~

## Contoh permintaan chat

~~~bash
curl http://127.0.0.1:11435/api/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "sifo/olmo3:stage4",
    "messages": [
      {"role": "user", "content": "Jelaskan SQLite dengan bahasa sederhana."}
    ],
    "stream": false,
    "options": {
      "temperature": 0.2,
      "num_predict": 64
    }
  }'
~~~

## Klien kompatibel Ollama

SIFO mengimplementasikan subset eksperimental protokol HTTP Ollama. CLI Ollama atau klien lain yang kompatibel dapat diarahkan secara eksplisit ke SIFO:

~~~bash
OLLAMA_HOST=http://127.0.0.1:11435 ollama list
OLLAMA_HOST=http://127.0.0.1:11435 ollama run sifo/olmo3:stage4
~~~

CLI dalam contoh tersebut menjadi klien layanan HTTP SIFO. Hal ini **tidak** membuat daemon Ollama standar memahami tensor SQLite atau format .sifomodel.

- SIFO memiliki server HTTP dan eksekusi model native.
- SIFO tidak memulai, mem-proxy, mengubah, atau bergantung pada daemon Ollama standar.
- Permintaan kompatibel Ollama dieksekusi oleh runtime native SIFO.
- Kompatibilitas penuh API Ollama tidak diklaim.
- Daemon Ollama standar dapat tetap terpasang secara terpisah; pilih endpoint SIFO hanya untuk pemanggilan klien yang ingin diarahkan ke SIFO.

## Batas kompatibilitas

Proyek mengimplementasikan subset eksperimental, termasuk daftar versi/model, metadata model, chat, dan rute generasi. Tidak semua perintah Ollama didukung. Jangan menganggap seluruh endpoint manajemen model atau embedding, operasi pull/create/copy/delete, semua direktif Modelfile, atau streaming token inkremental tersedia.

Jalur respons saat ini dapat mengembalikan generasi yang sudah selesai sebagai satu chunk respons, bukan mengalirkan setiap token saat dihasilkan. Periksa [Gambaran Umum Proyek](01-Gambaran-Umum-Proyek.md) dan [catatan keamanan](08-Keamanan-dan-Privasi.md) sebelum mengubah alamat bind.
