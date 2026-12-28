# Register Lisensi dan Pemberitahuan Pihak Ketiga

**Ditinjau:** 29 Desember 2026  
**Ref repository:** \`master\`  
**Sumber utama deklarasi paket:** \`pyproject.toml\`  
**Tujuan:** mencatat deklarasi lisensi proyek, dependensi Python langsung, provenance model, komponen sistem, dan pekerjaan lisensi yang belum selesai.

Ini adalah dokumentasi kepatuhan teknis, bukan nasihat hukum. Dokumen ini bukan pengganti file lisensi aktual, notice, perjanjian model, ketentuan dataset, atau Software Bill of Materials (SBOM) yang spesifik terhadap rilis.

## 1. Status ringkas

| Area | Catatan saat ini | Status rilis |
|---|---|---|
| Lisensi proyek SIFO | Metadata proyek menyatakan AGPL-3.0-or-later. | File teks lisensi belum ada |
| Pemberitahuan pihak ketiga | Tidak ditemukan NOTICE root atau paket lisensi pihak ketiga terpusat. | Belum lengkap untuk rilis |
| Dependensi Python | 27 kebutuhan paket/build langsung dideklarasikan di build-system dan extra opsional. | Hanya inventaris dependensi langsung |
| Pemaketan versi | Mayoritas requirement berupa rentang/batas minimum; tidak ada lockfile atau requirements lengkap yang dipatok. | Belum dapat direproduksi dari manifest sumber saja |
| Molmo3-4B | Model card upstream menyatakan Apache-2.0; ketentuan dataset dan penggunaan Ai2 juga berlaku. | Lisensi model teridentifikasi; peninjauan dataset/penggunaan masih terbuka di manifest SIFO |
| Checkpoint OLMo3 Stage 4 | Halaman model ArchSpace-Collection tidak menampilkan deklarasi lisensi; manifest SIFO menyetel license_verified=false. | Belum terverifikasi; jangan menjanjikan redistribusi/penggunaan komersial |
| Korpus seed LoRA | \`training/sqlite_git_orchestration.jsonl\` tidak memiliki pernyataan lisensi/provenance eksplisit. | Belum terverifikasi |
| Library sistem dan font | Disediakan distribusi Linux, vendor GPU, dan sistem pengguna. | Harus dicatat per image/perangkat target |

### Audit berkas repository

Pada tanggal tinjauan ini, root branch \`master\` tidak memiliki berkas \`LICENSE\`, \`LICENCE\`, \`COPYING\`, \`NOTICE\`, atau \`THIRD-PARTY-LICENSES\`. README dan \`pyproject.toml\` tetap menyatakan AGPL-3.0-or-later. Artinya, lisensi yang dimaksud proyek dinyatakan di metadata, tetapi repository belum memiliki teks lisensi root dan paket notice pihak ketiga yang lazim disertakan.

Jangan menggambarkan ketiadaan file lisensi sebagai domain publik atau “tidak ada hak cipta”. Ketiadaan berarti hak terkait belum didokumentasikan di lokasi repository yang diharapkan.

## 2. Kode dan dokumentasi milik proyek

### Lisensi proyek yang dideklarasikan

\`pyproject.toml\` berisi:

~~~toml
[project]
license = { text = "AGPL-3.0-or-later" }
~~~

Bagian License pada README menyatakan hal yang sama. Perlakukan AGPL-3.0-or-later sebagai maksud lisensi proyek untuk kode SIFO milik proyek, dengan tetap memperhatikan hak kontributor, provenance setiap file, dan pemberitahuan pihak ketiga yang kompatibel.

### Catatan praktis AGPL

AGPL-3.0-or-later adalah lisensi copyleft kuat. Lisensi ini memberi izin untuk menggunakan, mengubah, dan mendistribusikan perangkat lunak yang tercakup dengan syarat kepatuhannya. Area penting:

- Pertahankan pemberitahuan hak cipta dan lisensi serta sertakan teks lisensi lengkap.
- Saat mendistribusikan karya tercakup yang dimodifikasi atau digabungkan, sediakan kode sumber yang bersesuaian dan notice sesuai kondisi AGPL yang berlaku.
- Pasal 13 berlaku pada versi modifikasi yang mendukung interaksi jaringan jarak jauh dan mewajibkan penawaran kode sumber yang bersesuaian kepada pengguna yang berinteraksi dengan versi modifikasi tersebut melalui jaringan.
- Frasa “or later” memberi penerima pilihan menggunakan versi GNU Affero GPL yang lebih baru bila diterbitkan Free Software Foundation.
- AGPL tidak melisensikan bobot model independen, dataset, font, konten pengguna, media eksternal, merek dagang, atau paket sistem yang tidak terkait.

Teks resmi: [GNU AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html) · [SPDX AGPL-3.0-or-later](https://spdx.org/licenses/AGPL-3.0-or-later.html).

Halaman ini hanya merangkum konsekuensi operasional utama. Halaman ini tidak memutuskan apakah kombinasi tertentu antara SIFO, library eksternal, model, atau layanan membentuk karya turunan/gabungan menurut hukum yang berlaku.

### File lisensi dan notice proyek yang belum ada

Sebelum rilis, pemilik proyek sebaiknya:

1. Memastikan semua source dan kontribusi milik proyek dapat didistribusikan menurut AGPL-3.0-or-later.
2. Menambahkan teks lisensi AGPL resmi tanpa modifikasi pada root repository sebagai \`LICENSE\`.
3. Menambahkan atribusi hak cipta/penulis dan \`NOTICE\` atau paket third-party notices untuk komponen yang mewajibkan notice.
4. Menentukan lisensi kode, dokumentasi, skema, kebijakan, sample data, dan korpus pelatihan; jangan menganggap dataset yang berasal dari pihak lain otomatis mewarisi lisensi perangkat lunak.
5. Menyimpan lisensi model dalam manifest model dan metadata paket model, terpisah dari lisensi kode SIFO.

## 3. Inventaris paket Python langsung

Berikut 27 paket/requirement build yang disebut secara eksplisit dalam \`pyproject.toml\` saat ini. Identifier lisensi mencerminkan metadata atau file lisensi proyek upstream sebagaimana ditinjau pada tanggal audit. Versi dan artefak yang terpasang secara tepat tetap menjadi acuan; periksa ulang setiap paket hasil resolusi sebelum rilis.

| Paket | Kelompok yang dideklarasikan | Lisensi upstream |
|---|---|---|
| hatchling | build-system | MIT |
| safetensors | import, reference, molmo3-reference | Apache-2.0 |
| numpy | import, inference, vulkan, molmo3-reference | BSD-3-Clause; library numerik bundled dapat menambah lisensi |
| zstandard | import, inference, vulkan | BSD-3-Clause |
| tokenizers | import, inference, vulkan | Apache-2.0 |
| huggingface_hub | import | Apache-2.0 |
| jinja2 | inference | BSD-3-Clause |
| torch | reference, molmo3-reference, training | Gabungan: Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib (metadata PyPI pada lini rilis saat ini) |
| transformers | reference, molmo3-reference, training | Apache-2.0 |
| accelerate | reference, molmo3-reference, training | Apache-2.0 |
| torchvision | molmo3-reference | BSD-3-Clause |
| pillow | molmo3-reference | MIT-CMU |
| torchcodec | molmo3-video-reference | BSD-3-Clause |
| fastapi | server | MIT |
| uvicorn | server | BSD-3-Clause |
| wgpu | vulkan | BSD-2-Clause |
| ddgs | websearch | MIT |
| yt-dlp | websearch | Unlicense untuk artefak source/wheel PyPI |
| requests | websearch | Apache-2.0 |
| py7zr | websearch | LGPL-2.1-or-later |
| pypdf | attachments | BSD-3-Clause |
| openpyxl | attachments | MIT |
| python-pptx | attachments | MIT |
| fusepy | virtual-gguf | ISC |
| pytest | dev | MIT |
| ruff | dev | MIT |
| peft | training | Apache-2.0 |

### Profil instalasi saat ini

Installer paket memasang:

~~~bash
pip install "$ROOT[import,inference,vulkan,websearch,attachments]"
~~~

Karena itu, instalasi paket default secara langsung memilih kelompok \`import\`, \`inference\`, \`vulkan\`, \`websearch\`, dan \`attachments\`. Kelompok tambahan berikut bersifat opsional dan belum tentu ada pada instalasi pengguna biasa:

- \`reference\`
- \`molmo3-reference\`
- \`molmo3-video-reference\`
- \`server\`
- \`virtual-gguf\`
- \`dev\`
- \`training\`

Daftar \`[project].dependencies\` dasar kosong. Hatchling termasuk requirement build-system dan biasanya dipasang dalam lingkungan build terisolasi. Jangan samakan extra opsional yang dideklarasikan dengan dependensi yang pasti terpasang pada setiap salinan SIFO.

### Batas versi dan dependensi transitif

Kebanyakan dependensi menggunakan batas minimum seperti \`numpy>=1.26\`, bukan versi immutable yang lengkap. Repository tidak memiliki lockfile atau full requirements lock. Akibatnya:

- Instalasi berbeda dapat menyelesaikan versi yang berbeda.
- Dependensi transitif dapat berubah walaupun \`pyproject.toml\` tidak berubah.
- Lisensi yang diidentifikasi untuk suatu proyek hari ini dapat berbeda pada versi mendatang atau wheel khusus vendor.
- Tabel ini lengkap untuk deklarasi langsung, tetapi bukan SBOM transitif yang lengkap.

Proses rilis wajib menghasilkan laporan dari lingkungan build dan runtime yang sudah di-resolve secara persis.

### Komponen dan pengecualian khusus paket

**PyTorch.** PyPI menerbitkan ekspresi lisensi gabungan untuk distribusinya. Pertahankan seluruh file lisensi dan notice yang relevan dari wheel/build persis. Build PyTorch berkemampuan CUDA dan komponen NVIDIA eksternal harus diaudit terpisah.

**NumPy.** Lisensi utama proyek NumPy adalah BSD-3-Clause. Sebagian wheel dapat membundel library numerik serta kode kompatibilitas dengan lisensi lain, termasuk BSD-3-Clause, BSD-3-Clause-Attribution, 0BSD, MIT, CC0-1.0, dan (pada build tertentu) libgfortran di bawah GPL-3.0-with-GCC-exception. Periksa file lisensi wheel yang dipilih, jangan menganggap label BSD tingkat atas mencakup setiap komponen binary.

**Pillow.** Pillow menggunakan lisensi MIT-CMU. Pertahankan pemberitahuan hak cipta dan izin serta notice yang disertakan pada distribusi binary terkait.

**py7zr.** Ekspresi lisensi paket yang dipublikasikan adalah LGPL-2.1-or-later. Dokumentasi upstream juga mengidentifikasi pylzma, 7-Zip, dan LZMA SDK; pertahankan lisensi/provenance yang disertakan pada versi paket yang dipilih.

**yt-dlp.** Deklarasi SIFO memasang paket Python melalui extra \`websearch\`. Upstream menyatakan distribusi source dan wheel PyPI berisi kode Unlicense. Hal ini tidak boleh digeneralisasikan ke semua format rilis yt-dlp: executable standalone bundel PyInstaller dapat memuat GPL-3.0-or-later dan kode pihak ketiga tambahan; upstream menyediakan notice pihak ketiga terpisah untuk beberapa format.

**TorchCodec.** Lisensi upstream paket adalah BSD-3-Clause. Build berkemampuan CUDA atau library CUDA eksternal dapat menambah ketentuan NVIDIA. Extra video reference SIFO bersifat opsional; catat build dan stack codec persis bila disertakan.

## 4. Ringkasan lisensi dan kewajiban

Ringkasan ini sengaja singkat. Selalu ikuti teks resmi dan notice yang disertakan dengan paket yang tepat.

| Lisensi | Deskripsi | Pemeriksaan kepatuhan praktis |
|---|---|---|
| AGPL-3.0-or-later | Copyleft kuat untuk software yang tercakup, termasuk ketentuan source jaringan untuk versi modifikasi yang interaktif melalui jaringan. | Sediakan lisensi, pertahankan notice, patuhi kewajiban source untuk karya distribusi/modifikasi yang tercakup, dan tinjau pasal 13 saat mengoperasikan versi modifikasi melalui jaringan. |
| Apache-2.0 | Lisensi permisif dengan pemberian hak paten eksplisit dan beberapa syarat. | Sertakan lisensi dan NOTICE terkait; tandai file modifikasi; tinjau klausul penghentian hak paten; tidak memberi hak merek dagang. |
| MIT | Lisensi permisif. | Pertahankan pemberitahuan hak cipta dan izin pada salinan/bagian substansial; pertahankan disclaimer. |
| BSD-3-Clause | Lisensi BSD permisif tiga klausul. | Pertahankan notice/syarat/disclaimer; tidak boleh melakukan endorsement memakai nama kontributor tanpa izin. |
| BSD-2-Clause | Lisensi BSD permisif dua klausul. | Pertahankan pemberitahuan hak cipta, syarat, dan disclaimer. |
| ISC | Lisensi permisif singkat dengan efek mirip MIT. | Sertakan pemberitahuan hak cipta dan izin; pertahankan disclaimer. |
| LGPL-2.1-or-later | Copyleft lemah untuk library. | Pertahankan lisensi/notice; sediakan source untuk modifikasi yang tercakup LGPL dan patuhi ketentuan relink/rekayasa balik yang berlaku pada distribusi. |
| Unlicense | Dedikasi domain publik sejauh diakui, dengan izin fallback. | Pertahankan deklarasi/disclaimer; periksa notice pihak ketiga untuk format rilis non-PyPI. |
| MIT-CMU | Varian lisensi permisif Pillow. | Pertahankan pernyataan hak cipta/izin; patuhi pembatasan penggunaan nama pihak yang disebut dalam iklan/endorsement. |
| Lisensi gabungan PyTorch | Beberapa lisensi/exception mencakup satu distribusi. | Distribusikan setiap notice hak cipta/lisensi yang disertakan, bukan satu lisensi pilihan saja. |
| PSF-2.0 | Lisensi Python Software Foundation untuk distribusi interpreter Python. | Perlakukan terpisah dari SIFO dan paket pip. Periksa file copyright distribusi OS untuk komponen interpreter bundled. |

Teks resmi: [AGPL-3.0-or-later](https://www.gnu.org/licenses/agpl-3.0.html), [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0), [MIT](https://opensource.org/license/mit), [BSD-3-Clause](https://opensource.org/license/bsd-3-clause), [BSD-2-Clause](https://opensource.org/license/bsd-2-clause), [ISC](https://opensource.org/license/isc-license-txt), [LGPL-2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html), [Unlicense](https://unlicense.org/), [MIT-CMU](https://github.com/python-pillow/Pillow/blob/main/LICENSE), dan [Python Software Foundation License](https://docs.python.org/3/license.html).

## 5. Register model, lineage, dan dataset

### Molmo3-4B

Manifest SIFO mencatat model sebagai Apache-2.0 dan menyebut sumber \`allenai/Molmo3-4B\`. Model card resmi Ai2 menyatakan Apache-2.0 untuk model. Card tersebut juga menyebut model dilatih menggunakan dataset pihak ketiga yang tunduk pada penggunaan riset akademik dan nonkomersial saja. Card mengidentifikasi Qwen3-4B-Instruct-2507 dan Google SigLIP 2 so400m sebagai komponen inisialisasi model; kedua halaman model upstream menampilkan Apache-2.0.

Pemisahan yang wajib dipertahankan:

- Apache-2.0 berlaku pada model sebagaimana dinyatakan model card.
- Ai2 Responsible Use Guidelines dan ketentuan situs merupakan aturan penggunaan terpisah; Guidelines menyatakan bahwa pedoman mengatur tool/artefak Ai2 bersama terms situs dan privacy notice.
- Catatan ketentuan dataset pihak ketiga tidak digantikan oleh lisensi bobot model.
- Qwen3 dan SigLIP 2 tetap merupakan komponen lineage model yang harus diberi atribusi tersendiri.
- Manifest SIFO saat ini menyetel \`license_and_dataset_terms_reviewed=false\`, sehingga peninjauan lengkap masih terbuka.

Sumber: [model card Molmo3](https://huggingface.co/allenai/Molmo3-4B), [Ai2 Responsible Use Guidelines](https://allenai.org/responsible-use), [model card/lisensi Qwen3](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), [halaman model SigLIP 2](https://huggingface.co/google/siglip2-so400m-patch14-384).

### Checkpoint OLMo3-1B Stage 4 Instruct

Sumber persis yang digunakan SIFO adalah \`ArchSpace-Collection/OLMo3-1B-stage4-instruct\` pada revisi immutable \`927c7e727f830e647007195de7c3cdb6508b5d87\`. Halaman upstream saat ini menjelaskan checkpoint Stage 4 tetapi tidak memberikan field lisensi eksplisit pada model card yang terlihat. Manifest model SIFO menyetel \`license_verified=false\`.

Repository kode sumber [AllenAI OLMo](https://github.com/allenai/OLMo) yang terpisah memakai Apache-2.0, tetapi lisensi tersebut tidak otomatis menetapkan lisensi checkpoint fine-tuned pihak ketiga yang diterbitkan pada repository lain. Jangan menyatakan bobot Stage 4 Apache-2.0 tanpa bukti izin untuk revisi persis, tokenizer/aset, dan dataset pelatihannya.

### Korpus seed pelatihan

\`training/sqlite_git_orchestration.jsonl\` dijelaskan dalam \`training/README.md\` sebagai korpus instruksi seed. File JSONL maupun README-nya tidak menyatakan lisensi terpisah, atribusi penulis/sumber secara lengkap, atau manifest provenance dataset. Perlakukan sebagai **lisensinya belum terverifikasi** sampai asal-usul, kontributor, serta izin penggunaan/distribusinya didokumentasikan. Script training berlisensi AGPL tidak otomatis melisensikan contoh data pelatihannya.

## 6. Lisensi sistem operasi dan aset eksternal

Installer dan runtime juga berinteraksi dengan paket di luar metadata proyek Python. Contohnya Python, Git, curl, wget, CA certificates, compiler/build tools, fontconfig, Vulkan loader, Mesa atau driver GPU vendor, codec, serta library distribusi.

Proyek tidak mematok set paket distribusi Linux. Jangan menulis satu lisensi umum untuk “Debian” atau “Vulkan”. Catat nama/versi paket aktual dan periksa file copyright di image target. Pada sistem keluarga Debian:

~~~bash
less /usr/share/doc/python3.11/copyright
less /usr/share/doc/git/copyright
less /usr/share/doc/fontconfig/copyright
~~~

Python interpreter memiliki lisensi PSF sendiri; build Debian dapat menyertakan modul/library dengan lisensi terpisah. Git, curl, wget, OpenSSL/CA bundle, Mesa, NVIDIA driver, CUDA, codec, dan firmware memiliki notice distribusi/vendor sendiri.

Font sistem yang ditemukan melalui fontconfig tidak dibundel oleh SIFO. Lisensi setiap font mengatur embedding, modifikasi, dan redistribusinya. Halaman hasil pencarian, situs web, foto, musik, video, caption, serta media lain tunduk pada hak cipta dan ketentuan situs sumber. File unggahan pengguna tetap merupakan aset pengguna/pemegang hak; pengunggahan tidak memberikan hak redistribusi kepada SIFO.

\`skills/README.md\` secara eksplisit memperingatkan agar konten skill proprietary tidak disalin tanpa lisensi kompatibel. Pertahankan batasan tersebut ketika menambahkan materi plugin/skill.

## 7. Membuat laporan lingkungan yang terpasang

Gunakan interpreter Python yang benar-benar digunakan oleh setiap rilis. Contoh berikut memakai lingkungan tool terpisah agar \`pip-licenses\` tidak menjadi dependensi runtime SIFO:

~~~bash
python3 -m venv /tmp/sifo-license-audit
/tmp/sifo-license-audit/bin/pip install pip-licenses

/tmp/sifo-license-audit/bin/pip-licenses \\
  --python "$HOME/.local/share/sifo/venv/bin/python" \\
  --from=mixed --format=markdown --with-urls \\
  --output-file=THIRD-PARTY-PYTHON-LICENSES.md

/tmp/sifo-license-audit/bin/pip-licenses \\
  --python "$HOME/.local/share/sifo/venv/bin/python" \\
  --from=mixed --format=plain-vertical --with-license-file \\
  --with-notice-file \\
  --output-file=THIRD-PARTY-PYTHON-LICENSE-TEXTS.txt
~~~

Tool ini menangkap distribusi Python terpasang, bukan semua paket sistem operasi, dataset, font, media, atau kode pihak ketiga di binary eksternal lain. Periksa manual entri yang ditandai UNKNOWN. Jalankan audit untuk setiap profil rilis opsional yang benar-benar didistribusikan dan simpan laporan bersama artefak rilis.

## 8. Gerbang rilis

Sebelum menerbitkan source, binary, container, \`.sifomodel\`, atau produk komersial, pastikan semua hal berikut:

- [ ] Root \`LICENSE\` memuat teks resmi AGPL-3.0-or-later setelah hak kepemilikan/kontributor proyek diverifikasi.
- [ ] Third-party notices mencakup versi persis, baris hak cipta, teks lisensi, dan file NOTICE upstream.
- [ ] Inventaris dependensi Python spesifik rilis mencakup paket resolved dan transitif.
- [ ] Komponen OS, driver GPU, CUDA, codec, dan font yang dibundel memiliki catatan lisensi.
- [ ] Hak checkpoint OLMo3 Stage 4 dan provenance tokenizer/data didokumentasikan.
- [ ] Ketentuan dataset pihak ketiga Molmo3 dan pedoman penggunaan Ai2 diperiksa untuk use case target.
- [ ] Korpus seed LoRA memiliki lisensi deklaratif dan provenance yang dapat dilacak.
- [ ] Lisensi model tetap terpisah dari lisensi software SIFO pada manifest dan notice rilis.
- [ ] Revisi model immutable, URL sumber, checksum, dan bukti audit disimpan.

## 9. Catatan sumber utama

- [pyproject.toml SIFO](../../pyproject.toml)
- [Deklarasi lisensi di README SIFO](../../README.id.md)
- [Manifest SIFO OLMo3 Stage 4](../../models/olmo3-1b-stage4-instruct.json)
- [Manifest SIFO Molmo3-4B](../../models/molmo3-4b.json)
- [Halaman model ArchSpace OLMo3-1B Stage 4](https://huggingface.co/ArchSpace-Collection/OLMo3-1B-stage4-instruct)
- [Model card Ai2 Molmo3-4B](https://huggingface.co/allenai/Molmo3-4B)
- [Ai2 Responsible Use Guidelines](https://allenai.org/responsible-use)
- [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
- [Google SigLIP 2](https://huggingface.co/google/siglip2-so400m-patch14-384)
- [Daftar Lisensi SPDX](https://spdx.org/licenses/)

Register ini mencatat metadata dan sumber upstream yang diperiksa pada 29 Desember 2026. Audit ulang sebelum setiap rilis karena model card, versi paket, wheel, binary bundel, dan perjanjian dataset dapat berubah.
