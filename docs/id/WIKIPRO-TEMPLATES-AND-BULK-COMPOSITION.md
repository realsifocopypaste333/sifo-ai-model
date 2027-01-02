# Templat WikiPro dan komposisi massal

Panduan ini mendokumentasikan formatter yang diimplementasikan di `src/sifo/formatting/wikipro.py`, audit struktur native bridge, dan rendering Web Chat. Ketiganya merupakan lapisan terpisah: formatter menyusun Markdown dari field yang diberikan pemanggil, bridge memeriksa struktur, dan browser merender heading/navigasi. Tidak satu pun membuktikan kebenaran fakta atau dukungan sitasi.

## Template yang tersedia

`get_template(intent, language="en")` mengembalikan key dan label bagian kanonis. Formatter deterministik saat ini memiliki dua bentuk:
- `intent="person"`: empat bagian biografi — background, career, contributions, legacy.
- Intent lainnya: tiga bagian umum — overview, background, details.

Bahasa menjadi Indonesia jika `language` diawali `id`; selain itu bahasa Inggris. Belum ada katalog bagian deterministik yang unik untuk setiap intent jawaban. Prompt answer-orchestration native dapat menambahkan instruksi khusus keluarga jawaban; hal itu terpisah dari API formatter ini.

## Merender satu artikel

```python
from sifo.formatting.wikipro import render_article

markdown = render_article(
    title="Contoh topik",
    lead="Kalimat identifikasi pertama. Kalimat identifikasi kedua.",
    facts={"Kategori": "Contoh", "Status": "Terverifikasi sebagian"},
    sections={
        "overview": "Gambaran umum berdasarkan bahan yang tersedia.",
        "background": "Konteks yang didukung bahan.",
        "details": "Rincian dan analisis yang didukung bahan.",
    },
    sources=[{"title": "Dokumentasi", "url": "https://example.org/docs"}],
    limitations="Data yang tidak tersedia tidak disimpulkan.",
    intent="factual",
    language="id",
)
```

Hasilnya berisi satu H1, lead dua atau tiga kalimat, tabel fakta dua kolom, `<nav align="right">` rata kanan dengan TOC dua kolom, H2 template, dan H2 akhir sumber/batasan. TOC memuat setiap bagian template dan heading sumber/batasan terakhir. Biografi memiliki empat bagian template; intent lain memiliki tiga. Isi bagian yang kosong mendapat kalimat bahwa informasi belum tersedia. Mapping fakta kosong mendapat baris placeholder status. Lead kurang dari dua kalimat akan dilengkapi; lead lebih dari tiga kalimat dipangkas menjadi tiga kalimat pertama.

Tautan sumber hanya disertakan untuk mapping dengan judul tidak kosong dan URL yang diawali `http://` atau `https://`. Ini hanya pemeriksaan sintaks—bukan pengambilan jaringan, validasi sumber, pemeriksaan dukungan sitasi, atau fact-check. Formatter menggunakan field dari pemanggil dan tidak mengambil atau mengarang bukti.

## ID heading dan anchor

Helper publik `heading_slug(value)` digunakan bersama oleh formatter dan native bridge. Helper ini menerapkan normalisasi Unicode NFKC, konversi huruf kecil (sesuai JavaScript `toLowerCase()`, bukan Unicode case-folding), mempertahankan huruf/angka Unicode serta underscore, spasi dan tanda hubung, menghapus karakter lain, memangkas hasil, lalu mengubah rangkaian whitespace menjadi tanda hubung. Jika tidak ada karakter tersisa, hasilnya `section`.

Heading ternormalisasi yang duplikat dibedakan oleh audit struktur dan renderer browser dengan akhiran `-1`, `-2`, dan seterusnya. TOC WikiPro valid menautkan setiap H2 dengan urutan dokumen yang persis. Audit mengabaikan konten mirip-heading/tabel/navigasi di dalam fenced code backtick maupun tilde.

## Navigasi browser

Pada layar lebar, TOC yang dikenali mengambang di kanan. Pada viewport 640 px atau kurang, TOC menjadi selebar penuh di atas bagian artikel. Jika artikel WikiPro yang dikenali memiliki TOC hilang, malformed, tidak lengkap, atau salah urutan, Web Chat dapat membangun TOC khusus tampilan dari H2 yang benar-benar ada. Ini tidak mengubah Markdown yang disimpan dalam riwayat percakapan atau menambahkan TOC hasil perbaikan ke konteks model berikutnya. Jawaban umum dan konten yang tidak dikenali sebagai artikel tidak otomatis diubah menjadi WikiPro.

## Audit format dan retry native

`_verify_answer_format` pada bridge mengembalikan status struktur dan kode peringatan. Untuk WikiPro, audit memeriksa judul, lead, bentuk/posisi tabel fakta, bagian wajib, heading akhir sumber dan batasan (dengan label sesuai bahasa), keseimbangan fenced code, hierarki heading, wrapper TOC rata kanan, tabel TOC dua kolom, dan urutan anchor yang persis. Lolos secara struktural bukan bukti akurasi faktual atau dukungan sumber.

- **Streaming (default):** token langsung diteruskan. Respons yang selesai diaudit dan `sifo.answer_format_verification` dikembalikan pada frame stream terakhir. Stream normal tidak ditahan untuk retry, dan kegagalan audit tidak menarik kembali teks yang sudah ditampilkan.
- **Non-streaming:** respons menyertakan audit format. Satu penulisan ulang penuh hanya dapat diaktifkan untuk `/api/chat` atau `/api/generate`, dengan `stream: false`, route WikiPro, dan `SIFO_WIKIPRO_AUTO_RETRY` bernilai `1`, `true`, `yes`, atau `on`. Default `0` (nonaktif). Jika jawaban awal gagal, satu penulisan ulang dicoba. Jika retry juga gagal, permintaan mengembalikan error; jalur ini tidak otomatis menerbitkan fallback sintetis atau ekstraktif.

Lihat [Orkestrasi Jawaban](ANSWER-ORCHESTRATION.md) dan [Pengujian Browser Nyata dan Integrasi](TESTING-REAL-BROWSER-AND-INTEGRATION.md).

## Menggabungkan artikel yang sudah selesai

```python
from sifo.formatting.wikipro import compose_collection

bundle = compose_collection(
    [
        {"id": "article-0001", "title": "First article", "content": first_markdown},
        {"id": "article-0002", "title": "Second article", "content": second_markdown},
    ],
    title="WikiPro reference collection",
    max_articles=5000,
)
```

Setiap mapping membutuhkan `id` unik yang tidak kosong dan `content` string tidak kosong; `title` opsional dan default-nya ID. Composer mempertahankan urutan input dan isi artikel setelah memangkas whitespace di awal/akhir, membuat indeks dan anchor tiap artikel, serta tidak mem-parsing, membuat ulang, memvalidasi, atau menyimpan isi artikel. Entri tidak valid atau ID duplikat memunculkan `ValueError`.

Batas default adalah 5.000 artikel (`max_articles`) dan total 20.000.000 karakter (`max_characters`); satu artikel tidak boleh melebihi batas karakter yang sama. Minimal satu artikel wajib ada. Melebihi batas memunculkan `ValueError`, bukan memotong isi diam-diam. Batas ini bukan berarti SIFO otomatis menghasilkan atau menyimpan ribuan artikel.

## Target performa dan batas operasional

Target pengiriman end-to-end lima menit adalah sasaran operasional, bukan jaminan formatter. Formatter hanya melakukan komposisi string lokal. Sasaran layanan produksi tetap membutuhkan pengukuran pada model/hardware target, uji beban yang representatif, serta timeout/pembatalan yang diterapkan. Ukur routing/retrieval, waktu hingga token pertama, generasi model, dan latensi total secara terpisah. Pertahankan streaming interaktif ketika token awal penting; jangan membuat koleksi besar dalam satu permintaan tanpa batas.
