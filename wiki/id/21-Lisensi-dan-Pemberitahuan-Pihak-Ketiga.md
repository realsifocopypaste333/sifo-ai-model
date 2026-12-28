# Lisensi dan Pemberitahuan Pihak Ketiga

**Tanggal audit:** 29 Desember 2026  
**Cakupan:** pohon repository \`master\` saat ini, metadata paket di \`pyproject.toml\`, manifest model di \`models/\`, serta catatan lisensi/model card upstream yang ditautkan di bawah.

Ini adalah inventaris repository dan panduan rekayasa, bukan nasihat hukum. Ringkasan lisensi tidak menggantikan pembacaan teks lisensi lengkap dan pemberitahuan yang disertakan pada versi yang benar-benar digunakan.

## 1. Empat lapisan lisensi yang berbeda

Jangan memperlakukan semua berkas dan artefak yang diunduh seolah memakai satu lisensi.

1. **Kode sumber dan dokumentasi SIFO.** Metadata proyek dan README menyatakan AGPL-3.0-or-later untuk proyek SIFO.
2. **Dependensi Python dan sistem.** Setiap dependensi mempertahankan lisensinya sendiri, termasuk extra opsional dan dependensi transitif.
3. **Bobot model, tokenizer, prosesor, dan data pelatihan.** Lisensi model terpisah dari lisensi kode SIFO. Ketentuan dataset dan kebijakan penggunaan dapat menambah pembatasan.
4. **Konten eksternal dan aset pengguna.** Hasil pencarian, situs web, gambar, video/audio, berkas unggahan, font, dan paket sistem operasi tetap memiliki hak serta ketentuannya sendiri.

Lisensi SIFO tidak melisensikan ulang model pihak ketiga, dataset, merek dagang, media, dependensi, atau unggahan pengguna hanya karena SIFO dapat memuat atau menampilkannya.

## 2. Status lisensi repository saat ini

| Item | Kondisi di repository | Status |
|---|---|---|
| Deklarasi lisensi proyek | \`pyproject.toml\` menyatakan \`AGPL-3.0-or-later\`; README mengulang deklarasi ini. | Dideklarasikan |
| Teks lisensi root | Tidak ada berkas root \`LICENSE\`, \`LICENCE\`, atau \`COPYING\` pada pohon \`master\` saat ini. | Belum ada |
| Pemberitahuan pihak ketiga | Tidak ada \`NOTICE\`, \`THIRD-PARTY-LICENSES\`, atau paket pemberitahuan setara di root. | Belum ada |
| Lock dependensi | Tidak ada lockfile Python atau berkas requirements yang dipatok; \`pyproject.toml\` terutama menyatakan batas versi minimum. | Tidak dipatok |
| Catatan lisensi model | Dua manifest model memiliki status verifikasi berbeda. | Campuran |
| Lisensi korpus pelatihan | \`training/sqlite_git_orchestration.jsonl\` tidak memiliki deklarasi lisensi/provenance eksplisit pada file korpus atau README-nya. | Belum terverifikasi |

**Masalah penting sebelum rilis:** repository menyatakan AGPL-3.0-or-later tetapi belum menyertakan teks lisensi root yang sesuai. Deklarasi metadata tidak boleh dianggap sebagai paket pemberitahuan distribusi yang lengkap. Sebelum mendistribusikan source archive atau binary, maintainer perlu memverifikasi hak kontributor dan menambahkan teks resmi AGPL-3.0-or-later tanpa modifikasi sebagai berkas root \`LICENSE\`, beserta pemberitahuan dependensi yang diwajibkan. Halaman dokumentasi ini tidak dengan sendirinya memberikan atau mengubah lisensi.

## 3. Lisensi proyek SIFO: AGPL-3.0-or-later

Lisensi yang dideklarasikan adalah GNU Affero General Public License versi 3 atau (sesuai pilihan penerima lisensi) versi lebih baru.

Secara umum, AGPL adalah lisensi copyleft kuat. Untuk kode SIFO yang tercakup dan karya turunannya:

- Pengguna boleh menjalankan, mempelajari, memodifikasi, dan mendistribusikan ulang perangkat lunak yang tercakup sesuai syarat lisensi.
- Distribusi karya tercakup yang dimodifikasi atau digabungkan memicu kewajiban kode sumber dan pemberitahuan lisensi. Kewajiban persis bergantung pada apa yang digabungkan dan cara distribusinya.
- Pasal 13 mengatur penawaran kode sumber untuk versi modifikasi yang mendukung interaksi jarak jauh melalui jaringan: pengguna yang berinteraksi dengan versi modifikasi itu melalui jaringan harus ditawari akses ke kode sumber yang bersesuaian menurut ketentuan AGPL.
- Pemberitahuan hak cipta dan lisensi harus dipertahankan; teks lengkap memuat ketentuan, penyangkalan garansi, serta batas tanggung jawab.
- AGPL tidak memberikan hak atas model, dataset, merek dagang, media, atau materi pihak ketiga hanya karena SIFO dapat memuat atau menampilkannya.

Baca teks lengkap: [GNU AGPL-3.0-or-later](https://www.gnu.org/licenses/agpl-3.0.html) · [ID SPDX](https://spdx.org/licenses/AGPL-3.0-or-later.html).

Deklarasi lisensi proyek bukan bukti bahwa setiap file repository telah diaudit secara independen untuk kepemilikan atau kompatibilitas lisensi kontribusi. Setiap kontribusi sebaiknya mencantumkan penulis, asal, dan kompatibilitas lisensinya.

## 4. Lisensi model dan garis keturunan model

Bobot model mempunyai ketentuan sendiri. Jangan menyimpulkan lisensi checkpoint dari lisensi runtime, arsitektur model, atau repository upstream yang berbeda.

| Model/artefak | Bukti lisensi | Status dan catatan SIFO |
|---|---|---|
| Checkpoint Molmo3-4B | [Model card Ai2 di Hugging Face](https://huggingface.co/allenai/Molmo3-4B) resmi menyatakan Apache-2.0 untuk model. | Manifest SIFO mencatat Apache-2.0, tetapi juga mencatat \`license_and_dataset_terms_reviewed: false\`. Peninjauan dataset belum selesai. |
| Ketentuan penggunaan Molmo3-4B | Model card menunjuk ke [Ai2 Responsible Use Guidelines](https://allenai.org/responsible-use). Card juga menyebut model dilatih menggunakan dataset pihak ketiga yang tunduk pada penggunaan riset akademik dan nonkomersial saja. | Pedoman penggunaan dan ketentuan dataset terpisah dari lisensi model Apache-2.0. Periksa ketentuan setiap dataset/sumber sebelum penggunaan komersial, redistribusi, atau pembuatan produk berbasis checkpoint ini. |
| Garis keturunan Qwen3-4B-Instruct-2507 | [Repository model Qwen](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) menerbitkan Apache-2.0. | Tercatat sebagai inisialisasi/komponen dasar Molmo3-4B. Ini tidak menggantikan pemeriksaan model card Molmo3 maupun dataset. |
| Garis keturunan SigLIP 2 so400m patch14-384 | [Repository model Google SigLIP 2](https://huggingface.co/google/siglip2-so400m-patch14-384) menerbitkan Apache-2.0. | Tercatat sebagai inisialisasi vision encoder Molmo3. Simpan provenance-nya secara terpisah. |
| Checkpoint OLMo3-1B Stage 4 Instruct | SIFO mematok \`ArchSpace-Collection/OLMo3-1B-stage4-instruct\` pada revisi \`927c7e727f830e647007195de7c3cdb6508b5d87\`. Halaman model saat ini tidak menampilkan field lisensi eksplisit untuk checkpoint persis tersebut. | Manifest SIFO dengan benar mencatat \`license_verified: false\`. Perlakukan checkpoint sebagai **lisensinya belum terverifikasi** sampai pengunggah mengonfirmasi hak atas bobot fine-tuned, tokenizer/aset, dan data pelatihan persisnya. Jangan menganggapnya Apache-2.0 hanya karena repository kode sumber AllenAI OLMo yang terpisah berlisensi Apache-2.0. |
| Kode sumber resmi OLMo | Repository [AllenAI OLMo](https://github.com/allenai/OLMo) yang terpisah memakai Apache-2.0. | Ini merupakan bukti untuk repository kode sumber tersebut, bukan bukti otomatis atas lisensi checkpoint ArchSpace Stage 4 yang diterbitkan secara terpisah. |
| Manifest model SIFO | \`models/molmo3-4b.json\` dan \`models/olmo3-1b-stage4-instruct.json\` merupakan file metadata buatan SIFO. | Manifest menjelaskan provenance dan verifikasi; manifest bukan pemberian lisensi untuk bobot yang dirujuk. |

### Molmo3: Apache-2.0 bukan keseluruhan peninjauan penggunaan

Apache-2.0 merupakan lisensi permisif dengan pemberian hak cipta dan paten, kewajiban mempertahankan pemberitahuan, serta tanpa pemberian hak merek dagang. Namun, card Molmo3 tetap menyebut panduan penggunaan Ai2 dan syarat dataset pihak ketiga. Pisahkan tiap lapisan:

- Lisensi bobot model: Apache-2.0 menurut model card Ai2.
- Panduan penggunaan bertanggung jawab: Ai2 Responsible Use Guidelines dan ketentuan situs web yang berlaku.
- Ketentuan data pelatihan: dataset pihak ketiga dapat dibatasi untuk riset akademik/nonkomersial.
- Garis keturunan model dasar: Qwen3 dan SigLIP 2 memiliki provenance Apache-2.0 masing-masing.

Pedoman Ai2 menyatakan bahwa pedoman tersebut mengatur penggunaan tool dan artefak Ai2 bersama ketentuan situs web serta pemberitahuan privasi Ai2. Lihat [pedoman](https://allenai.org/responsible-use) dan [model card Molmo3](https://huggingface.co/allenai/Molmo3-4B).

### OLMo3 Stage 4: jangan mengisi kekosongan lisensi dengan asumsi

Checkpoint persis yang saat ini dipatok SIFO diterbitkan oleh ArchSpace-Collection, bukan repository kode sumber AllenAI. Halaman model saat ini menjelaskan checkpoint dan arsitekturnya, tetapi tidak menampilkan deklarasi lisensi. Manifest SIFO sendiri menandai verifikasi lisensi sebagai false. Sampai hak atas checkpoint tersebut dikonfirmasi, jangan menjanjikan penggunaan komersial, redistribusi, atau pelisensian ulang atas checkpoint tersebut.

Bukti lanjutan yang dibutuhkan: file lisensi atau deklarasi tertulis eksplisit dari penerbit checkpoint; revisi sumber dan provenance bobot; ketentuan tokenizer/konfigurasi/template; serta ketentuan sumber/dataset pelatihan yang relevan.

## 5. Dependensi Python langsung yang dideklarasikan SIFO

Tabel ini mencakup paket yang disebut secara eksplisit dalam \`pyproject.toml\`, bukan semua paket transitif yang akan ditarik pip. Kolom lisensi mencerminkan metadata lisensi atau file lisensi yang diterbitkan proyek upstream. Validasi versi yang benar-benar terpasang pada setiap audit rilis karena repository ini tidak mengunci versi dependensi.

| Paket | Extra/fungsi yang dideklarasikan | Lisensi upstream |
|---|---|---|
| [hatchling](https://pypi.org/project/hatchling/) | Backend build | MIT |
| [safetensors](https://pypi.org/project/safetensors/) | Impor, reference, file model Molmo3 | Apache-2.0 |
| [numpy](https://pypi.org/project/numpy/) | Impor, inferensi, Vulkan, reference model | BSD-3-Clause; wheel dapat menyertakan library numerik dengan lisensi terpisah |
| [zstandard](https://pypi.org/project/zstandard/) | Kompresi impor, inferensi, Vulkan | BSD-3-Clause |
| [tokenizers](https://pypi.org/project/tokenizers/) | Tokenizer impor, inferensi, Vulkan | Apache-2.0 |
| [huggingface-hub](https://pypi.org/project/huggingface-hub/) | Tool impor/unduh model | Apache-2.0 |
| [Jinja2](https://pypi.org/project/Jinja2/) | Template inferensi | BSD-3-Clause |
| [torch](https://pypi.org/project/torch/) | Reference, Molmo3 reference, training | Ekspresi gabungan yang dilaporkan PyPI: Apache-2.0, Apache-2.0 WITH LLVM-exception, BSD-2-Clause, BSD-3-Clause, BSL-1.0, ISC, MIT, dan Zlib |
| [transformers](https://pypi.org/project/transformers/) | Reference, Molmo3 reference, training | Apache-2.0 |
| [accelerate](https://pypi.org/project/accelerate/) | Reference, Molmo3 reference, training | Apache-2.0 |
| [torchvision](https://pypi.org/project/torchvision/) | Molmo3 reference / dukungan visi | BSD-3-Clause |
| [Pillow](https://pypi.org/project/Pillow/) | Molmo3 reference / pemrosesan gambar | MIT-CMU |
| [torchcodec](https://pypi.org/project/torchcodec/) | Molmo3 video reference opsional | BSD-3-Clause |
| [fastapi](https://pypi.org/project/fastapi/) | Extra server opsional | MIT |
| [uvicorn](https://pypi.org/project/uvicorn/) | Extra server opsional | BSD-3-Clause |
| [wgpu](https://pypi.org/project/wgpu/) | Komputasi Vulkan/WebGPU | BSD-2-Clause |
| [ddgs](https://pypi.org/project/ddgs/) | Pencarian web | MIT |
| [yt-dlp](https://pypi.org/project/yt-dlp/) | Pencarian dan ekstraksi video/media | Unlicense untuk distribusi Python source/wheel; executable standalone yang dibundel dapat memiliki lisensi lain |
| [requests](https://pypi.org/project/requests/) | Klien HTTP pencarian web | Apache-2.0 |
| [py7zr](https://pypi.org/project/py7zr/) | Ekstraksi arsip | LGPL-2.1-or-later; lihat pemberitahuan komponen pihak ketiga upstream |
| [pypdf](https://pypi.org/project/pypdf/) | Dukungan lampiran/PDF | BSD-3-Clause |
| [openpyxl](https://pypi.org/project/openpyxl/) | Dukungan lampiran XLSX | MIT |
| [python-pptx](https://pypi.org/project/python-pptx/) | Dukungan lampiran PPTX | MIT |
| [fusepy](https://pypi.org/project/fusepy/) | Extra virtual-GGUF/FUSE opsional | ISC |
| [pytest](https://pypi.org/project/pytest/) | Extra pengembangan/pengujian | MIT |
| [ruff](https://pypi.org/project/ruff/) | Extra lint/pengembangan | MIT |
| [peft](https://pypi.org/project/peft/) | Extra training LoRA opsional | Apache-2.0 |

### Cakupan dependensi perlu diperhatikan

- \`[project].dependencies\` kosong. Sebagian besar paket Python merupakan extra opsional.
- Installer paket saat ini memasang extra \`import\`, \`inference\`, \`vulkan\`, \`websearch\`, dan \`attachments\`.
- \`reference\`, \`molmo3-reference\`, \`molmo3-video-reference\`, \`server\`, \`virtual-gguf\`, \`dev\`, dan \`training\` adalah kelompok opsional; semuanya tidak dipasang di setiap lingkungan pengguna.
- \`hatchling\` adalah kebutuhan build-system dan biasanya digunakan dalam lingkungan build terisolasi.
- String versi pada \`pyproject.toml\` kebanyakan adalah batas minimum, bukan lock yang dapat direproduksi. Nama paket pada tabel tidak membuktikan semua extra tersedia pada instalasi tertentu.

### Pemberitahuan paket yang perlu dipertahankan

- **PyTorch:** distribusinya memuat komponen dengan lebih dari satu lisensi. Pertahankan pemberitahuan dari wheel/build persis yang digunakan; label tunggal “BSD” tidak cukup.
- **NumPy:** proyek utamanya BSD-3-Clause, tetapi wheel dapat menyertakan OpenBLAS, libgfortran, dan komponen vendor lain dengan pemberitahuan serta ekspresi lisensi masing-masing.
- **Pillow:** upstream menyebut lisensinya MIT-CMU. Pertahankan pemberitahuan hak cipta dan izin.
- **py7zr:** lisensi yang dipublikasikan adalah LGPL-2.1-or-later; distribusinya juga mengidentifikasi komponen upstream seperti pylzma, 7-Zip, dan LZMA SDK. Simpan file notice paket.
- **yt-dlp:** distribusi Python source/wheel di PyPI adalah Unlicense. Upstream mendokumentasikan lisensi tambahan pada format rilis lain; khususnya, executable standalone bundel PyInstaller dapat menggunakan GPL-3.0-or-later serta memuat kode pihak ketiga lain. Dependensi SIFO yang dideklarasikan adalah paket Python, bukan janji bahwa semua format rilis yt-dlp memiliki set lisensi yang sama.
- **TorchCodec:** lisensi upstream BSD-3-Clause; build yang mengaktifkan CUDA dapat menambahkan ketentuan NVIDIA CUDA yang perlu diaudit terpisah.

## 6. Keluarga lisensi dan kewajiban praktis

Bagian ini merupakan panduan operasional singkat. Jika ringkasan bertentangan dengan teks resmi, teks resmi yang berlaku.

| Lisensi | Karakter umum | Hal utama sebelum redistribusi |
|---|---|---|
| AGPL-3.0-or-later | Copyleft kuat | Pertahankan pemberitahuan/lisensi; sediakan source pada kondisi distribusi yang tercakup; pasal 13 membahas versi modifikasi yang berinteraksi melalui jaringan. |
| Apache-2.0 | Permisif, dengan pemberian hak paten eksplisit | Sertakan lisensi dan NOTICE yang berlaku; tandai file yang dimodifikasi; patuhi ketentuan penghentian hak paten; tidak memberi hak merek dagang. |
| MIT | Permisif | Pertahankan pemberitahuan hak cipta dan izin pada salinan/bagian substansial; pertahankan penyangkalan garansi. |
| BSD-3-Clause | Permisif | Pertahankan hak cipta, syarat, dan penyangkalan; jangan memakai nama kontributor/pemegang hak cipta untuk endorsement tanpa izin. |
| BSD-2-Clause | Permisif | Pertahankan hak cipta, syarat, dan penyangkalan. |
| ISC | Permisif | Sertakan pemberitahuan hak cipta dan izin; pertahankan penyangkalan. |
| LGPL-2.1-or-later | Copyleft lemah untuk library | Pertahankan pemberitahuan dan lisensi; patuhi kewajiban source/relink untuk modifikasi dan distribusi library; jangan menghilangkan hak pengguna menurut LGPL. |
| Unlicense | Dedikasi domain publik sejauh diakui hukum, dengan izin fallback | Pertahankan deklarasi/penyangkalan yang disertakan; tetap hormati kode/konten pihak ketiga pada format rilis lain. |
| MIT-CMU | Permisif | Pertahankan hak cipta dan pemberitahuan izin; jangan menggunakan pihak yang disebut untuk iklan/endorsement tanpa izin. |
| Lisensi gabungan PyTorch | Beberapa lisensi permisif dan exception | Pertahankan seluruh notice dari wheel/build persis dan komponen yang disertakan. |
| PSF-2.0 (interpreter Python) | Lisensi Python Software Foundation | Berlaku pada distribusi interpreter Python, bukan pada kode SIFO atau paket pip yang terpasang. Periksa file copyright paket OS untuk komponen bundled. |

Teks resmi: [AGPL-3.0-or-later](https://www.gnu.org/licenses/agpl-3.0.html) · [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) · [MIT](https://opensource.org/license/mit) · [BSD-3-Clause](https://opensource.org/license/bsd-3-clause) · [BSD-2-Clause](https://opensource.org/license/bsd-2-clause) · [ISC](https://opensource.org/license/isc-license-txt) · [LGPL-2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html) · [Unlicense](https://unlicense.org/) · [MIT-CMU](https://github.com/python-pillow/Pillow/blob/main/LICENSE) · [Lisensi PSF](https://docs.python.org/3/license.html).

## 7. Paket sistem, font, dan konten eksternal

Installer dan runtime dapat bergantung pada perangkat lunak di luar \`pyproject.toml\`, termasuk Git, Python, curl, wget, CA certificates, compiler/build tools, fontconfig, Vulkan loader/driver, serta library GPU dari distribusi. Komponen tersebut disediakan atau dipasang oleh sistem operasi; lisensinya tidak diubah oleh SIFO. Versi dan lisensi pastinya bergantung pada distribusi Linux dan vendor GPU.

Pada sistem berbasis Debian, periksa file copyright setiap paket yang terpasang, misalnya:

~~~bash
less /usr/share/doc/python3.11/copyright
less /usr/share/doc/git/copyright
less /usr/share/doc/fontconfig/copyright
~~~

Periksa hanya path paket yang benar-benar terpasang. Driver Vulkan (Mesa atau vendor), komponen CUDA, codec, dan firmware perangkat keras dapat memiliki lisensi terpisah.

Batas aset lainnya:

- **Font sistem:** SIFO menemukan font melalui fontconfig; SIFO tidak membundel file font. Setiap font tetap memiliki lisensi serta izin embedding/redistribusi sendiri.
- **Pencarian web/media:** lisensi kode SIFO tidak memberikan hak atas halaman hasil pencarian, foto, video, musik, caption, atau media yang diunduh. Ikuti ketentuan situs sumber, hak cipta, dan syarat API.
- **Unggahan dan prompt pengguna:** hak tetap pada pengguna; mengunggah file tidak memindahkan hak cipta kepada SIFO atau memberi SIFO izin untuk mendistribusikannya ulang.
- **Skill/plugin eksternal:** jangan menyalin konten skill proprietary atau pihak ketiga ke \`skills/\` kecuali lisensinya mengizinkan. README Skills di repository sudah memperingatkan tentang konten proprietary yang tidak kompatibel.

## 8. Audit lisensi yang dapat diulang untuk lingkungan terpasang

Karena versi dependensi Python tidak dikunci, hasilkan laporan lisensi dari lingkungan persis yang akan dipakai untuk rilis. Jangan hanya mengandalkan daftar tingkat-sumber pada halaman ini.

Contoh menggunakan lingkungan tool audit terisolasi agar utilitas audit tidak menjadi dependensi runtime SIFO:

~~~bash
python3 -m venv /tmp/sifo-license-audit
/tmp/sifo-license-audit/bin/pip install pip-licenses

/tmp/sifo-license-audit/bin/pip-licenses \\
  --python "$HOME/.local/share/sifo/venv/bin/python" \\
  --from=mixed --format=markdown --with-urls \\
  --output-file=THIRD-PARTY-PYTHON-LICENSES.md

/tmp/sifo-license-audit/bin/pip-licenses \\
  --python "$HOME/.local/share/sifo/venv/bin/python" \\
  --from=mixed --format=plain-vertical \\
  --with-license-file --with-notice-file \\
  --output-file=THIRD-PARTY-PYTHON-LICENSE-TEXTS.txt
~~~

Tool ini melaporkan distribusi Python yang terpasang, bukan setiap library sistem, dataset model, font, aset website, atau lisensi di binary eksternal. Periksa manual setiap paket yang dilaporkan sebagai UNKNOWN. Simpan laporan bersama artefak rilis dan bandingkan setelah setiap pembaruan dependensi.

## 9. Checklist rilis

Sebelum menerbitkan source archive, binary, container, paket model, atau produk komersial SIFO:

- [ ] Tambahkan teks resmi AGPL-3.0-or-later ke root \`LICENSE\` setelah memastikan dasar kepemilikan/hak kontributor proyek.
- [ ] Buat paket third-party notices yang berisi versi paket persis, teks lisensi, pemberitahuan hak cipta, dan file NOTICE yang berlaku.
- [ ] Hasilkan laporan dari lingkungan dependensi yang benar-benar di-resolve, termasuk extra opsional yang ikut dikirim.
- [ ] Catat dependensi OS, driver GPU, CUDA, codec, dan font apabila dibundel atau didistribusikan ulang.
- [ ] Selesaikan verifikasi lisensi checkpoint OLMo3 Stage 4 dan provenance tokenizer/datanya sebelum redistribusi atau janji penggunaan komersial.
- [ ] Tinjau syarat dataset pihak ketiga Molmo3 dan Ai2 Responsible Use Guidelines untuk use case yang dimaksud.
- [ ] Tetapkan lisensi dan provenance \`training/sqlite_git_orchestration.jsonl\` sebelum mendistribusikan atau menggunakannya dalam rilis training.
- [ ] Pisahkan lisensi model dari lisensi perangkat lunak SIFO pada setiap manifest \`.sifomodel\` dan pemberitahuan rilis.
- [ ] Simpan tautan sumber, revisi immutable, checksum, dan bukti untuk setiap model serta komponen pihak ketiga.

## 10. Sumber audit

- Metadata deklarasi SIFO: [\`pyproject.toml\`](../../pyproject.toml) dan [bagian Lisensi README](../../README.id.md).
- Manifest model SIFO: [OLMo3 Stage 4](../../models/olmo3-1b-stage4-instruct.json) dan [Molmo3-4B](../../models/molmo3-4b.json).
- Checkpoint upstream OLMo3: [halaman model ArchSpace-Collection](https://huggingface.co/ArchSpace-Collection/OLMo3-1B-stage4-instruct).
- Molmo3 dan ketentuannya: [model card Ai2 Molmo3-4B](https://huggingface.co/allenai/Molmo3-4B) dan [Ai2 Responsible Use Guidelines](https://allenai.org/responsible-use).
- Garis keturunan model dasar: [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) dan [SigLIP 2](https://huggingface.co/google/siglip2-so400m-patch14-384).
- Deklarasi dependensi: [\`pyproject.toml\`](../../pyproject.toml). Tautan lisensi paket ada di bagian 5.

Audit ini mencerminkan metadata dan sumber upstream yang ditinjau pada 29 Desember 2026. Periksa ulang sebelum setiap rilis; model card upstream, versi dependensi, binary bundled, atau perjanjian dataset dapat berubah.
