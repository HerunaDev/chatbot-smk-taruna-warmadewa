"""Pengujian Ground Truth (juga menyiapkan data untuk RAGAS).  python pengujian/2_ground_truth.py
Dataset: pengujian/dataset_uji.csv (100 soal), dibaca langsung (tanpa DATA dari _common)."""
import csv, json, os, sys
os.environ['SIMILARITY_THRESHOLD'] = '0.75'  # batas cosine similarity pengujian (menimpa default 0.5)
from _common import OUT, engine, save
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dataset_uji.csv')
if not os.path.exists(SRC): sys.exit(f'dataset_uji.csv tidak ditemukan di {SRC}')
with open(SRC, encoding='utf-8-sig', newline='') as f:
    GT = [(r['Kategori'], r['Pertanyaan'], r['Ground_Truth'], [r['ID_KB'].strip().zfill(3)]) for r in csv.DictReader(f)]
print(f'Dataset: {SRC} ({len(GT)} soal)')
eng = engine()
print(f'Threshold: {eng.threshold}')
rows, ragas = [], []
for i, (kat, q, truth, ids) in enumerate(GT, 1):
    kid = ids[0]
    docs = eng.retrieve(q)
    ans = eng.generate(q, docs) if docs else None
    r = eng.get_response(q)
    got = [x['id'] for x in r['retrieved_docs']]
    rows.append([kat, q, r['answer'], truth, '', r['status'], ', '.join(got),
                 kid, 'Ya' if kid in got else 'Tidak', r['top_similarity']])
    ragas.append({'user_input': q, 'response': ans or r['answer'], 'reference': truth,
                  'retrieved_contexts': [f"Pertanyaan: {x['pertanyaan']}\nJawaban: {x['jawaban']}" for x in docs]})
    print(f'[{i}/{len(GT)}] {r["status"]} | harapan {kid} | hit={kid in got} | skor={r["top_similarity"]}')
save('ground_truth.csv', ['Kategori', 'Pertanyaan', 'Jawaban Chatbot', 'Ground Truth', 'Relevansi (isi manual: Sesuai/Tidak)',
                          'Status', 'Dokumen', 'ID KB Harapan', 'Dokumen Harapan Terambil', 'Skor Tertinggi'], rows, 'GROUND TRUTH')
json.dump(ragas, open(os.path.join(OUT, 'ragas_input.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'Hit retrieval: {sum(r[-2] == "Ya" for r in rows)}/{len(rows)} | success: {sum(r[5] == "success" for r in rows)}/{len(rows)}')
print('Soal gagal (hit=Tidak / skor < threshold):', [i for i, r in enumerate(rows, 1) if r[-2] != 'Ya'])
print('Isi kolom Relevansi secara manual. ragas_input.json siap untuk 3_ragas.py')
