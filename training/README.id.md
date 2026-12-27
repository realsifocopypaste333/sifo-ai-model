# Korpus Planner SQLite-Git SIFO

File JSONL adalah korpus instruksi seed dalam format pesan chat/completion. Korpus mencakup rencana aman untuk operasi baca/tulis dan contoh negatif. Ini bukan adapter terlatih dan bukan bukti spesialisasi model.

Perluas dengan workflow nyata yang telah ditinjau, output tidak valid, path traversal, bypass persetujuan, eskalasi izin, dan evaluasi held-out. Jangan pernah melatih model untuk mengeluarkan string shell. Validasi runtime dan kebijakan tetap menjadi otoritas. Target RAM/VRAM 2 GB adalah untuk inferensi terbatas, bukan fine-tuning; training membutuhkan host yang disediakan secara terpisah.

## Menjalankan eksperimen LoRA yang dapat direproduksi

Pada mesin dengan memori cukup dan perangkat PyTorch CUDA/ROCm yang didukung:

~~~bash
pip install -e '.[training]'
python training/train_lora.py --revision <40-character-base-model-commit-sha>
~~~

Skrip mematok revisi base model, memakai chat template yang disertakan, mengecualikan token prompt dari loss, memisahkan contoh evaluasi, mengaktifkan gradient checkpointing, dan menulis manifes training dengan SHA-256 dataset serta parameter training. Secara default skrip menyimpan adapter PEFT lalu menggabungkannya menjadi checkpoint mandiri merged_model/. Manifes training disalin ke checkpoint agar importer SQLite mempertahankan provenance spesialisasi.

Untuk menjalankan build lengkap setelah menyiapkan SIFO lokal dan tool llama.cpp:

~~~bash
bash scripts/build-specialized-olmo3.sh <40-character-base-model-commit-sha>
~~~

Skrip mengimpor bobot spesialisasi yang digabung ke ID model SQLite terpisah, mengekspor/mengkuantisasinya ke GGUF, lalu membuat nama model pada layanan Ollama yang sudah berjalan. Tahap impor/ekspor langsung juga dapat dijalankan dengan scripts/import-specialized-olmo3.sh jika training dilakukan di tempat lain.

Backend Vulkan Ollama bukan backend training PyTorch. Skrip menolak training CPU kecuali opsi --allow-cpu diberikan secara eksplisit. Target RAM 2 GB / VRAM 2 GB bukan jaminan fine-tuning.
