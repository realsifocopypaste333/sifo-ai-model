# Sistem Skill dan Plugin SIFO — Kontrak Teknis

## Tujuan

Skill adalah paket kemampuan bertipe dan berversi yang dipanggil oleh orkestrator SQLite-Git aktif. Skill memperluas kemampuan SIFO tanpa menanamkan setiap toolchain bahasa atau workflow ke dalam inti aplikasi.

## Tata letak paket

~~~text
skill-id/
  skill.toml
  README.md
  src/
  schemas/
    input.schema.json
    output.schema.json
  tests/
  examples/
  LICENSE
  checksums.txt
~~~

## Contoh manifes

~~~toml
schema_version = 1
id = "sifo.python"
name = "Python Engineering"
version = "1.0.0"
description = "Inspect, format, lint, type-check, test and profile Python projects."
runtime = "python"
entrypoint = "sifo_skill:run"
api_version = "1"

[compatibility]
sifo = ">=0.1,<1.0"
platforms = ["linux"]

[capabilities]
operations = ["inspect", "format", "lint", "typecheck", "test", "profile"]
permissions = ["workspace.read", "workspace.write", "process.exec"]
network = "deny"

[resources]
cpu_seconds = 120
memory_mb = 512
processes = 16
max_output_bytes = 1048576

[dependencies]
system = ["python3"]
optional = ["ruff", "mypy", "pytest"]
~~~

Ini kontrak ilustratif. Parser dan skema final harus diberi versi serta divalidasi sebelum paket diterima.

## Protokol runtime

- Orkestrator mengirim permintaan JSON berversi berisi task ID, operasi, argumen tervalidasi, workspace handle, kemampuan yang diberikan, deadline, dan cancellation token.
- Skill mengembalikan respons JSON berversi berisi status, hasil terstruktur, referensi artefak, diagnostik, metrik, dan asal-usul.
- Input/output besar menggunakan handle artefak streaming, bukan payload biner di JSON.
- stdout/stderr adalah log, bukan protokol mesin.
- Setiap pemanggilan mencatat ID/versi/digest skill, hash input, izin yang diberikan, exit status, durasi, dan hash artefak.

## Model isolasi

- Jalankan setiap pemanggilan dalam proses dedicated tanpa hak istimewa; gunakan sandbox/container lebih kuat untuk kode pihak ketiga yang tidak tepercaya.
- Workspace adalah satu-satunya jalur tulis secara default.
- Jaringan ditolak kecuali izin terbatas diberikan.
- Terapkan timeout, kuota CPU, batas memori, jumlah proses, dan ukuran output.
- Jangan mengekspos kredensial host, SSH agent, profil browser, jalur home arbitrer, atau socket sistem secara default.
- Operasi istimewa membutuhkan catatan persetujuan eksplisit dan helper istimewa terpisah; plugin tidak boleh menaikkan haknya sendiri.

## Registry dan kepercayaan

Sumber skill dapat berupa bawaan, jalur lokal, commit/tag Git yang dipatok, dan registry kurasi. Simpan revisi sumber immutable dan digest paket. Verifikasi tanda tangan bila tersedia serta pertahankan asal-usul. Paket tak tepercaya masuk karantina. Jangan memperbarui otomatis skill yang sedang digunakan tugas aktif.

## Siklus hidup dan pengembangan mandiri

1. Temukan dan periksa metadata.
2. Resolusi dependensi tanpa mengeksekusi kode paket.
3. Stage revisi sumber yang tepat.
4. Validasi manifes, lisensi, digest, dan izin.
5. Jalankan tes dalam sandbox.
6. Evaluasi kebenaran, latensi, dan sumber daya.
7. Minta persetujuan bila kebijakan/tingkat kepercayaan mengharuskannya.
8. Aktifkan versi dan pin ke tugas.
9. Pantau kesehatan; karantina atau rollback jika gagal.
10. Pertahankan versi terakhir yang diketahui baik.

SIFO dapat menyusun skill baru atau patch, tetapi draft belum tepercaya/aktif sampai melewati siklus yang sama. Skill tidak boleh mengubah izin sendiri, kebijakan kepercayaan registry, atau syarat persetujuan.

## Paket skill awal yang direncanakan

Git; Python; C; C++; Rust; Shell/Linux; SQLite/Data; Web/API; Quality; dan Docs. Toolchain bahasa bersifat kemampuan opsional yang dideteksi saat runtime, bukan dependensi dasar wajib.

## Catatan SQLite

Entitas logis minimum: skills, skill_versions, skill_sources, skill_capabilities, skill_dependencies, skill_permissions, skill_installations, skill_health, skill_invocations, skill_reviews, skill_artifacts, dan skill_events.

Simpan status runtime mutable di SQLite. Simpan source skill dan manifes berversi di Git. Jangan commit log pemanggilan, data pengguna, rahasia, atau database model.

## Tes penerimaan

Tolak manifes tidak valid, ID/versi duplikat, dan API version tak didukung; tolak kemampuan tak dideklarasikan serta akses jaringan yang ditolak; tegakkan batas timeout/memori/proses/output; pin versi skill untuk sebuah tugas meski registry berubah; karantina digest buruk/tes gagal/crash berulang; lanjutkan tugas setelah worker crash tanpa efek samping ganda; rollback ke versi terakhir yang baik; dan pastikan audit mencatat identitas pemanggilan, izin, serta hash artefak.

Dokumen ini merupakan kontrak desain skill/plugin. Jangan menganggap marketplace publik atau sandbox produksi penuh sudah tersedia sebelum implementasi dan tesnya lulus.
