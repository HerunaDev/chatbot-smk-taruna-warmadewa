"""Black box batasan sistem (Tabel 4.23). Offline: API embedding/LLM dan Fonnte dipalsukan.
Jalankan dari folder proyek chatbot:  python pengujian/5a_blackbox_batasan.py
"""
import json, os, sys, tempfile, types

ROOT = os.getcwd()
sys.path.insert(0, ROOT)
try:
    import openai  # noqa
except ImportError:  # hanya untuk lingkungan tanpa paket openai (engine memakai client palsu)
    m = types.ModuleType('openai'); m.OpenAI = object; sys.modules['openai'] = m

import numpy as np, zlib
from types import SimpleNamespace

SECRET = 'rahasia-webhook-1234567890'
tmp = tempfile.mkdtemp()
os.environ.update(WEBHOOK_SECRET=SECRET, LOG_DIR=os.path.join(tmp, 'logs'))

class Fake:
    def __init__(s):
        s.fail_embed = s.fail_chat = False; s.queries = []
        s.embeddings = SimpleNamespace(create=s._e)
        s.chat = SimpleNamespace(completions=SimpleNamespace(create=s._c))
    @staticmethod
    def vec(t, d=256):
        v = np.zeros(d)
        for w in str(t).lower().split(): v[zlib.crc32(w.strip('?.,!').encode()) % d] += 1
        return v.tolist()
    def _e(s, model, input):
        if s.fail_embed: raise RuntimeError('API embedding mati')
        s.queries += input
        return SimpleNamespace(data=[SimpleNamespace(embedding=s.vec(t)) for t in input])
    def _c(s, **kw):
        if s.fail_chat: raise RuntimeError('API LLM mati')
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='JAWABAN-LLM'))])

class FFonnte:
    def __init__(s): s.sent = []
    def send_message(s, to, msg): s.sent.append(msg); return {'success': True, 'error': None}
    def parse_incoming_message(s, d):
        from fonnte_handler import FonnteHandler; return FonnteHandler.parse_incoming_message(d)

from rag_engine import RAGEngine, MSG_ERROR
from app_fonnte import create_app
KB = os.path.join(ROOT, 'knowledge_base_smk_taruna_warmadewa.csv')
cl, fo = Fake(), FFonnte()
eng = RAGEngine(KB, cache_file=os.path.join(tmp, 'c.npz'), client=cl)
c = create_app(engine=eng, fonnte=fo).test_client()
hook = lambda body, key=SECRET: c.post(f'/webhook?key={key}', json=body)
rows = []
def rec(nama, harapan, aktual, ok): rows.append((nama, harapan, aktual, 'Berhasil' if ok else 'Gagal'))

# 1 input > 500 karakter
n = len(fo.sent); cl.queries.clear()
r = hook({'sender': '6281111', 'message': ' '.join(f'kata{i}' for i in range(120)), 'id': 'a1'})
q = cl.queries[-1] if cl.queries else ''
rec('Input >500 karakter', 'Dipotong 500 karakter, tetap membalas',
    f'HTTP {r.status_code}; panjang query ke embedding={len(q)}; balasan={len(fo.sent)-n}',
    r.status_code == 200 and 0 < len(q) <= 500 and len(fo.sent) == n + 1)
# 2 pesan kosong
n = len(fo.sent); r = hook({'sender': '6282222', 'message': '   ', 'id': 'a2'})
rec('Pesan kosong', 'Diabaikan tanpa balasan', f'status={r.get_json().get("status")}; balasan={len(fo.sent)-n}',
    r.get_json().get('status') == 'ignored' and len(fo.sent) == n)
# 3 duplikat
n = len(fo.sent); b = {'sender': '6283333', 'message': 'biaya SPP', 'id': 'dup1'}
hook(b); r2 = hook(b)
rec('Pesan sama terkirim dua kali', 'Hanya satu balasan', f'balasan={len(fo.sent)-n}; kedua={r2.get_json().get("reason")}',
    len(fo.sent) - n == 1)
# 4 rate limit
n = len(fo.sent); res = [hook({'sender': '6284444', 'message': 'halo', 'id': f'r{i}'}).get_json() for i in range(12)]
dibalas = len(fo.sent) - n
rec('>10 pesan/menit dari satu nomor', 'Pesan setelah batas diabaikan',
    f'dibalas={dibalas} dari 12; sisanya={[x.get("reason") for x in res if x.get("status")=="ignored"]}', dibalas == 10)
# 5 tanpa secret
n = len(fo.sent); r = c.post('/webhook', json={'sender': '6285555', 'message': 'halo'})
rec('Webhook tanpa secret key', 'Ditolak 401', f'HTTP {r.status_code}; balasan={len(fo.sent)-n}', r.status_code == 401 and len(fo.sent) == n)
# 6 API gagal (query tidak cocok persis, agar embedding & LLM benar-benar dipanggil)
Q = 'pembayaran keuangan pendidikan'
cl.fail_embed = True
hook({'sender': '6286666', 'message': Q, 'id': 'e1'})
a1 = fo.sent[-1]; cl.fail_embed = False; cl.fail_chat = True
hook({'sender': '6287777', 'message': Q, 'id': 'e2'})
a2 = fo.sent[-1]
rec('API embedding / LLM tidak bisa dihubungi', 'Pengguna menerima pesan gangguan',
    f'embedding mati -> "{a1[:30]}..."; LLM mati -> "{a2[:30]}..."', a1 == MSG_ERROR and a2 == MSG_ERROR)
cl.fail_chat = False

ok = sum(r[3] == 'Berhasil' for r in rows)
print('| Aktivitas | Hasil yang Diharapkan | Hasil Aktual | Status |\n|---|---|---|---|')
for r in rows: print('| ' + ' | '.join(r) + ' |')
print(f'\n{ok} dari {len(rows)} skenario berhasil')
