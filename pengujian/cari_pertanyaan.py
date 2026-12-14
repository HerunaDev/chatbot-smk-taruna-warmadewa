"""Cari pertanyaan uji dengan skor cosine di pita tertentu (mis. tepat di atas threshold 0,5).

  python pengujian/3_cari_pertanyaan.py                   # pita 0,50-0,55, 50 pertanyaan
  python pengujian/3_cari_pertanyaan.py 0.50 0.55 50      # rendah, tinggi, jumlah

Cara kerja: LLM membuat kandidat pertanyaan yang makin jauh dari pertanyaan KB, lalu tiap kandidat
diukur dengan engine yang SAMA (embedding + semantic_score top-1, seperti 1_cosine.py).
Hanya kandidat dengan skor di dalam pita yang disimpan. Hasil: hasil/dataset_cosine_<th>.csv
"""
import csv, json, os, re, sys
from _common import HERE, OUT, engine

LOW = float(sys.argv[1]) if len(sys.argv) > 1 else 0.50
HIGH = float(sys.argv[2]) if len(sys.argv) > 2 else 0.55
N = int(sys.argv[3]) if len(sys.argv) > 3 else 50
PER_SRC = 2      # maksimal pertanyaan per dokumen sumber (agar tersebar)
K = 10           # kandidat per panggilan LLM
INBAND = lambda s: LOW <= s < HIGH or (HIGH >= 1.0 and s >= 0.9999)  # HIGH=1.00 ikut menerima skor 1.0

eng = engine()
kb = eng.kb[['ID', 'Pertanyaan']].values.tolist()
PROMPT = """Kamu membantu membuat data uji chatbot sekolah SMK Taruna Warmadewa (jurusan DKV dan Perhotelan).
Pertanyaan acuan: "{q}"
Buat {k} pertanyaan bahasa Indonesia yang ISINYA MAKIN JAUH dari pertanyaan acuan, berurutan:
dari yang masih mirip topiknya, sampai yang hanya berhubungan samar (masih seputar sekolah/pendidikan/kerja).
Jangan menyalin kalimat acuan. Satu pertanyaan per elemen. Balas HANYA JSON array of string."""


def kandidat(q):
    r = eng.client.chat.completions.create(
        model=eng.generation_model, temperature=0.9,
        messages=[{'role': 'user', 'content': PROMPT.format(q=q, k=K)}])
    txt = re.sub(r'^```(?:json)?|```$', '', r.choices[0].message.content.strip(), flags=re.M).strip()
    return [x.strip() for x in json.loads(txt) if isinstance(x, str) and x.strip()]


hasil, seen, cnt = [], set(), {}
for rnd in range(3):                       # sampai 3 putaran bila belum cukup
    for kid, kq in kb:
        if len(hasil) >= N: break
        if cnt.get(kid, 0) >= PER_SRC: continue
        try: cands = kandidat(kq)
        except Exception as e: print('skip', kid, e); continue
        for c in cands:
            if c.lower() in seen or cnt.get(kid, 0) >= PER_SRC: continue
            seen.add(c.lower())
            s = eng.search(c, limit=1)[0]['semantic_score']
            print(f'[{len(hasil)}/{N}] {s:.4f} {"OK " if INBAND(s) else "-- "} {c}', flush=True)
            if INBAND(s):
                hasil.append((c, str(kid).zfill(3), s)); cnt[kid] = cnt.get(kid, 0) + 1
            if len(hasil) >= N: break
    if len(hasil) >= N: break

name = f'dataset_cosine_{LOW:.2f}.csv'
with open(os.path.join(OUT, name), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f); w.writerow(['threshold', 'pertanyaan', 'id_benar', 'skor_sebelumnya'])
    for c, kid, s in hasil: w.writerow([f'{LOW:.2f}', c, kid, round(s, 4)])
print(f'\nTerkumpul {len(hasil)}/{N} pertanyaan di pita {LOW:.2f}-{HIGH:.2f} -> hasil/{name}')
if len(hasil) < N: print('Kurang? jalankan lagi, atau lebarkan pita / naikkan PER_SRC.')
