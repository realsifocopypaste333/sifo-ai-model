# Workflows

Tempatkan definisi workflow deklaratif di direktori ini. Definisi diberi versi oleh Git; eksekusi dan status runtime disimpan di SQLite.

Setiap workflow harus mendeklarasikan identifier, versi, input, task graph, izin tool yang diperlukan, timeout, batas retry, dan langkah verifikasi. Jangan menyimpan rahasia atau jalur absolut yang khusus untuk satu mesin di workflow yang di-commit.
