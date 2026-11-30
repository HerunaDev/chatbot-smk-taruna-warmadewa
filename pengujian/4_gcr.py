"""Pengujian Goal Completion Rate (GCR) - 100 soal (50 dalam KB, 25 luar cakupan, 25 ambigu).
python pengujian/4_gcr.py   (dataset: pengujian/dataset_gcr.csv)"""
from _common import DATA, engine, save
import os
assert os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dataset_gcr.csv')), 'dataset_gcr.csv tidak ada di folder pengujian/'
eng = engine(); rows = []
for kat, sub, q, exp in DATA['gcr']:
    r = eng.get_response(q); ids = [d['id'] for d in r['retrieved_docs']]
    if kat == 'luar_cakupan': auto = 'Tercapai' if r['status'] == 'no_match' else 'PERIKSA (menjawab, mungkin halusinasi)'
    else: auto = 'Tercapai' if r['status'] == 'success' and set(exp) & set(ids) else 'PERIKSA'
    rows.append([kat, sub, q, ', '.join(exp), r['status'], ', '.join(ids), r['answer'], auto, ''])
save('gcr.csv', ['Kategori', 'Sub', 'Pertanyaan', 'ID Harapan', 'Status', 'Dokumen', 'Jawaban', 'Goal (otomatis)', 'Goal (manual final)'], rows, 'GOAL COMPLETION RATE')
for k in ('dalam_kb', 'luar_cakupan', 'ambigu'):
    sub = [r for r in rows if r[0] == k]
    print(f'{k}: {sum(r[7] == "Tercapai" for r in sub)}/{len(sub)} (draf otomatis, target >= 80%)')
print(f'Total draf otomatis: {sum(r[7] == "Tercapai" for r in rows)}/{len(rows)}')
print('Finalkan kolom "Goal (manual final)" secara manual, lalu hitung GCR = tercapai / 100 x 100%.')
