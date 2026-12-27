# Glosarium

| Istilah | Arti |
|---|---|
| **SIFO** | Platform AI local-first yang didokumentasikan dalam repositori ini. |
| **Inferensi local-first** | Komputasi model dilakukan oleh layanan di komputer pengguna, bukan dengan mewajibkan API AI jarak jauh. |
| **OLMo 3 1B Stage 4 Instruct** | Checkpoint model terpilih untuk branch native SIFO saat ini. |
| **Checkpoint** | Kumpulan bobot model pralatih beserta konfigurasi dan aset tokenizer pendukung. |
| **Safetensors** | Format file tensor yang digunakan sebagai sumber input saat mengimpor checkpoint terpilih. |
| **SQLite model store** | Basis data yang berisi data tensor terindeks, metadata, dan aset model untuk runtime SIFO. |
| **Tensor** | Array multidimensi berisi bobot model atau data numerik antara. |
| **Chunk tensor** | Bagian terbatas dari data tensor yang dapat diakses secara independen. |
| **Orkestrasi Git** | Penggunaan Git untuk memberi versi pada kode sumber, manifes, skema, kebijakan, dan perubahan rekayasa. |
| **Runtime native** | Jalur eksekusi model milik SIFO; bukan pembungkus daemon Ollama standar. |
| **Backend referensi CPU** | Jalur eksekusi CPU yang menjadi implementasi referensi untuk operasi native. |
| **Vulkan** | API grafis/komputasi yang digunakan backend komputasi GPU eksperimental SIFO. Akselerasi saat ini terbatas pada perkalian matriks padat. |
| **KV cache** | Status attention key/value yang disimpan selama generasi teks autoregresif. Penggunaannya terpisah dari memori bobot model. |
| **Context window** | Jumlah riwayat input dan token generasi yang dapat dipertimbangkan model untuk satu permintaan, sesuai batas runtime dan memori. |
| **Pencarian langsung** | Permintaan yang diarahkan ke penyedia web/media eksternal, bukan dikirim ke model sebagai prompt biasa. |
| **DDGS** | Pustaka metasearch untuk pencarian web/berita dan penemuan hasil melalui backend pencarian yang tersedia. |
| **Media cache** | Penyimpanan lokal sementara untuk aset pencarian gambar/video/audio dan metadata terkait. Terpisah dari basis data model SQLite. |
| **.sifomodel** | Format direktori paket model portabel SIFO yang memuat manifes, shard tensor SQLite, dan data integritas. |
| **Klien kompatibel Ollama** | Aplikasi/CLI yang dapat berbicara menggunakan protokol HTTP bergaya Ollama. Dalam konfigurasi ini klien terhubung ke server SIFO; daemon Ollama standar tidak mengeksekusi tensor SIFO. |
| **Kompatibilitas protokol** | Kompatibilitas pada batas permintaan/respons HTTP. Ini tidak menyiratkan internal yang sama atau dukungan seluruh endpoint. |
| **Adapter model** | Implementasi berversi yang memetakan arsitektur dan tugas model ke kontrak impor serta eksekusi SIFO. |
| **Model Council** | Komponen masa depan yang diusulkan untuk memilih di antara model terkelola SIFO menurut tugas dan kebijakan sumber daya. |
| **Skill/plugin** | Paket berversi yang diusulkan untuk memperluas SIFO dengan kemampuan, izin, dan kontrak eksekusi yang dinyatakan. |
| **Terkualifikasi untuk produksi** | Tingkat kematangan yang memerlukan bukti kebenaran, performa, memori, keamanan, pemulihan, dan penerapan—bukan sekadar demo yang berhasil. |
