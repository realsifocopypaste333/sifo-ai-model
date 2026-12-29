# Membangun SIFO dari Nol: Panduan Rekayasa Praktis

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

Panduan ini menjelaskan cara mereproduksi baseline rekayasa SIFO dari checkout bersih, hubungan antarsubsistem, serta cara memperluas implementasi tanpa mencampuradukkan kode yang sudah tersedia dengan sasaran desain masa depan.

> **Cakupan dan status:** SIFO adalah pratinjau rekayasa eksperimental. Jalur referensi native saat ini adalah OLMo 3 1B Stage 4 Instruct. Panduan ini merujuk pada branch sifo-native-ai-002. Panduan ini tidak menyatakan bahwa semua keluarga model, inferensi full-GPU, atau pemahaman gambar/audio/video mentah sudah tersedia.

## 1. Apa yang sedang dibangun?

SIFO terdiri dari beberapa bagian yang bekerja bersama:

1. SQLite model store untuk identitas model, metadata tensor, chunk tensor, aset tokenizer/konfigurasi, dan integritas.
2. Importer checkpoint yang mengubah checkpoint upstream dengan revisi tetap ke penyimpanan SQLite SIFO.
3. Runtime model native SIFO yang membaca checkpoint SQLite dan mengeksekusi graf OLMo 3 yang didukung.
4. Layanan HTTP lokal dan browser chat yang mengarahkan permintaan ke eksekutor native.
5. Mesin orkestrasi SQLite-Git yang menyimpan rencana bertipe, status tugas, hasil, peristiwa audit, dan menjalankan operasi Git terbatas.
6. Subsistem lampiran chat yang menyimpan file asli pada basis data SQLite terpisah dan mengekstrak teks dari format dokumen yang didukung.
7. Alur pengembang/rilis untuk pengujian, validasi, pemaketan, dan instalasi.

Pemisahan utama:

~~~text
Kode sumber / kebijakan / pengujian
               |
               v
              Git
               |
Checkpoint -> importer + validasi
               |
               v
        SQLite model store
               |
               v
    Runtime OLMo 3 native SIFO
               |
               v
      Layanan HTTP lokal SIFO
               |
         Browser / klien

Tugas pengguna -> planner bertipe -> validasi + persetujuan
                         |
                         v
              Orkestrasi SQLite <-> Git

Lampiran -> penyimpanan SQLite -> ekstraksi lokal -> konteks chat
~~~

SQLite menyimpan data terstruktur; SQLite tidak melakukan matematika jaringan saraf. Git memberi versi pada perangkat lunak dan kontrak rekayasa. Runtime SIFO menjalankan model.

## 2. Implementasi saat ini dan sasaran masa depan

| Area | Implementasi saat ini | Belum dibuktikan |
|---|---|---|
| Model referensi | OLMo 3 1B Stage 4 Instruct | Dukungan universal untuk model sembarang |
| Penyimpanan | Katalog tensor SQLite, payload ber-chunk, aset, hash | Konversi otomatis semua model upstream |
| Impor | Importer Safetensors OLMo 3 dengan revisi tetap | Importer umum untuk setiap arsitektur |
| Inferensi | Graf CPU sebagai referensi; inferensi produksi wajib Vulkan pada GPU kompatibel | Graf GPU-resident penuh dan penghapusan transfer |
| Vulkan | Backend komputasi wajib untuk operator model yang didukung pada GPU kompatibel | Residensi perangkat penuh, KV cache GPU, tanpa readback rutin antaroperator |
| Orkestrasi | Catatan SQLite, perencanaan deterministik, tindakan tervalidasi, persetujuan tulis | Planner model sepenuhnya native di semua alur |
| Chat | UI browser dan layanan HTTP lokal | Hosting internet multi-pengguna produksi |
| Lampiran | Penyimpanan asli, ekstraksi dokumen, unggah/pratinjau media | Pemahaman gambar mentah, OCR, transkripsi, pemahaman video |
| Paket model | Impor/ekspor awal .sifomodel | Kompatibilitas universal |

Jangan menjadikan peta jalan atau proposal arsitektur sebagai bukti bahwa fitur telah tersedia. Tingkat dukungan model harus sesuai importer, runtime, tes, dan validasi perangkat keras yang benar-benar ada.

## 3. Menyiapkan mesin pengembangan

Target terdokumentasi adalah Linux berbasis Debian 64-bit, termasuk Debian 12, Debian 13, dan Debian Testing, dengan Python 3.11 atau lebih baru.

Pasang alat sistem:

~~~bash
sudo apt update
sudo apt install -y \
  git ca-certificates curl wget \
  python3 python3-venv python3-pip python3-dev \
  build-essential pkg-config
~~~

Periksa versi:

~~~bash
python3 --version
git --version
curl --version
wget --version
~~~

Jalankan installer SIFO sebagai pengguna biasa, bukan root. Gunakan sudo hanya untuk memasang paket sistem. Belum ada persyaratan minimum RAM/VRAM universal yang diterbitkan; pemeriksaan ruang disk installer bukan kualifikasi performa.

Clone branch pengembangan:

~~~bash
git clone --branch sifo-native-ai-002 --single-branch \
  https://github.com/realsifocopypaste333/sifo-ai-model.git
cd sifo-ai-model
git status --short --branch
git branch --show-current
git log -1 --oneline --decorate
~~~

Mulailah dari working tree bersih agar perubahan dan kegagalan tes mudah ditelusuri.

## 4. Membuat lingkungan Python dan memasang extra

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev,import,inference,server,vulkan,websearch,attachments]'
~~~

Mode editable mengimpor kode langsung dari checkout. Proyek menggunakan Hatchling dan mendeklarasikan dependensi khusus fitur sebagai extra opsional.

| Extra | Kegunaan |
|---|---|
| import | Safetensors, NumPy, Zstandard, tokenizers, unduhan Hugging Face |
| inference | NumPy, tokenizers, Zstandard, template Jinja |
| reference | Alat pembanding PyTorch/Transformers |
| server | FastAPI dan Uvicorn |
| vulkan | Backend Python wgpu untuk Vulkan |
| websearch | DDGS, yt-dlp, Deno, requests, py7zr |
| attachments | Ekstraksi PDF, spreadsheet, dan presentasi |
| dev | pytest dan Ruff |
| training | Eksperimen PyTorch, Transformers, PEFT, Accelerate |

Pasang hanya dependensi yang dibutuhkan. Periksa paket dan CLI:

~~~bash
python -c 'import sifo; print(sifo.__file__)'
sifo --help
~~~

## 5. Memahami struktur repositori

| Jalur | Tanggung jawab |
|---|---|
| pyproject.toml | Metadata paket, Python, extra, entry point CLI, konfigurasi tes/lint |
| src/sifo/cli.py | CLI dan dispatch perintah |
| src/sifo/storage/model_store.py | Skema SQLite, tensor, chunk, hash, integritas |
| src/sifo/importers/olmo3_safetensors.py | Inspeksi dan impor checkpoint OLMo 3 |
| src/sifo/model_setup_native.py | Unduh snapshot Hugging Face dan orkestrasi impor |
| src/sifo/runtime/sqlite_checkpoint.py | Pembacaan checkpoint, tokenizer, tensor, rentang data |
| src/sifo/runtime/olmo3_native.py | Profil OLMo 3, staging tensor, cache, facade model |
| src/sifo/runtime/olmo3_graph.py | Graf referensi CPU, operator, attention, KV-cache |
| src/sifo/runtime/vulkan_backend.py | Backend perkalian matriks Vulkan |
| src/sifo/runtime/ollama_native_executor.py | Adapter runtime native ke kontrak layanan |
| src/sifo/runtime/ollama_native_bridge.py | HTTP lokal, browser chat, API kompatibilitas, pencarian, unggah |
| src/sifo/runtime/webchat.py | Antarmuka browser |
| src/sifo/storage/attachment_store.py | Basis data lampiran terpisah |
| src/sifo/orchestration/engine.py | Orkestrasi SQLite-Git dan kebijakan tindakan |
| src/sifo/model_package.py | Impor/ekspor .sifomodel |
| models/ dan policies/ | Manifes model dan kebijakan |
| tests/ dan scripts/acceptance/ | Tes dan alat penerimaan checkpoint penuh |
| packaging/ | Installer dan skrip operasional |
| wiki/ dan docs/ | Panduan navigasi dan referensi rekayasa |
| .github/workflows/ | CI dan workflow parity |

Perubahan yang sehat biasanya menyentuh satu modul, tes terfokus, dan halaman dokumentasi terkait.

## 6. Membangun SQLite model store

Implementasi berada di src/sifo/storage/model_store.py. Skema inti:

| Tabel | Peran |
|---|---|
| model_store_meta | Versi skema model store |
| models | ID model, repositori/revisi upstream, lisensi, manifes, waktu |
| tensors | Nama, dtype, shape, layer, panjang byte, jumlah chunk, SHA-256 |
| tensor_chunks | Payload berurutan, ukuran mentah, codec, checksum, BLOB |

Tensor dipecah menjadi chunk yang dapat dialamatkan secara independen. Ukuran bawaan chunk adalah 4 MiB dan dapat dikonfigurasi.

Aturan keselamatan: buat direktori induk; aktifkan foreign key; gunakan busy timeout terbatas; aktifkan WAL; validasi penanda versi skema; tolak skema yang tidak dikenal; jaga keunikan ID; dan gunakan transaksi eksplisit untuk metadata/payload terkait.

Jalur penyisipan menerima iterable byte, membagi input sesuai batas chunk, menghitung SHA-256 per chunk serta tensor penuh, opsional mengompresi chunk, menyimpan metadata, dan commit catatan yang konsisten setelah penulisan berhasil. Jangan membaca seluruh model menjadi satu buffer Python.

Runtime membutuhkan daftar metadata tanpa memuat payload, stream chunk terverifikasi, pembacaan rentang terbatas, rekonstruksi sesuai kebutuhan, dan pemeriksaan integritas. Kerusakan harus dilaporkan, bukan mengirim byte tidak terverifikasi ke operator.

Jalankan tes:

~~~bash
pytest -q tests/test_model_store.py
~~~

Tes harus mencakup pembuatan skema, penolakan versi, registrasi model, round-trip tensor, urutan chunk, kompresi, checksum, range read, dan korupsi.

## 7. Mengimpor model pralatih ke SQLite

Importer referensi berada di src/sifo/importers/olmo3_safetensors.py.

Checkpoint referensi:
- Repositori: ArchSpace-Collection/OLMo3-1B-stage4-instruct
- ID model SIFO: olmo3-1b-stage4-instruct
- Revisi tetap: 927c7e727f830e647007195de7c3cdb6508b5d87

Revisi tersebut adalah commit Hugging Face immutable 40 karakter. Jangan mengandalkan nama branch bergerak seperti main untuk impor yang dapat direproduksi. Tinjau lisensi model upstream secara terpisah dari lisensi SIFO.

Importer mengharapkan config.json, tokenizer.json dan metadata tokenizer, shard Safetensors, indeks bobot jika terpisah, SHA256SUMS upstream, serta aset konfigurasi/tokenizer tambahan. Jangan mencampur shard dari revisi berbeda.

Jalankan native setup:

~~~bash
sifo model-setup-native-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --download-cache "$HOME/.local/share/sifo/downloads/huggingface" \
  --model-id olmo3-1b-stage4-instruct \
  --revision 927c7e727f830e647007195de7c3cdb6508b5d87 \
  --chunk-bytes 4194304 \
  --read-bytes 4194304
~~~

Perintah mengunduh snapshot dengan revisi tetap, memanggil importer OLMo 3, lalu memeriksa kelengkapan dan integritas. Perintah menolak mengganti ID model yang sudah ada. Gunakan ID model atau basis data lain untuk eksperimen; jangan menimpa checkpoint terverifikasi.

Jika snapshot lengkap sudah tersedia secara lokal:

~~~bash
sifo model-import-olmo3 \
  --source-dir /path/to/pinned/OLMo3-1B-stage4-Instruct \
  --revision 927c7e727f830e647007195de7c3cdb6508b5d87 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct \
  --chunk-bytes 4194304 \
  --read-bytes 4194304
~~~

Importer memvalidasi revisi, header Safetensors, inventaris tensor, indeks layer, pembacaan terbatas, dtype/shape, aset, asal-usul, hash, checksum upstream, dan komponen model yang wajib. Payload BF16 disimpan sebagai byte little-endian tanpa perlu mengonversi seluruh checkpoint ke array NumPy.

~~~bash
pytest -q tests/test_olmo3_importer.py tests/test_olmo3_checkpoint.py
~~~

## 8. Memeriksa checkpoint SQLite

Checkpoint reader berada di src/sifo/runtime/sqlite_checkpoint.py. Ia memisahkan penyimpanan dari eksekusi, membuka catatan model, memuat konfigurasi/tokenizer, mencantumkan metadata tensor, mengalirkan chunk terverifikasi, mendekode dtype yang didukung, dan membaca rentang matriks terbatas.

~~~bash
sifo model-info-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct

sifo model-verify-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct
~~~

Verifikasi harus mengembalikan status integritas sukses secara eksplisit. Keberadaan file database atau jumlah tensor bukan bukti model lengkap.

## 9. Menerapkan runtime OLMo 3 native

Runtime memahami arsitektur, bukan menebak perilaku model dari nama file. Modul olmo3_native.py memvalidasi tipe dan arsitektur, jumlah layer/dimensi hidden, attention heads dan key/value heads, dimensi head, sliding window, konteks maksimum, epsilon RMS normalization, jadwal attention tiap layer, dan kebutuhan Q/K normalization.

Konfigurasi yang tidak sesuai graf harus ditolak secara aman. Jangan menebak pemetaan tensor untuk checkpoint yang tidak kompatibel.

Facade SQLite-native memuat tensor ke cache LRU berbatas byte. Proyeksi besar dapat dibaca sebagai ubin baris, bukan dialokasikan penuh. Ini desain out-of-core, bukan memori nol: aktivasi, ubin sementara, KV cache, tensor terdekode, cache halaman SQLite, dan buffer GPU tetap membutuhkan memori.

Graf referensi CPU berada di olmo3_graph.py dan menerapkan kontrak checkpoint, termasuk jadwal attention, normalisasi, positional encoding, MLP, residual, dan cache. Urutan kerja yang disarankan:
1. Baca konfigurasi dan tokenizer upstream tepat.
2. Validasi nama/shape/dtype tensor serta tied-weight.
3. Buat operator referensi kecil dan tes unit.
4. Terapkan jalur forward CPU lengkap.
5. Validasi prefill dan decode autoregresif secara terpisah.
6. Validasi generasi teks berbasis tokenizer.
7. Bandingkan intermediate output dan logits dengan referensi.
8. Optimalkan memori/perangkat setelah benar.

Tensor di SQLite bukan mesin inferensi; tes matriks bukan transformer lengkap; tes hidden state bukan bukti generasi teks. Penerimaan end-to-end harus menghasilkan token dari checkpoint hasil impor.

Graf CPU hanya untuk referensi kebenaran dan fallback perangkat keras jika GPU fisik kompatibel Vulkan tidak tersedia. Pada mesin yang memiliki GPU Vulkan, inferensi produksi wajib menggunakan Vulkan.

~~~bash
sifo model-generate-olmo3 \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct \
  --prompt "Explain what SQLite is in simple terms." \
  --max-tokens 128 \
  --context-tokens 2048 \
  --backend vulkan
~~~

Catat perintah serta lingkungan saat melaporkan hasil. Parameter dapat mencakup jumlah token baru, temperature, top-k, top-p, seed, konteks, ukuran cache tensor, dan backend.

## 10. Batas backend CPU dan Vulkan

Backend Vulkan berada di src/sifo/runtime/vulkan_backend.py dan merupakan backend inferensi wajib ketika GPU fisik kompatibel tersedia. Operator yang didukung harus dijalankan melalui Vulkan; operator yang belum tersedia harus gagal secara eksplisit, bukan dialihkan ke CPU.

Saat ini hanya perkalian matriks padat yang dipercepat. Attention/softmax, RoPE, normalisasi, pencatatan KV-cache, serta bagian graf lain tetap di host. Seluruh graf OLMo 3 belum dijalankan di GPU.

Mode auto wajib memilih Vulkan jika GPU fisik kompatibel tersedia; CPU hanya fallback jika GPU tersebut tidak ada. Jika GPU terdeteksi tetapi inisialisasi, alokasi, atau operator Vulkan gagal, proses harus berhenti dengan error yang jelas. Jangan menggunakan inferensi CPU sebagai jalur default pada mesin yang memiliki GPU Vulkan kompatibel atau mengubah driver sistem sebagai efek samping. Tes hardware yang dilewati harus dilaporkan sebagai dilewati.

## 11. Menyajikan model melalui layanan SIFO

Layanan lokal dirakit di src/sifo/runtime/ollama_native_bridge.py. Jalankan dari lingkungan pengembangan:

~~~bash
sifo ollama-native-serve \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct \
  --host 127.0.0.1 \
  --port 11435 \
  --backend vulkan
~~~

Buka http://127.0.0.1:11435/ pada mesin yang sama. Browser chat dan subset HTTP kompatibel Ollama disajikan oleh proses SIFO. Protokol kompatibilitas bukan mesin inferensi; SIFO menggunakan eksekutor native sendiri dan tidak memulai atau mengubah daemon Ollama standar. Tidak semua endpoint/fitur Ollama didukung. Pertahankan bind localhost kecuali akses jarak jauh aman telah dirancang dan ditinjau.

## 12. Membangun orkestrasi SQLite-Git

Mesin orkestrasi berada di src/sifo/orchestration/engine.py, dengan basis data terpisah di:

~~~text
~/.local/share/sifo/orchestration.sqlite3
~~~

Data yang disimpan mencakup repositori terdaftar, permintaan run, identitas planner, JSON rencana tervalidasi, urutan/argumen/status tugas, kebutuhan persetujuan, hasil, kesalahan, dan peristiwa audit.

Tindakan hanya-baca: status, diff, log, branches, daftar tabel SQLite, inspeksi skema, satu SELECT/CTE yang dibatasi. Tindakan tulis: buat branch, stage jalur repositori tervalidasi, commit. Tindakan tulis memerlukan persetujuan eksplisit. Tidak ada shell arbitrer, force-push, hard reset, penghapusan branch, git clean, atau SQL tulis.

Contoh:

~~~bash
sifo orch repo add "$HOME/project/sifo-ai-model"
sifo orch repo inspect "$HOME/project/sifo-ai-model"

sifo orch plan \
  --repo "$HOME/project/sifo-ai-model" \
  --request "check repository status"

sifo orch run show RUN_ID
sifo orch run approve RUN_ID
~~~

Rencana disimpan sebelum eksekusi. Ganti RUN_ID dengan ID sebenarnya. Mode deterministik mendukung maksud sederhana tanpa AI. Jika opsi --model diberikan, adapter saat ini menggunakan endpoint kompatibel Ollama opsional untuk menghasilkan tindakan bertipe. Itu terpisah dari inferensi OLMo native. Jangan gunakan opsi tersebut jika ingin alur orkestrasi bebas Ollama sepenuhnya. Planner native SIFO penuh masih menjadi sasaran masa depan.

## 13. Menambahkan subsistem lampiran chat

Penyimpanan lampiran berada terpisah dari model store di src/sifo/storage/attachment_store.py. Database bawaan:

~~~text
~/.local/share/sifo/attachments.sqlite3
~~~

Subsistem ini memvalidasi nama file dan kategori media, mengalirkan byte asli ke chunk SQLite, menghitung SHA-256, menyimpan metadata per percakapan, mengekstrak teks lokal untuk format yang didukung, mempertahankan file asli, dan menyediakan pratinjau/penghapusan.

Ukuran chunk file asli 256 KiB. Batas jumlah saat ini: 8 file per permintaan unggah dan 12 file per percakapan. Tidak ada kuota byte aplikasi tetap per file, batch, atau percakapan; kapasitas praktis bergantung ruang disk.

Parser memiliki batas keselamatan terpisah: jendela input ekstraksi otomatis 64 MiB, batas teks hasil ekstraksi, dan batas ekspansi dokumen/entri arsip. File asli yang lebih besar tetap disimpan penuh tetapi tidak otomatis diekstrak ke konteks chat.

OLMo 3 tetap berfokus pada teks. Gambar/audio/video dapat dilampirkan dan dipratinjau, tetapi pemahaman mentah, OCR, transkripsi audio, dan analisis video bertimestamp belum diterapkan. Jangan menyamakan unggah dengan pemahaman multimodal.

~~~bash
pytest -q \
  tests/test_attachment_store.py \
  tests/test_ollama_native_bridge.py \
  tests/test_webchat_ui.py
~~~

## 14. Memahami paket model

Implementasi paket portabel berada di src/sifo/model_package.py. Paket .sifomodel berisi manifes, shard tensor SQLite, dan informasi integritas. Manifes mencatat identitas model, asal-usul upstream, arsitektur, inventaris tensor, aset, dan kebutuhan runtime.

~~~bash
sifo model-export-sifo \
  --db "$HOME/.local/share/sifo/models/olmo3-native.sqlite3" \
  --model-id olmo3-1b-stage4-instruct \
  --output ./olmo3-stage4.sifomodel

sifo model-import-sifo \
  --db "$HOME/.local/share/sifo/models/imported.sqlite3" \
  --package ./olmo3-stage4.sifomodel
~~~

Gunakan verifier/importer resmi paket, bukan menyalin baris database manual. Checksum mendeteksi korupsi, bukan identitas penerbit.

## 15. Menambahkan pencarian web dan media

Extra websearch menyediakan DDGS, yt-dlp, Deno, requests, dan py7zr. Pencarian adalah operasi jaringan terpisah, bukan eksekutor model native; hasil tidak dimasukkan diam-diam ke prompt.

Saat mengubah subsistem ini, validasi input dan URL penyedia, pisahkan data hasil dari prompt, tangani error/hasil kosong, hindari mencatat kredensial atau data kueri privat, uji paginasi/hasil rusak, dan jelaskan ketergantungan internet. Lihat [Pencarian Web dan Media](06-Pencarian-Web-dan-Media.md).

## 16. Membangun dan menguji installer

install.sh di root meneruskan proses ke packaging/install.sh. Installer:
1. Mewajibkan pengguna biasa, bukan root.
2. Memeriksa checkout dan Python 3.11+.
3. Memeriksa Python, curl, dan wget.
4. Membuat direktori data pengguna.
5. Membaca metadata GitHub Release.
6. Memeriksa inventaris bagian model dan ruang disk.
7. Membuat virtual environment privat.
8. Memasang extra yang diperlukan.
9. Mengunduh bagian rilis secara resumable.
10. Memeriksa ukuran dan SHA-256 tiap bagian.
11. Merakit SQLite melalui file sementara.
12. Menjalankan verifier integritas OLMo 3.
13. Memasang shortcut start/stop/status/log.
14. Menjalankan SIFO dan mencoba membuka browser lokal.

Jalur rilis normal mengunduh basis data SQLite siap pakai dari GitHub Releases; jalur ini tidak menjalankan importer Hugging Face.

~~~bash
./install.sh
~~~

Untuk memeriksa sintaks semua skrip shell:

~~~bash
find . -type f -name '*.sh' -not -path './.git/*' -print0 |
  while IFS= read -r -d '' script; do
    echo "Checking $script"
    bash -n "$script"
  done
~~~

Jangan menguji uninstall/purge pada direktori berisi data model pribadi. Uninstall standar mempertahankan database model dan lampiran; purge bersifat destruktif.

## 17. Menjalankan gerbang kualitas proyek

~~~bash
python -m pytest -q
python -m compileall -q src training
~~~

Pemeriksaan Ruff terarah yang digunakan CI saat ini:

~~~bash
python -m ruff check --select E4,E7,E9,F \
  src/sifo/runtime/ollama_native_bridge.py \
  src/sifo/storage/attachment_store.py \
  tests/test_attachment_store.py \
  tests/test_ollama_native_bridge.py \
  tests/test_web_search.py \
  tests/test_webchat_ui.py
~~~

Tes terfokus:

~~~bash
pytest -q tests/test_model_store.py
pytest -q tests/test_olmo3_importer.py tests/test_olmo3_checkpoint.py
pytest -q tests/test_olmo3_native.py tests/test_olmo3_graph.py
pytest -q tests/test_orchestration.py
pytest -q tests/test_attachment_store.py tests/test_ollama_native_bridge.py tests/test_webchat_ui.py
~~~

Untuk pembanding Transformers opsional:

~~~bash
python -m pip install -e '.[dev,reference,inference]'
python -m pytest -q tests/test_olmo3_reference_parity.py
~~~

Tes yang dilewati karena hardware atau dependensi opsional tidak tersedia bukan tes hardware yang berhasil. Workflow CI berada di .github/workflows/ci.yml; baca sebelum mengubah perintah tes atau mengklaim cakupan CI.

## 18. Urutan disiplin membangun subsistem baru

A. **Tulis kontrak:** definisikan input/output, status persisten, error, keselamatan, dan kompatibilitas; pisahkan fitur aktif dari usulan.

B. **Bangun penyimpanan kecil yang dapat diuji:** versioning skema, transaksi, integritas, batas input/output, pemulihan.

C. **Bangun importer/adapter:** kunci asal-usul, validasi konfigurasi dan inventaris, pertahankan shape/dtype/identitas, deteksi interupsi/korupsi.

D. **Bangun referensi:** mulai dengan jalur CPU/deterministik, uji operator, lalu operasi end-to-end pada checkpoint nyata.

E. **Tambah akselerasi:** setelah referensi benar, bandingkan keluaran, uji memori, tangani kehilangan perangkat/fallback, dokumentasikan operator yang dipercepat.

F. **Tambah layanan/UI:** endpoint sempit dan bertipe, validasi batas, pisahkan penyimpanan/runtime/presentasi, uji API sebelum UI.

G. **Tambah kontrol operasional:** status, log, error, integritas, pemulihan, uninstall aman; jangan membuat tindakan destruktif implisit.

H. **Perbarui dokumentasi dan CI:** tes regresi, seluruh suite, Wiki/referensi teknik, tinjau diff sebelum commit.

## 19. Menambahkan keluarga model lain

Jangan membuat graf OLMo 3 menerima konfigurasi transformer sembarang. Keluarga baru membutuhkan:
1. Pemeriksaan revisi upstream dan lisensi.
2. Validasi konfigurasi dan tokenizer/prosesor.
3. Pemetaan nama serta shape tensor khusus arsitektur.
4. Impor tensor/aset ke model store.
5. Asal-usul, versi adapter, inventaris, dan hash pada manifes berversi.
6. Checkpoint reader khusus bila dibutuhkan.
7. Graf referensi CPU dengan semantik attention, normalisasi, positional encoding, residual, cache, dan output yang tepat.
8. Tes pemetaan tensor dan tiap operator.
9. Perbandingan keluaran/logits dengan referensi tepercaya.
10. Backend Vulkan wajib setelah parity referensi CPU lulus.
11. Generasi/evaluasi tugas end-to-end.
12. Label hanya pada tingkat kompatibilitas yang terbukti.

Universal Model Factory menjelaskan rancangan manifes dan adapter netral arsitektur. Ini kontrak jangka panjang; referensi native yang didukung saat ini tetap OLMo 3 1B Stage 4 Instruct.

## 20. Aturan data, Git, keselamatan, dan pemecahan masalah

**Commit ke Git:** source Python, tes, CI, dokumentasi, deskriptor model/manifes nonrahasia, skema, dan kebijakan.

**Jangan masukkan ke Git:** database model/lampiran, checkpoint/bobot/shard, bagian unduhan, cache Hugging Face, virtualenv, log, file sementara, percakapan privat, token, kata sandi, kunci privat, atau rahasia.

Periksa perubahan sebelum staging:

~~~bash
git status --short
git diff --check
git diff
~~~

Stage hanya file yang dimaksud. Jangan memakai reset --hard, clean -fdx, atau penghapusan massal untuk menyelesaikan konflik biasa. Cadangkan pekerjaan lokal sebelum pindah atau rebase branch.

| Gejala | Pemeriksaan pertama |
|---|---|
| Paket tidak dapat diimpor | Aktifkan .venv, cek editable install, Python, dan keluaran pip |
| CLI tidak ditemukan | Pasang ulang paket editable, jalankan sifo --help |
| Native setup gagal mengunduh | Periksa internet, akses Hugging Face, revisi, izin cache, dan ruang disk |
| Importer menolak checkpoint | Periksa repo, revisi, config, tokenizer, shard, SHA256SUMS |
| ID model sudah ada | Gunakan database atau ID lain; setup menolak penggantian diam-diam |
| Verifikasi gagal | Pertahankan database/snapshot dan periksa laporan integritas |
| Generasi CPU gagal | Periksa ID, kelengkapan checkpoint, tokenizer, config, konteks |
| Vulkan gagal | Coba --backend cpu; periksa loader, driver, wgpu, adapter |
| Browser tidak terhubung | Periksa sifo-status, sifo-logs, host, port |
| Dokumen tidak diekstrak | Periksa parser, format, batas ekstraksi, PDF hasil scan |
| Pencarian kosong | Periksa jaringan, penyedia, rate limit, extra websearch |

## Urutan membaca yang disarankan

1. [Gambaran Umum Proyek](01-Gambaran-Umum-Proyek.md)
2. [Mengapa SIFO Berbeda](14-Mengapa-SIFO-Berbeda.md)
3. [Mulai Menggunakan SIFO](02-Mulai-Menggunakan-SIFO.md)
4. [Penyimpanan Model dan Paket](04-Penyimpanan-Model-dan-Paket.md)
5. [Inferensi dan Arsitektur](05-Inferensi-dan-Arsitektur.md)
6. [Orkestrasi SQLite-Git](15-Orkestrasi-SQLite-Git.md)
7. [Lampiran Chat dan Input Multimodal](16-Lampiran-Chat-dan-Input-Multimodal.md)
8. [Panduan Pengembang](09-Panduan-Pengembang.md)
9. [Indeks Referensi Rekayasa](13-Indeks-Referensi-Rekayasa.md)

Tujuan panduan ini adalah reproduktibilitas: pengembang harus dapat mulai dari checkout bersih, memahami lapisan utama, menjalankan jalur referensi, menguji perubahan, dan mengetahui batas implementasi saat ini dibanding pekerjaan masa depan.

**Pasangan bahasa:** sumber Inggris berada di wiki/17-Building-SIFO-from-Scratch.md. Perubahan perintah, parameter, status, batas, atau alur implementasi pada sumber harus diikuti pembaruan halaman Indonesia ini dalam perubahan yang sama.
