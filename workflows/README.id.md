# Workflows

Tempatkan definisi workflow deklaratif di direktori ini. Definisi diberi versi oleh Git; eksekusi dan status runtime disimpan di SQLite.

Setiap workflow harus mendeklarasikan identifier, versi, input, task graph, izin tool yang diperlukan, timeout, batas retry, dan langkah verifikasi. Jangan menyimpan rahasia atau jalur absolut yang khusus untuk satu mesin di workflow yang di-commit.

## Orkestrasi Jawaban SQLite-Git

Workflow **sqlite-git-answer-orchestration.json** mendefinisikan routing intent Native Chat, komposisi blueprint profesional, pencatatan route yang meminimalkan data pribadi di SQLite, retrieval pengetahuan opsional, dan pemanggilan inferensi native. Workflow ini terpisah dari planner tindakan Git dan tidak memberikan akses shell atau perubahan repositori.


Workflow orkestrasi jawaban merupakan rencana pengelolaan bukti, bukan graph eksekusi tindakan: memori lokal terlebih dahulu, pencarian publik tersanitasi yang kondisional, maksimal dua pembacaan halaman terbatas ketika cuplikan lemah, inferensi native dengan batas bukti eksplisit, dan feedback eksplisit opsional. Definisi saat ini adalah **sqlite-git-answer-orchestration.json** (versi 3). Pertanyaan mentah tidak ditulis ke audit route koordinator, feedback tidak melatih model, dan hanya contoh QA yang sudah ditinjau yang dapat diekspor untuk training.
Workflow versi 3 juga mencatat scenario ID dan blueprint bertahap pada route SQLite, melampirkan kontrak kualitas bukti sebelum inferensi, serta mengagregasikan feedback per variasi untuk review manusia. Kontrak kualitas adalah instruksi saat inferensi, bukan verifier deterministik setelah jawaban dibuat.
