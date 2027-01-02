# Standar Pengujian Browser Nyata dan Integrasi

**Status: WAJIB**  
**Berlaku untuk:** seluruh fitur SIFO yang tampil di browser, Web Chat, integrasi HTTP/API, dan pengujian penerimaan native inference.

Dokumen ini menetapkan bukti minimum sebelum hasil pengujian boleh dinyatakan lulus. Mock, fake executor, pemeriksaan string source code, atau simulasi JavaScript saja bukan pengganti pengujian aplikasi nyata di browser sungguhan.

## 1. Kewajiban browser sungguhan

Setiap fitur yang berinteraksi dengan browser WAJIB memiliki pengujian end-to-end yang menjalankan **Playwright Chromium** dan menguji aplikasi sebenarnya melalui antarmuka yang dilihat pengguna.

Jika relevan, pengujian WAJIB:
- Menjalankan browser Chromium sungguhan melalui Playwright, bukan DOM emulator atau browser mock.
- Menjalankan aplikasi/server SIFO sebenarnya dan membuka origin HTTP aplikasi dari Chromium.
- Berinteraksi melalui UI yang dirender: mengisi input, klik/submit, navigasi, dan mengamati keluaran yang terlihat.
- Memeriksa perilaku yang terlihat pengguna dan perubahan state bermakna, bukan hanya string implementasi atau helper internal.
- Memeriksa loading, sukses, error, pembatalan, serta kondisi race/concurrency yang relevan.
- Memeriksa persistence melalui reload atau lapisan penyimpanan aplikasi sebenarnya (untuk Web Chat, periksa percakapan selesai di localStorage).
- Membersihkan browser context, browser, server, dan child process dengan benar, termasuk ketika pengujian gagal.
- Menyimpan log dan artefak yang dapat ditindaklanjuti saat gagal.

Pengujian yang hanya mengimpor Playwright tetapi melewati Chromium, me-mock browser, atau tidak mengendalikan UI nyata BELUM memenuhi standar ini.

## 2. Lapisan pengujian saling melengkapi, tidak saling menggantikan

| Lapisan | Hal yang dibuktikan | Pendekatan |
| --- | --- | --- |
| Unit | Fungsi/aturan terisolasi bekerja benar | Pengujian cepat; mock/fake diperbolehkan |
| Component/UI | Logika UI dan rendering | DOM/browser nyata ketika perilaku browser diuji |
| Browser E2E | Pengguna dapat menyelesaikan alur aplikasi | Playwright + Chromium sungguhan + aplikasi berjalan |
| Service/API integration | Komponen berkomunikasi melalui antarmuka sebenarnya | Jalankan service nyata dan request HTTP/API |
| Native inference acceptance | Runtime native menghasilkan jawaban model | Native inference SIFO sungguhan dengan model terpilih |
| Backend qualification | Backend yang dinyatakan benar-benar menjalankan workload | Jalankan pada backend/perangkat yang disebut; laporkan fallback software terpisah |

Mock dan fake executor tetap berguna untuk unit test deterministik dan edge case terkontrol. Keduanya boleh menjadi pelengkap, tetapi tidak boleh dilaporkan sebagai bukti integrasi service nyata, inference model nyata, atau kualifikasi hardware/backend.

## 3. Pengujian penerimaan streaming SIFO Web Chat

Pengujian browser Web Chat WAJIB memeriksa seluruh siklus yang terlihat pengguna:

1. Chromium membuka aplikasi SIFO Web Chat yang sedang berjalan.
2. Pengguna mengirim prompt melalui composer yang terlihat.
3. Bubble assistant muncul sebelum token respons pertama diterima.
4. Status menunggu/typing terlihat ketika belum ada token.
5. Teks muncul bertahap ketika chunk stream benar-benar diterima.
6. Jawaban selesai menjadi pesan assistant normal, bukan lagi streaming.
7. Jawaban akhir tersimpan pada percakapan yang benar dan lolos pemeriksaan persistence.
8. Perpindahan percakapan ketika respons aktif tidak memindahkan teks ke percakapan yang salah.
9. Error dan request yang dibatalkan membuat UI konsisten dan dapat dipulihkan.

Gunakan delayed executor deterministik untuk memeriksa timing/race, tetapi WAJIB tetap ada pengujian browser terpisah dengan native inference sungguhan. Lulus pada fake executor saja tidak cukup.

## 4. Native inference sungguhan melalui Chromium

Pengujian native inference WAJIB mencakup alur end-to-end sebenarnya:

Playwright Chromium → SIFO Web Chat → native SIFO HTTP server → Ollama-compatible API → SIFO native inference → model/backend terpilih

Pengujian WAJIB:
- Menjalankan native SIFO server dengan model database/checkpoint yang dituju.
- Memilih dan melaporkan backend secara eksplisit (misalnya Vulkan atau CPU).
- Memeriksa readiness server dan identitas backend sebelum mengirim prompt.
- Mengirim prompt dari Chromium melalui UI Web Chat, bukan menggantinya dengan pemanggilan inference API langsung.
- Memastikan jawaban hasil model yang tidak kosong tampil di bubble assistant.
- Memastikan stream selesai dan jawaban tersimpan.
- Gagal jika server gagal start, model tidak tersedia, backend salah, jawaban kosong/tidak valid, timeout, atau terjadi error browser.
- Menyimpan log server, status backend/runtime, identitas model, output pengujian, dan profil terkait sebagai artefak CI.

Native test yang di-skip BUKAN pengujian lulus. CPU fallback BUKAN kualifikasi Vulkan. Jika GPU/backend yang dituju tidak tersedia, laporkan BLOCKED atau BELUM TERKUALIFIKASI; jangan menyebut fallback sebagai keberhasilan.

## 5. Kewajiban CI

Workflow CI untuk perubahan yang memengaruhi browser WAJIB:
- Menginstal Playwright dan Chromium secara eksplisit (contoh: python -m playwright install --with-deps chromium).
- Menjalankan pengujian Chromium nyata pada commit yang sedang diuji.
- Tidak checkout branch lain atau revisi base lama untuk acceptance.
- Menjalankan dan memeriksa readiness service sebenarnya sebelum browser test.
- Menggunakan timeout startup/test yang terbatas; tampilkan log server jika gagal.
- Menghentikan service pada langkah cleanup always().
- Mengunggah test report, browser diagnostics jika tersedia, log server, status backend/model, dan artefak inference meskipun pengujian gagal.
- Menampilkan acceptance check wajib sebagai status CI yang harus lulus sebelum merge.

## 6. Format bukti dan pelaporan

Setiap laporan acceptance WAJIB mencantumkan:
- Repository, branch, commit SHA, URL workflow/run, dan perintah pengujian.
- Nama/versi browser dan versi Playwright.
- URL aplikasi/server dan hasil readiness service.
- Identitas model serta sumber/database/checkpoint model.
- Backend/perangkat yang benar-benar digunakan; bedakan eksekusi hardware dari software fallback.
- Nama test dan status pass/fail/skip yang tepat.
- Log/artefak terkait dan detail kegagalan.
- Apakah jawaban benar-benar tampil secara streaming dan tersimpan.

Gunakan arti status berikut:
- **PASS:** pengujian nyata yang diwajibkan telah dijalankan dan semua assertion lulus.
- **FAIL:** pengujian dijalankan tetapi assertion atau langkah runtime gagal.
- **BLOCKED:** pengujian tidak dapat dijalankan karena dependency, perangkat, model, atau service wajib tidak tersedia.
- **SKIPPED:** pengujian tidak dieksekusi. Status ini tidak pernah sama dengan PASS.

Jangan menyatakan workflow, native inference, eksekusi Vulkan, rendering browser, atau persistence berhasil hanya berdasarkan run queued/pending, fake executor, unit test, atau health check server yang sukses.

## 7. Gerbang merge

Untuk perubahan yang memengaruhi perilaku browser, merge DILARANG sebelum real Chromium E2E test lulus pada commit head PR yang persis sama. Untuk klaim native inference/backend, pengujian acceptance model/backend nyata yang sesuai juga WAJIB lulus pada commit tersebut.

Pertahankan branch dasar tanpa perubahan langsung. Kerjakan dan validasi pada branch fitur. Jangan merge ketika pemeriksaan wajib masih pending, queued, skipped, blocked, atau gagal.

## 8. Referensi pengujian Web Chat saat ini

Pekerjaan Web Chat saat ini menggunakan:
- `tests/webchat_browser_e2e.py` — cakupan Playwright Chromium deterministik untuk streaming, isolasi percakapan, status direct search, penyelesaian stream cepat, dan timeout startup tanpa acknowledgement.
- `tests/real_native_webchat_acceptance.py` — inferensi native Vulkan nyata melalui Chromium, termasuk lifecycle/restart/reload layanan.
- `tests/test_webchat_ui.py` — kontrak UI dan pengujian regresi pendukung.
- .github/workflows/ci.yml — setup CI standar dan browser test.
- .github/workflows/real-vulkan-chat.yml — acceptance nyata OLMo 3/Vulkan sampai Chromium.

Ini adalah cakupan referensi untuk perubahan saat ini, bukan alasan untuk menghilangkan cakupan browser nyata yang setara pada fitur browser di masa depan.

### Catatan CI master terverifikasi — #2693

Catatan berikut terikat pada commit master yang persis sama dan tidak boleh digeneralisasi ke commit atau workflow lain:

- **Repository:** `realsifocopypaste333/sifo-ai-model`
- **Branch / commit:** `master` / `34a3b59820ab2789fb587f1ce599e5e108064054`
- **Workflow run:** [SIFO checks #2693](https://github.com/realsifocopypaste333/sifo-ai-model/actions/runs/53303296063)
- **Hasil:** 4 job selesai dengan sukses: Python, OLMo 3 reference parity, Vulkan runtime smoke, dan Chromium Web Chat frontend E2E.

**Yang dibuktikan dan tidak dibuktikan oleh run ini:**

- Job Python menyelesaikan test suite repository beserta langkah validasi/lint yang tercantum.
- OLMo 3 reference parity membandingkan native CPU graph dengan referensi Transformers; ini bukan acceptance Web Chat dengan model nyata.
- Job Vulkan smoke memasang driver Vulkan software Mesa dan secara eksplisit mengizinkan eksekusi software. Ini membuktikan jalur shader/dispatch Vulkan yang diuji berjalan pada backend CI tersebut; ini **bukan** kualifikasi GPU AMD fisik atau bukti akselerasi hardware.
- `tests/webchat_browser_e2e.py` menjalankan Chromium dan menguji `WEB_CHAT_HTML` produksi terhadap fixture HTTP deterministik dengan respons canned. Ini merupakan regresi rendering browser nyata, tetapi **tidak** menjalankan server SIFO penuh atau inferensi OLMo nyata.
- Workflow terpisah `.github/workflows/real-vulkan-chat.yml` menjalankan inferensi OLMo 3 Vulkan nyata dan acceptance Web Chat melalui Chromium. Trigger push dan pull request otomatisnya dibatasi ke branch `sifo-ai-native-004`; workflow juga dapat dijalankan melalui `workflow_dispatch`. Workflow ini **bukan** bagian dari CI master #2693 dan tidak otomatis dipicu oleh push atau pull request yang menargetkan `master`.

Karena itu, laporkan #2693 sebagai **4/4 job CI lulus**, dengan cakupan di atas. Jangan menyebutnya bukti acceptance Web Chat produksi + model nyata secara penuh atau kualifikasi GPU fisik. Periksa run dan artefak workflow khusus sebelum membuat klaim tersebut.

## 9. PR #39 — catatan regresi visibilitas runtime acknowledgement

**Repository:** `realsifocopypaste333/sifo-ai-model`  
**Branch tujuan:** `sifo-ai-native-004`  
**Branch sumber:** `fix/render-respects-runtime-ack`  
**Pull request:** [#39](https://github.com/realsifocopypaste333/sifo-ai-model/pull/39)  
**Merge commit:** `4b8efb44350efe1f494f5f5a379bdbe100e395a3`  
**Status merge:** MERGED (2027-01-01).

Perubahan yang di-merge memperbaiki guard visibilitas panel aktivitas native pada tingkat render. Selama request native masih berjalan tetapi runtime belum memberikan acknowledgement, proses render tidak boleh menampilkan kembali panel `Starting AI`. Aktivitas native yang telah mendapat acknowledgement boleh terlihat pada percakapan aktif. Aktivitas direct search tetap independen karena memiliki lifecycle provider sendiri. Saat proses selesai, cleanup menghapus identitas panel dan menyembunyikan panel.

PR ini memuat assertion kontrak UI dan cakupan regresi browser Chromium untuk startup tanpa acknowledgement setelah render, aktivitas yang telah di-acknowledge, request tanpa acknowledgement yang gagal, visibilitas direct search, perpindahan percakapan, serta kondisi stream cepat yang mendahului status poll. Catatan verifikasi lokal PR melaporkan **5 lulus, 0 gagal** menggunakan Chromium 144.0.7559.96 dan Playwright Python pada commit `6da2d45ee9f0572a69ae2831183f8e2a1e22db7d`.

**Batas bukti:** catatan lokal tersebut merupakan harness regresi Chromium terfokus yang menggunakan kondisi visibilitas produksi. Catatan itu bukan bukti bahwa server SIFO penuh dijalankan, inferensi model nyata diuji, atau kualifikasi backend Vulkan/GPU fisik lulus. Diskusi PR juga mencatat HTTP 429 akibat rate limit infrastruktur pada satu workflow no-Vulkan sebelum assertion fail-closed tercapai. Kegagalan tersebut tidak boleh diubah menjadi PASS produk. Periksa run dan artefak GitHub Actions yang tepat sebelum membuat klaim status CI.

Merge membuktikan perubahan kode PR #39 telah masuk ke branch tujuan pada merge commit tersebut. Merge ini tidak menghapus gerbang terpisah untuk full-application browser E2E, native inference, kualifikasi Vulkan software/fisik, atau pengujian performa yang dijelaskan di atas.
