# Operasional

## First run yang aman

~~~bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
sifo init
sifo doctor
sifo db-check
sifo ollama status
~~~

Perintah ini tidak mengubah instalasi Ollama atau konfigurasi Vulkan yang sudah ada.

## Kebersihan Git

Jangan commit .venv, file SQLite runtime, rahasia, bobot model, cache Hugging Face, atau artefak unduhan. Periksa git status --short sebelum setiap commit.

## Pengujian

~~~bash
ruff check .
pytest -q
~~~

Catatan operasional ini adalah panduan ringkas. Untuk installer yang sekarang digunakan pengguna akhir, rujuk [Wiki Instalasi dan Operasional](../../wiki/id/03-Instalasi-dan-Operasional.md).
