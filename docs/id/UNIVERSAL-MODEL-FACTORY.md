# SIFO Universal Model Factory dan Sistem Adapter Native

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Aturan produk

SIFO adalah platform model, bukan runtime satu model. SIFO harus dapat memeriksa, mendaftarkan, menyimpan dan merutekan banyak keluarga model melalui adapter milik SIFO serta operator Vulkan wajib setiap kali GPU fisik kompatibel tersedia; eksekusi graf CPU hanya fallback perangkat keras jika GPU tersebut tidak ada. Model tidak boleh diganti secara diam-diam dan tidak boleh ada fallback tersembunyi ke server inferensi eksternal.

Istilah "universal" menjelaskan sistem inspeksi, kontrak, registry dan perencanaan yang dapat diperluas. Istilah ini **bukan** berarti semua arsitektur memakai satu graph atau semua model sudah memiliki implementasi native.

## Tiga keputusan yang berbeda

1. **Inspeksi:** mengenali arsitektur, keluarga, tugas dan modalitas yang dinyatakan oleh konfigurasi serta metadata file model.
2. **Resolusi:** memilih satu adapter yang telah didaftarkan secara eksplisit dan kontraknya benar-benar menerima model tersebut.
3. **Perencanaan:** memilih runtime Vulkan native pada hardware yang kompatibel, atau runtime fallback CPU hanya jika tidak ada GPU Vulkan kompatibel yang menyatakan operator, dukungan dtype, ABI runtime, kemampuan streaming dan anggaran memori aman yang diperlukan.

Inspeksi berhasil bukan berarti adapter kompatibel. Adapter kompatibel bukan berarti inferensi sudah bisa dijalankan. Factory melaporkan setiap tahap secara terpisah.

## Inspeksi universal

`sifo.model_factory.inspect_model_config()` dan `UniversalModelFactory.inspect()` menerima konfigurasi JSON bergaya Transformers beserta metadata sumber opsional. Deteksi memakai `model_type`, `architectures`, dan bagian konfigurasi bersarang yang eksplisit seperti `text_config`, `vision_config`, `audio_config`, `image_config`, dan `video_config`. Deteksi tidak menebak dari nama repository, judul model card atau nama file.

Katalog pengenalan bawaan saat ini mengelompokkan identifier konfigurasi yang dikenal menjadi:

- model bahasa decoder-only;
- model bahasa encoder-only;
- model encoder-decoder;
- encoder visi;
- dual encoder gambar/teks;
- model audio dan audio-bahasa;
- model vision-language dan multimodal lainnya;
- komponen diffusion.

Tugas hanya disimpulkan bila kelas arsitektur atau keluarga memberikan bukti yang cukup. Konfigurasi ambigu atau tidak dikenal tetap diberi status `unknown` dan peringatan. Pemanggil boleh memberi override arsitektur/keluarga/tugas/modalitas secara eksplisit setelah memeriksa sumbernya. Override tersebut dicatat sebagai peringatan inspeksi.

Inspeksi memvalidasi metadata dimensi dasar, menghasilkan fingerprint SHA-256 stabil dari konfigurasi, menormalkan nama format sumber dan dtype umum, serta memberi peringatan bila revisi upstream bukan commit SHA immutable 40 karakter. Bila daftar file diberikan, inspeksi memeriksa keberadaan aset tokenizer dan processor yang dikenal. Tahap ini hanya membaca metadata; tidak memuat bobot checkpoint dan tidak mengklaim hash tensor sudah diverifikasi.

Repository model Hugging Face umumnya memisahkan metadata arsitektur, indeks tensor yang dipecah menjadi shard, aset tokenizer, pengaturan generasi dan file processor khusus modalitas. Karena itu proses import lengkap perlu memeriksa semua aset yang relevan, bukan hanya `config.json`. Lihat [panduan file repository Hugging Face](https://huggingface.co/docs/hub/transformers).


## Inspeksi melalui command line

Gunakan perintah metadata-only untuk memeriksa `config.json` lokal bergaya Transformers sebelum mengunduh atau mengimpor bobot checkpoint:

```bash
sifo model-inspect-config \
  --config ./model/config.json \
  --model-id example/model \
  --source-format safetensors \
  --revision <sha-commit-hugging-face-40-karakter> \
  --license Apache-2.0 \
  --processor-file tokenizer.json \
  --processor-file tokenizer_config.json
```

Laporan JSON berisi keluarga/tugas/modalitas terdeteksi, fingerprint konfigurasi, peringatan, pemilihan/alasan penolakan adapter, dan cakupan metadata-only yang eksplisit. Jika belum ada adapter yang didaftarkan dalam proses saat ini, model yang dikenali akan berstatus `recognized-but-not-supported`; ini kondisi yang diharapkan dan bukan berarti konfigurasi rusak. Perintah ini tidak pernah mengunduh bobot, membaca payload tensor, mengimpor ke SQLite atau menjalankan inferensi.

## Kontrak adapter dan resolusi

Setiap adapter konkret milik SIFO menyatakan kontrak `AdapterCapabilities`:

- kelas arsitektur yang tepat dan, jika tersedia, identifier `model_type` yang tepat;
- keluarga model, tugas dan modalitas yang didukung;
- kontainer sumber yang diterima (format impor, bukan mesin inferensi);
- dtype tensor dan skema quantization yang didukung;
- operator native yang tersedia;
- dukungan streaming bobot;
- apakah graph Vulkan native telah dikualifikasi, dengan graph CPU sebagai referensi/fallback hardware hanya untuk mesin tanpa GPU Vulkan kompatibel;
- rentang ABI runtime yang kompatibel.

Adapter mengimplementasikan `validate()` dan `build_model_ir()`. Pemeriksaan nama tensor, bentuk tensor, aturan tied-weight, tokenizer dan processor yang spesifik model harus berada pada kontrak validasi/impor adapter tersebut. Factory generik tidak menciptakan pemetaan tensor sendiri.

Registry menolak fallback berdasarkan keluarga saja. Keluarga yang sama belum cukup: model harus cocok dengan arsitektur atau ID adapter yang dinyatakan secara eksplisit, model type (bila dibatasi), tugas, modalitas, format sumber, dtype, quantization, operator dan persyaratan streaming. Bila dua adapter sama-sama cocok dengan tingkat spesifisitas yang sama, resolusi dinyatakan ambigu dan gagal—bukan memilih secara acak.

Gunakan `registry.explain(descriptor)` atau `UniversalModelFactory.explain(inspection)` untuk mendapatkan laporan terstruktur yang berisi status, adapter terpilih, kandidat dan alasan penolakan setiap adapter. Status yang umum:

- `unrecognized-architecture`: konfigurasi tidak dapat diklasifikasikan dengan andal;
- `recognized-but-not-supported`: metadata dipahami tetapi tidak ada adapter terdaftar yang menerima model;
- `ambiguous`: lebih dari satu adapter dengan spesifisitas sama cocok;
- `adapter-compatible`: satu adapter terdaftar menerima descriptor. Ini bukan klaim inferensi.

## Perencanaan runtime native

`AdapterRegistry.plan_execution()` menerima `RuntimeCapabilities` terbaru yang diberikan oleh pemeriksa runtime. Setiap target menyatakan:

- backend (`vulkan`, atau `cpu` hanya pada hardware tanpa GPU Vulkan kompatibel);
- versi ABI runtime;
- operator yang tersedia dan dtype yang didukung;
- sisa anggaran memori aman dalam byte;
- kemampuan melakukan streaming bobot.

Planner memeriksa kualifikasi adapter, rentang ABI, cakupan operator, deklarasi dtype, kebutuhan streaming dan ukuran working set yang diperkirakan. Pada mesin dengan GPU fisik kompatibel Vulkan, Vulkan wajib dan CPU tidak boleh dipertimbangkan sebagai target alternatif. CPU hanya dapat dipilih jika GPU Vulkan kompatibel tidak tersedia; ini memungkinkan kebijakan Vulkan-first dengan fallback CPU, tetapi hanya bila setiap kandidat lolos seluruh pemeriksaan secara mandiri. Planner tidak dapat memeriksa atau mengonfigurasi hardware sendiri. Runtime harus memberikan angka sisa memori terkini setelah reservasi, bukan total RAM/VRAM yang diiklankan.

## Contoh adapter

```python
from sifo.model_factory import AdapterCapabilities, AdapterRegistry

class ExampleDecoderAdapter:
    adapter_id = "example.decoder"
    adapter_version = "1.0.0"
    capabilities = AdapterCapabilities(
        family="decoder-only",
        tasks=("text-generation",),
        modalities=("text",),
        source_formats=("safetensors",),
        model_types=("example_decoder",),
        architectures=("ExampleForCausalLM",),
        operators=("attention", "matmul", "rmsnorm", "rope"),
        supported_dtypes=("bfloat16", "float16"),
        quantizations=("none", "int4"),
        native_cpu=True,
        native_vulkan=False,
    )

    def validate(self, descriptor):
        # Periksa seluruh invariant konfigurasi dan bentuk tensor.
        if descriptor.config.get("hidden_size") != 2048:
            raise ValueError("hidden_size tidak didukung")

    def build_model_ir(self, descriptor):
        # Kembalikan deskripsi graph SIFO yang spesifik arsitektur.
        return {"graph": "example.decoder/v1"}

registry = AdapterRegistry()
registry.register(ExampleDecoderAdapter())
```

Adapter produksi harus menggunakan `ModelCompatibilityError` untuk kegagalan kompatibilitas yang diperkirakan dan menambahkan fixture config/tensor yang tepat, tes importer, parity referensi CPU dan parity Vulkan sebelum mengiklankan eksekusi. Contoh hanya menunjukkan kontrak pendaftaran; contoh ini bukan implementasi model yang disertakan.

## SIFO Model IR dan provenance

Envelope berversi `sifo.model-ir/v1` membawa identitas model, keluarga, tugas, modalitas, format sumber dan revisi immutable, lisensi, fingerprint konfigurasi, metadata dtype dan quantization, versi adapter, ABI runtime, inventaris tensor serta aset. Nama tensor harus unik; bentuk dan hash SHA-256 yang dinyatakan akan divalidasi.

Importer tetap bertanggung jawab untuk parsing checkpoint yang aman, verifikasi hash sumber, penguncian revisi immutable, validasi inventaris tensor dan promosi SQLite yang atomik. Factory generik tidak menganggap ekstensi file sebagai bukti kompatibilitas tensor.

## Tingkat kompatibilitas

Pisahkan tingkat berikut dan dukung masing-masing dengan bukti:

- `inspected`: konfigurasi dan metadata yang tersedia berhasil diparse;
- `adapter-compatible`: satu adapter terdaftar memvalidasi descriptor;
- `importable`: tensor/aset sumber tervalidasi dan bisa diimpor;
- `storage_verified`: inventaris dan hash tensor tersimpan lolos verifikasi;
- `cpu_executable`: inferensi CPU native SIFO lulus parity referensi;
- `vulkan_executable`: operator/graph Vulkan native SIFO lulus parity pada perangkat yang dinyatakan;
- `api_ready`: input tugas nyata menghasilkan output benar melalui API SIFO;
- `production_qualified`: gerbang memori, latensi, pembatalan, pemulihan, keamanan dan packaging lulus.

Factory saat ini menyediakan inspeksi konfigurasi, pemilihan adapter yang dapat dijelaskan, pemeriksaan kemampuan dan perencanaan runtime. Factory belum otomatis membuat adapter untuk semua keluarga yang dikenali. OLMo3 dan Molmo3 tetap kontrak arsitektur yang terpisah; pengenalan konfigurasi Molmo3 tidak membuatnya dapat dieksekusi.

## Aturan keselamatan dan implementasi

- Tidak boleh mendelegasikan inferensi ke Ollama, llama.cpp, llama-server, vLLM atau SGLang. Protokol HTTP kompatibel hanya boleh menjadi antarmuka klien ke eksekusi native SIFO.
- Jangan memakai nama repository/model sebagai satu-satunya pendeteksi arsitektur.
- Arsitektur unknown, custom atau gabungan memerlukan adapter khusus serta validasi config/tensor eksplisit.
- Jangan menerima adapter hanya karena kemiripan keluarga yang luas.
- Jangan mengklaim eksekusi Vulkan dari kernel matmul saja atau kualifikasi memori dari estimasi teoretis.
- Simpan bobot dan database runtime di luar Git. Pertahankan revisi sumber, lisensi dan provenance quantization.
- Arsitektur hanya didukung pada cakupan tugas, modalitas, dtype, quantization dan operator yang tercakup oleh tesnya.

Dukungan universal adalah sasaran rekayasa yang dapat diperluas. Setiap arsitektur konkret dan revisi checkpoint harus memperoleh tingkat kompatibilitasnya melalui validasi dan bukti parity.
