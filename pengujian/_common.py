"""Pembantu bersama (bukan skrip uji). Jalankan skrip dari ROOT proyek chatbot."""
import csv, json, os, sys
sys.path.insert(0, os.getcwd())
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'hasil'); os.makedirs(OUT, exist_ok=True)
DATA = json.load(open(os.path.join(HERE, 'dataset_uji.json'), encoding='utf-8'))

PER_LEVEL = 100  # jumlah pertanyaan per level threshold cosine
norm = lambda x: str(x).strip().lstrip('0')  # '001' == 1 == '1'


def load_cosine(name='dataset_cosine.csv'):
    """Baca dataset cosine: kolom threshold, pertanyaan, id_benar -> [(th, q, [id])].
    Toleran terhadap baris yang dibungkus tanda kutip penuh (sering terjadi setelah edit di Excel)."""
    with open(os.path.join(HERE, name), encoding='utf-8-sig', newline='') as f:
        lines = [(l[1:-1].replace('""', '"') if l.startswith('"') and l.endswith('"') else l)
                 for l in f.read().splitlines() if l.strip()]
    return [(float(r['threshold']), r['pertanyaan'], [r.get('id_benar', '')]) for r in csv.DictReader(lines)]


# dataset_cosine.csv menggantikan DATA['cosine'] dari dataset_uji.json (kunci lain, mis. 'gcr', tetap)
if os.path.exists(os.path.join(HERE, 'dataset_cosine.csv')):
    DATA['cosine'] = load_cosine()


def load_gcr(name='dataset_gcr.csv'):
    """Baca dataset GCR: kolom Kategori, Sub, Pertanyaan, ID_Harapan (dipisah ';') -> [(kat, sub, q, [id])]."""
    with open(os.path.join(HERE, name), encoding='utf-8-sig', newline='') as f:
        return [(r['Kategori'], r['Sub'], r['Pertanyaan'], [x for x in r['ID_Harapan'].split(';') if x])
                for r in csv.DictReader(f)]


# dataset_gcr.csv (100 soal) menggantikan DATA['gcr'] dari dataset_uji.json
if os.path.exists(os.path.join(HERE, 'dataset_gcr.csv')):
    DATA['gcr'] = load_gcr()


# Kategori threshold skor cosine; ubah batas di sini bila dosen menetapkan angka lain
BATAS = [(0.85, 'High Confidence Threshold'), (0.75, 'Medium Threshold')]
def kategori(skor):
    for batas, label in BATAS:
        if skor >= batas:
            return label
    return 'Fallback Threshold'  # di bawah threshold sistem (0,75)
ALASAN = {
    'High Confidence Threshold': 'skor >= 0,85: chatbot sangat yakin pertanyaan cocok dengan dokumen KB, jawaban langsung diberikan tanpa keraguan.',
    'Medium Threshold': 'skor 0,75-0,849: lolos threshold sistem (0,75) sehingga jawaban diberikan, tetapi keyakinan lebih rendah dan dokumen pesaing bisa berdekatan.',
    'Fallback Threshold': 'skor < 0,75: keyakinan tidak cukup (di bawah threshold sistem), chatbot memberi jawaban fallback / gagal paham.',
}
label_threshold = lambda th: kategori(th)  # 0.75 & 0.80 -> Medium, 0.85 -> High Confidence


def engine():
    from rag_engine import RAGEngine
    return RAGEngine(os.getenv('KNOWLEDGE_BASE_PATH', 'knowledge_base_smk_taruna_warmadewa.csv'))

def save(name, header, rows, judul=''):
    with open(os.path.join(OUT, name), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
    print(f'\n{judul}\n| ' + ' | '.join(header) + ' |\n|' + '---|' * len(header))
    for r in rows: print('| ' + ' | '.join(str(x).replace('\n', ' ') for x in r) + ' |')
    print(f'\nTersimpan: pengujian/hasil/{name}')
