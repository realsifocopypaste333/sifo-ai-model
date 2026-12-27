# Kebijakan Keamanan

## Pengaturan bawaan

- Eksekusi shell tidak diizinkan secara default.
- Operasi destruktif pada filesystem atau Git tidak boleh dijalankan tanpa persetujuan eksplisit.
- Adapter tool wajib mendeklarasikan izin, memvalidasi argumen, menerapkan batas waktu, dan mencatat peristiwa audit.
- Rahasia dan kredensial harus tetap berada di luar repositori.
- Pemeriksaan Ollama bersifat hanya-baca; SIFO tidak boleh memasang, membangun ulang, memulai ulang, atau menulis ulang pengaturan Ollama/Vulkan secara otomatis.

## Pelaporan

Laporkan kerentanan secara privat kepada pemilik repositori. Sertakan versi yang terdampak, dampak, dan reproduksi minimal. Jangan mempublikasikan rahasia atau data pribadi dalam issue.
