"""Pengujian Cosine Similarity.  python pengujian/1_cosine.py
Dataset: dataset_cosine.csv (threshold, pertanyaan) - 50 pertanyaan per level.
"""
from _common import ALASAN, DATA, engine, label_threshold, save

print('Memuat engine... (run pertama meng-embed KB, bisa beberapa menit)', flush=True)
eng = engine()
print('Engine siap.', flush=True)
rows, lolos, total = [], {}, {}
N = len(DATA['cosine'])
for n, (th, q, _) in enumerate(DATA['cosine'], 1):
    top = eng.search(q, limit=3)
    s = top[0]['semantic_score']; ids = [d['id'] for d in top]
    ok = s >= th
    print(f'[{n}/{N}] {th:.2f} | {s:.4f} | {q}', flush=True)
    lolos[th] = lolos.get(th, 0) + ok
    total[th] = total.get(th, 0) + 1
    rows.append([f'{th:.2f}', label_threshold(th), q, f'{s:.4f}', ', '.join(map(str, ids)), 'Lolos' if ok else 'Tidak'])
save('cosine.csv', ['Threshold', 'Kategori Threshold', 'Pertanyaan', 'Skor Cosine', 'Dokumen top-3', 'Lolos'], rows, 'COSINE SIMILARITY')
print('Lolos per level:', {f'{k:.2f}': f'{v}/{total[k]}' for k, v in sorted(lolos.items())})
print('Kategori per level:')
for k in sorted(total):
    print(f'  {k:.2f} -> {label_threshold(k)}: {ALASAN[label_threshold(k)]}')
if len(set(total.values())) > 1: print('PERINGATAN: jumlah pertanyaan tiap level tidak sama:', total)

oos = []
for item in DATA['gcr']:
    k, q = item[0], item[1]  # elemen lain (jika ada) diabaikan
    if k == 'luar_cakupan':
        t = eng.search(q, limit=1)[0]
        oos.append([q, f"{t['semantic_score']:.4f}", t['id'], 'Ya' if t['semantic_score'] >= 0.5 else 'Tidak'])
save('cosine_luar_cakupan.csv', ['Pertanyaan luar cakupan', 'Skor tertinggi', 'Dokumen', '>=0,50?'], oos, 'DATA JUSTIFIKASI THRESHOLD 0,5 (soal luar cakupan)')
print('Catatan: "Lolos" memakai cosine murni; sistem asli juga memakai lexical floor & number match.')
