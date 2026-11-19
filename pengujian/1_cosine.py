"""Pengujian Cosine Similarity.  python pengujian/1_cosine.py"""
from _common import DATA, engine, save
eng = engine()
rows, lolos = [], {}
for th, q, exp in DATA['cosine']:
    top = eng.search(q, limit=3)
    s = top[0]['semantic_score']; ids = [d['id'] for d in top]
    ok = s >= th; lolos[th] = lolos.get(th, 0) + ok
    rows.append([f'{th:.2f}', q, f'{s:.4f}', ', '.join(ids), 'Lolos' if ok else 'Tidak', 'Ya' if set(exp) & set(ids) else 'Tidak'])
save('cosine.csv', ['Threshold', 'Pertanyaan', 'Skor Cosine', 'Dokumen top-3', 'Lolos', 'Dokumen benar di top-3'], rows, 'COSINE SIMILARITY')
print('Lolos per level:', {f'{k:.2f}': f'{v}/5' for k, v in lolos.items()})

oos = []
for k, q, _ in DATA['gcr']:
    if k == 'luar_cakupan':
        t = eng.search(q, limit=1)[0]
        oos.append([q, f"{t['semantic_score']:.4f}", t['id'], 'Ya' if t['semantic_score'] >= 0.5 else 'Tidak'])
save('cosine_luar_cakupan.csv', ['Pertanyaan luar cakupan', 'Skor tertinggi', 'Dokumen', '>=0,50?'], oos, 'DATA JUSTIFIKASI THRESHOLD 0,5 (soal luar cakupan)')
print('Catatan: "Lolos" memakai cosine murni; sistem asli juga memakai lexical floor & number match.')
