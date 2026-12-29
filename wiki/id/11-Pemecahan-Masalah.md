# Pemecahan Masalah

> **Kebijakan backend inferensi wajib:** Jika tersedia GPU fisik dengan adapter komputasi Vulkan yang berfungsi, inferensi SIFO WAJIB menggunakan Vulkan. CPU hanya boleh menjalankan inferensi model jika tidak ada GPU fisik kompatibel Vulkan. VRAM rendah, kegagalan admission cache/alokasi, operator yang belum didukung, hasil benchmark, atau error runtime bukan alasan untuk diam-diam memindahkan komputasi model ke CPU: hentikan dengan diagnostik yang jelas. CPU tetap boleh menangani I/O SQLite/file, staging RAM host yang dibatasi, tokenisasi/alur kontrol, dan pengujian referensi CPU. Jalur CPU-only adalah fallback kompatibilitas perangkat keras, bukan backend setara atau default.

## Installer menyatakan ruang disk tidak cukup

Installer mengukur filesystem yang memuat direktori data SIFO, bukan hanya direktori tempat repositori di-clone.

Installer menyisihkan ruang untuk unduhan yang belum selesai, perakitan basis data SQLite, cadangan 2 GiB untuk Python/file sementara, dan margin keamanan. Bagian unduhan dan basis data hasil perakitan berada bersamaan untuk sementara, sehingga kebutuhan ruang puncak dapat jauh lebih besar daripada ukuran akhir basis data.

Periksa filesystem target:

~~~bash
df -h "$HOME/.local/share"
df -B1 --output=avail "$HOME/.local/share" | tail -n 1
~~~

Kosongkan ruang pada filesystem instalasi yang sebenarnya, lalu jalankan kembali installer.

## Unduhan sebelumnya terputus

Jalankan kembali installer dari direktori repositori:

~~~bash
./install.sh
~~~

Pengunduh menggunakan file parsial yang dapat dilanjutkan. Bagian yang valid akan digunakan kembali; setiap bagian diperiksa terhadap ukuran dan metadata SHA-256 yang diterbitkan. Jangan mengganti nama, mengedit, atau menggabungkan sendiri bagian bernomor tersebut.

Jika verifikasi gagal, simpan keluaran installer dan direktori bagian unduhan untuk diagnosis.

## Python terlalu lama atau dukungan venv tidak tersedia

Periksa versi:

~~~bash
python3 --version
~~~

Target installer yang didukung membutuhkan Python 3.11 atau lebih baru. Pada Debian, pasang paket Python venv dan pip yang sesuai dengan apt, lalu ulangi installer sebagai pengguna biasa.

## Browser tidak terbuka

Setelah verifikasi model berhasil, installer meminta browser bawaan desktop membuka URL SIFO lokal.

Buka alamat ini secara manual di komputer yang sama:

http://127.0.0.1:11435/

Terminal headless tidak memiliki sesi browser grafis, sehingga installer hanya menampilkan URL. SIFO tidak otomatis membuat sesi browser di komputer lain.

## Halaman web tidak dapat terhubung

Periksa proses dan kesiapan HTTP:

~~~bash
sifo-status
curl http://127.0.0.1:11435/api/version
~~~

Jika layanan berhenti, jalankan sifo-start. Periksa log dengan sifo-logs. Jika proses lain menggunakan port tersebut, pilih port SIFO lain melalui pengaturan environment yang didukung, misalnya:

~~~bash
SIFO_PORT=11436 sifo-start
~~~

Gunakan URL lokal yang sesuai dengan port pilihan.

## Vulkan tidak tersedia

Mode auto wajib memilih Vulkan setiap kali GPU fisik kompatibel Vulkan tersedia. Inferensi model CPU hanya diizinkan jika GPU Vulkan kompatibel tidak ada. Jika GPU terdeteksi tetapi inisialisasi, admission memori, atau operator wajib gagal, SIFO harus berhenti dengan error yang jelas, bukan beralih ke CPU.

Pada Debian, diagnostik yang terdokumentasi:

~~~bash
sudo apt install -y libvulkan1 mesa-vulkan-drivers vulkan-tools
vulkaninfo --summary
~~~

Driver yang tepat bergantung pada GPU dan sistem. Jangan memasang paket driver secara acak atau mengganti stack GPU yang berfungsi tanpa memeriksa dokumentasi perangkat dan distribusi.

Untuk mewajibkan Vulkan dan gagal jika tidak tersedia:

~~~bash
SIFO_BACKEND=vulkan sifo-start
~~~

Cakupan operator Vulkan dan graf GPU-resident masih diselesaikan. Operator yang belum tersedia harus dianggap penghambat pada hardware Vulkan; operator tersebut tidak boleh diam-diam dijalankan di CPU.

## Pencarian web atau media langsung menghasilkan kesalahan

Pencarian memerlukan akses internet keluar. Periksa DNS, proxy/firewall, dan ketersediaan penyedia. Penyedia eksternal dapat membatasi frekuensi permintaan atau mengubah antarmukanya.

SIFO sengaja menampilkan kegagalan penyedia, bukan mengganti pencarian yang gagal secara diam-diam dengan tautan hasil buatan model. Coba lagi nanti atau buka sumber/penyedia secara langsung.

## Situs tidak dapat dibuka di dalam chat

Sebagian situs menolak tampilan tertanam, memerlukan autentikasi, mengandalkan JavaScript yang tidak tersedia di pratinjau, atau menetapkan kebijakan frame yang ketat. Gunakan tautan sumber asli di browser biasa. SIFO tidak melewati pembatasan ini.

## Saya menghapus SIFO—apakah model ikut terhapus?

Perintah uninstall standar mempertahankan basis data model SQLite. Opsi destruktif uninstall dengan --purge menghapus direktori data SIFO dan basis data model setelah konfirmasi. Jangan gunakan purge kecuali penghapusan tersebut memang disengaja.

## Informasi untuk laporan bug

Sertakan:
- branch dan commit, jika diketahui;
- distribusi dan versi Linux;
- versi Python;
- perintah atau tindakan pengguna yang tepat;
- keluaran terminal/log yang relevan;
- apakah kegagalan dapat diulang.

Hapus token, kata sandi, kunci privat, dan data pribadi sebelum membagikan log. Lihat [Kebijakan Keamanan](../../SECURITY.md).
