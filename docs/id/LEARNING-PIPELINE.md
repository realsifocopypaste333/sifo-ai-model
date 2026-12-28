# Pembelajaran Berkelanjutan SIFO: Memori, Kurasi, dan Training QA

## Apa arti “belajar dari chat”

SIFO memiliki tiga mekanisme yang terpisah dan tidak boleh disamakan:

1. **Riwayat percakapan** menyimpan riwayat chat pada browser yang sedang digunakan. Riwayat ini bukan otomatis data training.
2. **Knowledge Memory** menyimpan pesan chat terpilih dan sumber yang disetujui ke SQLite lokal. Model native dapat mengambil sejumlah kecil catatan yang sudah ditinjau saat menjawab. Ini mengubah konteks, bukan bobot model.
3. **Supervised fine-tuning (LoRA)** melatih adapter terpisah dari contoh yang sudah dikurasi. Ini dapat mengubah perilaku model pada jenis tugas yang tercakup dataset, tetapi tidak menjamin kemampuan penalaran umum meningkat.

Banyak percakapan yang belum ditinjau bukan dataset berkualitas. Jawaban salah, informasi privat, fakta kedaluwarsa, duplikat, dan teks prompt injection tidak boleh dilatih secara membabi buta.

## Kurasi data QA

CLI baru \`sifo_data.py\` menggunakan database lokal terpisah, secara default \`$SIFO_HOME/learning.sqlite3\`. CLI ini tidak mengubah \`knowledge.sqlite3\`, penyimpanan model kanonis, atau korpus SQLite-Git orchestration.

Tambahkan contoh. Contoh baru berstatus pending dan belum bisa diekspor:

\`\`\`bash
python3 sifo_data.py add "Apa ibu kota Indonesia?" "Jakarta." --source guru
\`\`\`

Tinjau contoh secara interaktif. Setujui hanya jawaban yang benar, berguna, aman disimpan, dan layak menjadi contoh training umum:

\`\`\`bash
python3 sifo_data.py review
python3 sifo_data.py stats
\`\`\`

Impor pasangan dari memory chat SIFO yang sudah ditinjau. Pasangan hasil impor tetap masuk antrean pending dan harus ditinjau kembali sebagai contoh QA training:

\`\`\`bash
python3 sifo_data.py import-memory
python3 sifo_data.py review
\`\`\`

Ekspor hanya contoh yang telah disetujui:

\`\`\`bash
python3 sifo_data.py export dataset --seed 42 --eval-ratio 0.2
\`\`\`

Ekspor menghasilkan \`dataset/train.jsonl\`, \`dataset/eval.jsonl\`, dan \`dataset/manifest.json\`. Pertanyaan yang sama setelah normalisasi dikelompokkan sebelum pembagian, sehingga tidak muncul sekaligus pada data training dan evaluasi. Default minimal adalah 10 contoh training dan 3 contoh evaluasi. File yang sudah ada tidak ditimpa kecuali opsi \`--overwrite\` diberikan.

## Melatih adapter QA terpisah

Pasang dependensi training opsional pada mesin dengan RAM cukup dan perangkat PyTorch CUDA/ROCm yang didukung:

\`\`\`bash
python -m pip install -e '.[training]'
python training/train_lora_qa.py \\
  --dataset dataset/train.jsonl \\
  --eval-dataset dataset/eval.jsonl \\
  --revision <SHA-commit-base-model-40-karakter> \\
  --output-dir artifacts/sifo-qa
\`\`\`

File \`training/train_lora.py\` yang sudah ada tetap khusus untuk aksi typed SQLite-Git orchestration. Jangan mengubah validator JSON aksinya agar menerima teks bebas. Trainer QA memiliki validator completion teks biasa tersendiri dan memeriksa agar pertanyaan training/evaluasi tidak tumpang tindih.

Trainer QA:
- mewajibkan file training dan evaluasi terpisah;
- menolak contoh kosong/tidak valid dan kebocoran pertanyaan duplikat;
- tidak diam-diam memotong token jawaban ketika contoh melebihi panjang sequence;
- secara default mewajibkan minimal 10 contoh training dan 3 evaluasi;
- mematok base model dengan revisi immutable 40 karakter;
- menulis adapter dan manifest training beserta hash dataset;
- tidak mengubah bobot SQLite kanonis atau profil model yang sudah ada.

LoRA training bersifat opsional dan tidak dijalankan hanya karena chat disimpan. Backend inferensi Vulkan Ollama bukan backend training PyTorch. Training CPU memerlukan opsi eksplisit \`--allow-cpu\` dan RAM host yang cukup. Penggabungan bobot penuh memerlukan opsi eksplisit \`--merge\` karena membutuhkan memori tambahan yang besar.

## Evaluasi sebelum digunakan

Jalankan perbandingan base model dan adapter pada dataset evaluasi yang ditahan:

\`\`\`bash
python training/evaluate_qa.py \\
  --dataset dataset/eval.jsonl \\
  --revision <SHA-commit-base-model-yang-sama> \\
  --adapter artifacts/sifo-qa/adapter \\
  --output artifacts/sifo-qa/evaluation-predictions.jsonl
\`\`\`

Evaluator menyimpan kedua jawaban dan melaporkan diagnostik exact-match serta token-F1. Metrik ini hanya mengukur kemiripan leksikal, bukan ukuran lengkap kebenaran fakta, penalaran, keamanan, atau kepatuhan instruksi. Baca file prediksi dan tinjau contoh yang representatif. Pertahankan adapter secara terpisah kecuali adapter benar-benar meningkatkan tugas yang dituju tanpa regresi.

## Aturan keamanan dan privasi

- Hanya contoh yang secara eksplisit disetujui di antrean review QA yang diekspor.
- Impor pasangan memory yang sudah direview tidak otomatis menyetujuinya untuk training.
- Contoh yang ditolak tidak pernah diekspor.
- Database kurasi QA bersifat lokal dan memiliki izin file owner-only pada POSIX.
- Jangan masukkan rahasia, kredensial, data pribadi, identifier privat, atau materi berhak cipta tanpa hak penggunaan yang sesuai ke data training.
- Memory yang diambil tetap merupakan konteks tidak tepercaya; ia tidak menggantikan kebijakan sistem/runtime.
- Model hasil training tidak menggantikan validasi aksi runtime, approval gate, atau pemeriksaan izin SIFO.
- Adapter QA tidak otomatis dipasang atau dijadikan model produksi.

Tujuannya adalah peningkatan terukur pada tugas tertentu, bukan klaim bahwa chatting berulang saja membuat model kecil menjadi cerdas secara umum.


## Feedback koordinator dan peningkatan yang aman

Koordinator Native Chat menyimpan rating eksplisit Helpful / Needs improvement terhadap route jawaban. Rating memakai tag tetap dan aturan satu rating per route; audit koordinator tidak menyimpan komentar bebas tambahan atau pertanyaan mentah. Rating agregat mengidentifikasi keluarga jawaban yang mungkin perlu ditinjau manusia. Sebuah keluarga baru ditandai setelah sedikitnya lima rating, termasuk sedikitnya tiga rating needs-work dan tingkat helpful di bawah 60%.

Sinyal ini tidak memperbarui katalog jawaban, mengubah kebijakan sistem, atau melatih bobot model. Manusia harus memeriksa kegagalan yang representatif, membuat contoh yang sudah dikoreksi, dan menyetujuinya melalui proses review QA. Hanya contoh yang disetujui yang diekspor ke split train/evaluation deterministik. Adapter dievaluasi terhadap contoh held-out dan tetap terpisah dari model kanonis kecuali proses rilis secara eksplisit mempromosikannya.

Koordinator juga dapat mengambil sumber lokal yang telah ditinjau terlebih dahulu dan menjalankan pencarian web terbatas serta tersanitasi ketika bukti tidak tersedia atau informasinya peka waktu. Cuplikan web dan ekstraksi halaman merupakan kandidat bukti, bukan kebenaran otomatis. Proses riset ini tidak mengubah hasil pencarian menjadi data training atau mempromosikannya ke Knowledge Memory berstatus reviewed tanpa kontrol persetujuan dan review eksplisit yang sudah ada.
