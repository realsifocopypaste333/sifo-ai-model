# Dokumentasi Teknis SIFO — Bahasa Indonesia

Dokumentasi teknis sumber dalam Bahasa Inggris berada di direktori [docs/](../README.md). Padanan Bahasa Indonesia ditempatkan terpisah di docs/id/ agar file sumber tidak tertimpa dan tautan yang sudah ada tetap stabil.

**Pintu masuk:**
- [Wiki SIFO Bahasa Indonesia](../../wiki/id/Home.md) — panduan pengguna dan pengembang.
- [README Bahasa Indonesia](../../README.id.md) — pengenalan produk.
- [Wiki Inggris](../../wiki/Home.md) dan [README Inggris](../../README.md) — pasangan bahasa sumber.

## Referensi teknis

| Dokumen Indonesia | Dokumen sumber Inggris |
|---|---|
| [Arsitektur SQLite-first](ARCHITECTURE.md) | [ARCHITECTURE.md](../ARCHITECTURE.md) |
| [Model data SQLite](DATA-MODEL.md) | [DATA-MODEL.md](../DATA-MODEL.md) |
| [Pencarian langsung web dan media](DIRECT-SEARCH.md) | [DIRECT-SEARCH.md](../DIRECT-SEARCH.md) |
| [Orkestrasi SQLite-Git](SQLITE-GIT-ORCHESTRATION.md) | [SQLITE-GIT-ORCHESTRATION.md](../SQLITE-GIT-ORCHESTRATION.md) |
| [Universal Model Factory](UNIVERSAL-MODEL-FACTORY.md) | [UNIVERSAL-MODEL-FACTORY.md](../UNIVERSAL-MODEL-FACTORY.md) |
| [Orkestrasi terfederasi dan Model Council](FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md) | [FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md](../FEDERATED-ORCHESTRATION-AND-MODEL-COUNCIL.md) |

Dokumen teknis lain yang belum memiliki padanan lengkap tetap tersedia pada direktori docs sumber. Jangan menganggap halaman yang belum tercantum di sini sudah diterjemahkan. Penambahan terjemahan baru harus dicatat di indeks ini dan pada manifest sinkronisasi bahasa.

## Aturan sinkronisasi

- File bahasa Inggris dipertahankan sebagai file sumber; file Indonesia selalu terpisah.
- Nama API, perintah, parameter, nama tabel, simbol kode, dan jalur file tidak diterjemahkan.
- Setiap perubahan perilaku, konfigurasi, batas, keamanan, dependensi, atau status implementasi harus dipantulkan pada kedua bahasa dalam perubahan yang sama.
- Bedakan kemampuan yang sudah diterapkan, eksperimental, dan rencana masa depan.
- Bila sumber Inggris berubah, pembaruan terjemahan wajib dilakukan sebelum perubahan dokumentasi dianggap selesai.
- Pemeriksaan otomatis dapat memeriksa keberadaan pasangan dan fingerprint sumber; pemeriksaan itu tidak menggantikan review makna terjemahan.

