"""Pengujian Goal Completion Rate (GCR).  python pengujian/4_gcr.py"""
from _common import DATA, engine, save
eng = engine(); rows = []
for kat, q, exp in DATA['gcr']:
    r = eng.get_response(q); ids = [d['id'] for d in r['retrieved_docs']]
    if kat == 'luar_cakupan': auto = 'Tercapai' if r['status'] == 'no_match' else 'PERIKSA (menjawab, mungkin halusinasi)'
    else: auto = 'Tercapai' if r['status'] == 'success' and set(exp) & set(ids) else 'PERIKSA'
    rows.append([kat, q, r['status'], ', '.join(ids), r['answer'], auto, ''])
save('gcr.csv', ['Kategori', 'Pertanyaan', 'Status', 'Dokumen', 'Jawaban', 'Goal (otomatis)', 'Goal (manual final)'], rows, 'GOAL COMPLETION RATE')
for k in ('dalam_kb', 'luar_cakupan', 'ambigu'):
    sub = [r for r in rows if r[0] == k]
    print(f'{k}: {sum(r[5] == "Tercapai" for r in sub)}/{len(sub)} (draf otomatis)')
print('Finalkan kolom "Goal (manual final)" secara manual, lalu hitung GCR = tercapai / 20 x 100%.')
