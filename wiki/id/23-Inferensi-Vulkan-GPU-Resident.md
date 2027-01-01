> **ABSOLUTE RUNTIME POLICY — ALL PHASES P0–P6**  
> 1. If a compatible physical Vulkan GPU exists, the runtime MUST use it.  
> 2. If no compatible physical Vulkan GPU exists, the runtime MUST automatically use Mesa Lavapipe/llvmpipe (software Vulkan). This is the mandatory operational fallback, not a CI-only option.  
> 3. If neither Vulkan path can initialize or execute safely, fail closed with a clear actionable error.  
> 4. CPU model-arithmetic/inference fallback is FORBIDDEN. CPU is permitted only for tokenization, SQLite/weight I/O and bounded staging, scheduling/control flow, API handling, and text decoding.  
> 5. Never silently switch to CPU model arithmetic, OpenGL, SwiftShader, or another non-Vulkan backend.  
> 6. This rule applies without exception to P0, P1, P2, P3, P4, P5, P6, development, tests, CI, packaging, installers, and production runtime.  
>
> This is normative and overrides any contradictory historical or phase-specific wording. Software Vulkan is the required runtime fallback when compatible physical Vulkan hardware is absent; do not label it physical-GPU acceleration.

# Inferensi Vulkan GPU-Resident

Bab ini merupakan ringkasan kontrak eksekusi Vulkan untuk operator SIFO. Untuk spesifikasi rekayasa lengkap, matriks tes dan gerbang rilis, baca [Penerimaan Vulkan GPU-Resident](../../docs/id/VULKAN-GPU-RESIDENT-ACCEPTANCE.md).

## Status saat ini

**Telah diimplementasikan dan diverifikasi melalui software Vulkan untuk cakupan referensi OLMo 3 yang didokumentasikan; kualifikasi GPU fisik dan penerimaan performa Vulkan-max masih terbuka.** Branch integrasi aktif adalah `sifo-ai-native-004`. Graf DeviceTensor-chained mempertahankan aktivasi, Q/K/V, intermediate attention dan MLP, KV ring cache, hidden state akhir, logits, serta sampling di perangkat di antara operator dependen. Bobot disimpan dalam cache Vulkan terbatas jika aman, atau dialirkan dari SQLite dalam tile terbatas. Implementasi P4/P5/P6-SOFTWARE dan parity checkpoint penuh Mesa Vulkan tercatat di spesifikasi shader. Jangan artikan ini sebagai kualifikasi GPU fisik atau rilis performa Vulkan-max yang telah selesai.

Model referensi aktif adalah OLMo 3 1B Stage 4 Instruct. SQLite merupakan penyimpanan model kanonis.

## Aturan backend wajib

Utamakan GPU fisik komputasi Vulkan yang kompatibel. Jika tidak tersedia, otomatis gunakan Mesa Lavapipe/llvmpipe (Software Vulkan) sebagai fallback runtime wajib. Inferensi model CPU dilarang meskipun GPU fisik tidak tersedia. Jika Software Vulkan Mesa tidak tersedia atau gagal berjalan dengan aman, hentikan dengan error jelas. Memori rendah, operator tak didukung, alokasi gagal, dan runtime error tidak boleh memicu aritmetika model CPU.

CPU boleh menangani I/O SQLite/file, staging dan dekompresi RAM host terbatas, tokenisasi, alur kontrol request, logging dan tes referensi. Staging host adalah mekanisme transfer data, bukan inferensi CPU.

## Arti GPU-resident penuh

- Bobot dialirkan dari chunk SQLite terverifikasi ke buffer Vulkan yang dapat digunakan ulang.
- Embedding dan hidden state perantara tetap berada di perangkat.
- QKV, transformasi posisi, attention, normalisasi, residual, MLP dan logits berjalan melalui Vulkan.
- KV-cache dialokasikan dan dipelihara di perangkat selama prefill prompt dan decode token demi token.
- Operator berurutan menggunakan buffer perangkat tanpa readback host rutin.
- Sinkronisasi mencegah resource dibebaskan/digunakan ulang saat masih dirujuk GPU work yang sudah dikirim.

Mengunggah bobot atau meluluskan shader smoke test tidak cukup. Jika inferensi normal menyalin aktivasi ke CPU antaroperator atau melakukan aritmetika transformer di CPU, gerbang GPU-resident masih terbuka.

## Jalur data

```text
chunk tensor SQLite -> staging RAM terbatas -> upload Vulkan
       -> bobot perangkat -> embedding -> blok transformer
                                  |            |
                                  +-- KV-cache +
       -> final norm/logits -> batas output minimal -> generasi teks
```

Runtime wajib membatasi semua antrean read/dekompresi/cache/staging dan menerapkan backpressure. Setiap chunk diverifikasi sebelum upload. SQLite tetap menjadi sumber kebenaran; sidecar mmap paralel tidak boleh menjadi sumber otoritatif.

## Verifikasi dan penerimaan

Gerbang rilis mensyaratkan semua operator OLMo yang didukung berjalan di Vulkan, aktivasi dan KV-cache resident di perangkat, tidak ada readback antaroperator rutin, generation prompt-to-text dari SQLite, parity numerik, memori terbatas, cancellation aman, serta performa tercatat pada hardware yang disebutkan.

Smoke test hanya smoke test. Laporkan status terpisah untuk deteksi device, shader smoke, parity operator individual, eksekusi graf penuh, dan inferensi GPU-resident yang telah diterima.

Lihat [Pemecahan Masalah](11-Pemecahan-Masalah.md) untuk diagnostik runtime dan [Indeks Referensi Rekayasa](13-Indeks-Referensi-Rekayasa.md) untuk spesifikasi terkait.

## Verifikasi CI P0 — 2026-12-30

**Verifikasi CI P0: PASS. Status audit P0 keseluruhan: PARTIAL**, karena profil aktual dengan checkpoint OLMo 3 SQLite pada perangkat Vulkan target belum dijalankan dan disimpan sebagai bukti.

Bukti CI pada branch `sifo-ai-native-004`, commit `9fb8b5a64f4292d1b3338efe7e3f668a89249636`, run [#2003](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/52672768736):

- Python test suite: **PASS — 623 passed, 2 skipped**.
- Real wgpu Vulkan shader/dispatch smoke: **PASS**.
- OLMo 3 reference parity: **PASS**.

Hasil ini mencatat keberhasilan verifikasi CI dan perbaikan dua fixture tes MatMul. Hasil ini **tidak** diklaim sebagai bukti profil checkpoint aktual atau penerimaan inferensi GPU-resident penuh. Cakupan dan definisi P0 tidak berubah; item yang sudah PASS tidak perlu diuji ulang.
