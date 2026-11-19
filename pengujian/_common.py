"""Pembantu bersama (bukan skrip uji). Jalankan skrip dari ROOT proyek chatbot."""
import csv, json, os, sys
sys.path.insert(0, os.getcwd())
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'hasil'); os.makedirs(OUT, exist_ok=True)
DATA = json.load(open(os.path.join(HERE, 'dataset_uji.json'), encoding='utf-8'))

def engine():
    from rag_engine import RAGEngine
    return RAGEngine(os.getenv('KNOWLEDGE_BASE_PATH', 'knowledge_base_smk_taruna_warmadewa.csv'))

def save(name, header, rows, judul=''):
    with open(os.path.join(OUT, name), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
    print(f'\n{judul}\n| ' + ' | '.join(header) + ' |\n|' + '---|' * len(header))
    for r in rows: print('| ' + ' | '.join(str(x).replace('\n', ' ') for x in r) + ' |')
    print(f'\nTersimpan: pengujian/hasil/{name}')
