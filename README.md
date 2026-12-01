# Chatbot SMK Taruna Warmadewa (RAG + Fonnte)

WhatsApp (Fonnte) -> Flask webhook -> RAG (embedding + LLM via aivene) -> balasan.

## Peta File (navigasi)
```
.
├── app_fonnte.py          # titik masuk: server Flask + webhook + /test + /stats
├── fonnte_handler.py      # kirim/terima pesan WhatsApp via Fonnte
├── rag_engine.py          # inti RAG: embedding, retrieval, threshold, LLM
├── smalltalk.py           # sapaan/basa-basi (tanpa API)
├── memory.py              # riwayat percakapan singkat per pengguna
├── security.py            # secret, masking nomor, rate limit, dedupe
├── chat_cli.py            # tes chatbot di terminal
├── kb_manager.py          # CRUD knowledge base + versioning
├── admin_kb.py            # route dashboard admin (/admin/*)
├── unanswered.py          # pertanyaan "belum terjawab" dari log
├── knowledge_base_smk_taruna_warmadewa.csv   # data KB (9 kolom)
├── templates/             # admin_kb.html, admin_login.html
├── static/admin/          # admin.css, admin.js, icons.js, fonts/
├── tests/                 # pytest (offline)
├── pengujian/             # skrip, dataset, dan hasil pengujian skripsi
├── logs/                  # conversations.jsonl
├── .env.example           # contoh konfigurasi
└── requirements.txt
```

### Aplikasi utama
| File | Fungsi | Terhubung ke |
|---|---|---|
| `app_fonnte.py` | Server Flask/waitress, endpoint `/webhook`, `/test`, `/stats`, daftarkan blueprint admin | `fonnte_handler`, `rag_engine`, `memory`, `security`, `admin_kb` |
| `fonnte_handler.py` | Kirim balasan ke WhatsApp lewat API Fonnte | `app_fonnte` |
| `rag_engine.py` | Embedding, skor retrieval, threshold 0.75, prompt LLM, hitung token/biaya | `kb_manager`, `smalltalk`, KB CSV, cache `kb_embeddings_cache.npz` |
| `smalltalk.py` | Balasan langsung untuk sapaan | `rag_engine` |
| `memory.py` | Memori 3 giliran / 30 menit untuk pertanyaan lanjutan | `app_fonnte` |
| `security.py` | Perbandingan aman, masking nomor, rate limit 10/menit, dedupe | `app_fonnte`, `admin_kb` |
| `chat_cli.py` | Uji percakapan tanpa WhatsApp | `rag_engine`, `memory` |

### Knowledge Base & dashboard admin
| File | Fungsi | Terhubung ke |
|---|---|---|
| `knowledge_base_smk_taruna_warmadewa.csv` | Data KB (hanya baris `AKTIF` dipakai chatbot) | `kb_manager`, `rag_engine` |
| `kb_manager.py` | Tambah/edit/nonaktifkan/pulihkan, import/export CSV, backup `.csv.bak` | CSV KB; dipakai `rag_engine` & `admin_kb` |
| `admin_kb.py` | Route + API JSON dashboard (login, CSRF, lokal saja) | `kb_manager`, `rag_engine`, `security`, `unanswered`, `templates/`, `static/admin/` |
| `unanswered.py` | Baca log, ambil status `no_match`, kelompokkan | `logs/conversations.jsonl` |
| `templates/admin_kb.html`, `admin_login.html` | Halaman dashboard & login | `admin_kb` |
| `static/admin/admin.js`, `admin.css`, `icons.js`, `fonts/` | Antarmuka dashboard (tanpa CDN) | `templates/admin_kb.html` |

### Pengujian skripsi (`pengujian/`)
Jalankan dari **root proyek**, mis. `python pengujian/1_cosine.py`.

| File | Pengujian | Dataset | Hasil (`hasil/`) |
|---|---|---|---|
| `1_cosine.py` | Cosine Similarity | `dataset_cosine.csv` | `cosine.csv`, `cosine_luar_cakupan.csv` |
| `2_ground_truth.py` | Ground Truth (juga menyiapkan data RAGAS) | `dataset_uji.csv` (100 soal) | `ground_truth.csv`, `ragas_input.json` |
| `3_ragas.py` | RAGAS (jalankan setelah `2_`) | `ragas_input.json` | `ragas_per_soal.csv` |
| `4_gcr.py` | Goal Completion Rate | `dataset_gcr.csv` (100 soal) | `gcr.csv` |
| `5a_blackbox_batasan.py` | Black box batasan sistem (offline, API dipalsukan) | `dataset_uji.json` | - |
| `5b_blackbox_rag.py` | Black box sistem RAG | `dataset_uji.json` | `blackbox_rag.csv` |
| `cari_pertanyaan.py` | Utilitas: cari pertanyaan uji pada pita skor tertentu | - | - |
| `_common.py` | Pembantu bersama (bukan skrip uji) | `dataset_uji.json` | - |
| `hasil/old_cosine.csv` | Arsip hasil cosine lama (threshold 0.50) | - | - |

### Tes unit (`tests/`)
`test_app.py` (webhook/endpoint), `test_engine.py` (RAG), `test_kb_manager.py` (KB), `test_kb_sync.py` (sinkron embedding), `test_admin.py` (dashboard), `test_security.py` (keamanan); `conftest.py` = fixture bersama.

## Setup
```bash
pip install -r requirements.txt
copy .env.example .env      # isi semua nilai, termasuk WEBHOOK_SECRET
python app_fonnte.py        # server waitress di 127.0.0.1:5000
python chat_cli.py          # tes di terminal tanpa WhatsApp
pytest                      # tes offline (tanpa API)
```

## Fonnte
Webhook URL: `https://<ngrok-url>/webhook?key=<WEBHOOK_SECRET>`

## Endpoint
| Endpoint | Auth |
|---|---|
| `POST /webhook` | `?key=` atau header `X-Webhook-Secret` |
| `POST /test` `{"query": "..."}` | header `X-API-Key` (ADMIN_API_KEY) |
| `GET /stats` | header `X-API-Key` |
| `/admin/*` | login `ADMIN_PASSWORD` (session + CSRF), lokal saja |

## Alur
1. Sapaan/basa-basi -> dibalas langsung (tanpa API).
2. Pesan lanjutan pendek + riwayat (3 giliran, 30 menit) -> ditulis ulang jadi pertanyaan mandiri.
3. Retrieval: skor entri = max cosine(Kategori, Pertanyaan + Variasi) + lexical floor + number match, threshold `SIMILARITY_THRESHOLD` (**0.75**). Tiga entri teratas yang lolos jadi konteks; tidak ada yang lolos -> pesan fallback (status `no_match`).
4. LLM menjawab hanya dari konteks; bila konteks tidak memuat jawaban, LLM membalas "Maaf, saya belum menemukan informasi ..." dan sistem memperlakukannya sebagai fallback (`no_match`). API gagal -> pesan error (status `error`).
5. Token embedding/LLM dan estimasi biaya dihitung per permintaan dan dikembalikan bersama jawaban.

## Parameter utama
| Parameter | Nilai |
|---|---|
| Embedding | `text-embedding-3-large` (aivene), batch 64, retry 3x (1, 2, 4 detik) |
| LLM | `gemini-2.5-flash-lite`, temperature 0,2, max tokens 500, timeout 20 detik + 1 retry |
| Rewrite pertanyaan lanjutan | temperature 0, maks 80 token |
| Threshold | 0.75 (lexical floor = threshold + 0.05) |
| Konteks | 3 entri teratas |
| Rate limit | 10 pesan/menit per nomor |

## Knowledge Base Manager (dashboard admin)
Buka `http://localhost:5000/admin/knowledge-base`, login dengan `ADMIN_PASSWORD` dari `.env`.
Dashboard hanya bisa dibuka lokal; request lewat ngrok (header `X-Forwarded-*`) ditolak.
Tampilan: `templates/admin_kb.html` + `static/admin/{admin.css,admin.js,icons.js,fonts/}` (tanpa CDN, jalan offline).

| Fitur | Keterangan |
|---|---|
| Tambah / Edit | Edit membuat versi baru (Versi+1); versi lama jadi NONAKTIF tapi tetap tersimpan |
| Variasi pertanyaan | Kolom `Variasi` (satu variasi per baris di form, maks 30 per entri; di CSV dipisah tanda garis tegak). Ikut di-embed agar bahasa sehari-hari dikenali tanpa menurunkan threshold |
| Alasan perubahan | Kolom opsional `Alasan` di CSV; tampil di riwayat. Tidak ada "siapa" (lihat batasan) |
| Nonaktifkan / Aktifkan | Soft delete; bisa disertai alasan |
| Riwayat + Bandingkan | Linimasa versi; bandingkan dua versi (diff kata per kata) |
| Pulihkan versi | Isi versi lama disalin jadi versi BARU; riwayat tidak ditulis ulang |
| Cek versi | Dua tab mengedit entri yang sama: yang kedua ditolak (409) dan ditawari muat ulang |
| Uji chatbot | Ketik pertanyaan, lihat entri yang diambil + skor + ambang (opsional dengan jawaban LLM) |
| Belum terjawab | Pertanyaan `no_match` dari `logs/conversations.jsonl`, dikelompokkan; "Tambah ke KB" / "Abaikan" |
| Import CSV | Pratinjau dulu (baru / diperbarui / tidak berubah / error), baru diterapkan |
| Export CSV | Seluruh riwayat |
| Sinkronkan | Embed hanya entri yang berubah (cepat, hemat kuota) |
| Rebuild penuh | Embed ulang semua entri dari nol (memakai kuota API; ada konfirmasi) |

CSV knowledge base kini 9 kolom (termasuk `Variasi`). Teks yang di-embed: Pertanyaan, Variasi, dan Kategori (sekitar 2.122 teks untuk 100 entri dengan 2.012 variasi); Jawaban tidak.
Chatbot hanya memakai baris `AKTIF`. Setiap perubahan otomatis memperbarui engine tanpa restart;
yang di-embed ulang hanya teks yang berubah (cache per-teks di `kb_embeddings_cache.npz`).
Jika API embedding gagal, data tetap tersimpan, engine lama tetap melayani, status cache "Perlu sinkron"
dan bisa diulang lewat tombol Sinkronkan. Cadangan 1 langkah otomatis: `<file>.csv.bak`.

Kategori baru tidak perlu mengubah kode: kata kunci kategori diturunkan otomatis dari pertanyaan di kategori itu
(`derive_expansions` di `rag_engine.py`). `ACRONYM_EXPANSIONS` tetap dipakai untuk kategori bawaan.
Kolom `Alasan` ditambahkan otomatis ke CSV lama pada penyimpanan pertama.

Tes: `pytest` (offline). Pengujian skripsi (Cosine 200 soal, Ground Truth/RAGAS/GCR 100 soal, performa, black box, UAT) memakai threshold 0.75. Tes klik-per-tombol di browser ada di `docs/CATATAN_SKRIPSI.md` (daftar periksa).

## Log
`logs/conversations.jsonl` (rotasi 5 MB x 3). Nomor di-mask; isi pesan tetap tersimpan.
