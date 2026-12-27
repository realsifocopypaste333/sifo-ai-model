# Legacy: Mengimpor OLMo 1B Asli ke SQLite

Panduan ini dipertahankan hanya untuk kompatibilitas dengan checkpoint AllenAI OLMo-1B / hf_olmo yang lebih lama. **Ini bukan alur model utama dan tidak boleh digunakan untuk OLMo 3.**

Target utama sekarang adalah ArchSpace-Collection/OLMo3-1B-stage4-instruct, yaitu checkpoint OLMo 3 1B Baseline — Stage 4 Instruct SFT.

Untuk checkpoint OLMo 3, gunakan profil model OLMo 3 dan perintah sifo model-import-olmo3. Perintah model-import-olmo1b lama memvalidasi arsitektur OLMoForCausalLM dan model_type=hf_olmo; perintah tersebut memang seharusnya menolak OLMo 3.

Jangan menghapus basis data SQLite legacy yang sudah ada secara otomatis. Pertahankan secara terpisah dari basis data OLMo 3 sampai pengguna secara eksplisit memutuskan untuk menghentikannya. File model berukuran besar dan basis data tetap berada di luar Git.
