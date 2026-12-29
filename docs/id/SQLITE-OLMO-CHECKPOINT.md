# Adapter Checkpoint OLMo SQLite — Legacy

SQLiteOLMoCheckpoint membuka model yang sebelumnya diimpor dengan perintah sifo model-import-olmo1b. Adapter membaca konfigurasi OLMo dan tokenizer asli dari SQLite, menyediakan metadata tensor per layer, serta menghasilkan chunk tensor terdekompresi dan terverifikasi tanpa memuat seluruh checkpoint sekaligus.

## Inspeksi

~~~bash
sifo model-info --db ~/.local/share/sifo/models/olmo-1b.sqlite3
~~~

Perintah melaporkan asal-usul upstream, dimensi OLMo, dan jumlah tensor per layer. Adapter legacy ini sengaja melaporkan inference_ready: false: adapter tersebut adalah pembaca checkpoint, bukan implementasi transformer.

## Tokenisasi dari SQLite

Contoh Python:

~~~python
from sifo.storage.model_store import SQLiteModelStore
from sifo.runtime.sqlite_checkpoint import SQLiteOLMoCheckpoint

store = SQLiteModelStore("olmo-1b.sqlite3")
model = SQLiteOLMoCheckpoint(store, "olmo-1b")
token_ids = model.encode("Hello from SIFO")
text = model.decode(token_ids)
~~~

Pasang tokenizers melalui extra import yang ada. Tokenizer dimuat dari tokenizer.json yang sudah diimpor; tidak dilakukan unduhan jaringan.

## Batas eksekusi

Adapter legacy ini tidak menerapkan attention OLMo, perilaku positional encoding, normalisasi, MLP, proyeksi logits, sampling, KV cache, atau dispatch Vulkan. Jangan membuka endpoint generasi atau mengklaim generasi teks sebelum operator tersebut diterapkan terhadap konfigurasi tepat dan divalidasi dengan implementasi referensi.

Komponen ini adalah catatan historis untuk OLMo-1/hf_olmo, bukan jalur model utama OLMo 3. Instalasi Ollama/Vulkan pengguna tidak boleh diubah oleh komponen ini.
