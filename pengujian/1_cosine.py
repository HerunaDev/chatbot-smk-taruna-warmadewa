"""Pengujian Cosine Similarity.  python pengujian/1_cosine.py
Dataset: dataset_cosine.csv (threshold, pertanyaan) - 50 pertanyaan per level.
"""
from _common import ALASAN, DATA, engine, label_threshold, save

def kategori_skor(s):  # Tabel 4.13 Kategori Confidence Score
    return 'High Confidence' if s >= 0.85 else 'Medium' if s >= 0.75 else 'Fallback'
KATS = ['High Confidence', 'Medium', 'Fallback']

print('Memuat engine... (run pertama meng-embed KB, bisa beberapa menit)', flush=True)
eng = engine()
print('Engine siap.', flush=True)
rows, lolos, total, kat = [], {}, {}, {}
N = len(DATA['cosine'])
for n, (th, q, _) in enumerate(DATA['cosine'], 1):
    top = eng.search(q, limit=3)
    s = top[0]['semantic_score']; ids = [d['id'] for d in top]
    ok = s >= th
    print(f'[{n}/{N}] {th:.2f} | {s:.4f} | {q}', flush=True)
    lolos[th] = lolos.get(th, 0) + ok
    total[th] = total.get(th, 0) + 1
    ks = kategori_skor(s)
    kat.setdefault(th, dict.fromkeys(KATS, 0))[ks] += 1
    rows.append([f'{th:.2f}', label_threshold(th), q, f'{s:.4f}', ', '.join(map(str, ids)), 'Lolos' if ok else 'Tidak', ks])
save('cosine.csv', ['Threshold', 'Kategori Threshold', 'Pertanyaan', 'Skor Cosine', 'Dokumen top-3', 'Lolos', 'Kategori Skor'], rows, 'COSINE SIMILARITY')
print('Lolos per level:', {f'{k:.2f}': f'{v}/{total[k]}' for k, v in sorted(lolos.items())})
print('Catatan: "Lolos" memakai cosine murni; sistem asli juga memakai lexical floor & number match.')
print('\nRINGKASAN HASIL')
for k in sorted(total):
    print(f'Threshold {k:.2f}: lolos {lolos[k]}/{total[k]} ({lolos[k] / total[k] * 100:.1f}%)')
T, L = sum(total.values()), sum(lolos.values())
print(f'TOTAL: lolos {L}/{T} ({L / T * 100:.1f}%)\n')
print('Kategori per level:')
for k in sorted(total):
    print(f'  {k:.2f} -> {label_threshold(k)}: {ALASAN[label_threshold(k)]}')
if len(set(total.values())) > 1: print('PERINGATAN: jumlah pertanyaan tiap level tidak sama:', total)
