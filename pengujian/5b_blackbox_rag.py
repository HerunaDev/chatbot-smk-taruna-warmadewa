"""Black box testing sistem RAG (Tabel 3.9).  python pengujian/5b_blackbox_rag.py"""
from _common import DATA, engine, save
eng = engine(); rows = []
for nama, q, exp in DATA['blackbox_rag']:
    r = eng.get_response(q); ids = [d['id'] for d in r['retrieved_docs']]
    ok = r['status'] == 'success' and bool(set(exp) & set(ids))
    rows.append([f'{nama}: "{q}"', f"status={r['status']}; dokumen={ids}; skor={r['top_similarity']}", r['answer'], 'Berhasil' if ok else 'Gagal'])
save('blackbox_rag.csv', ['Aktivitas', 'Hasil Aktual', 'Jawaban Chatbot', 'Status'], rows, 'BLACK BOX - SISTEM RAG')
print('Kirim juga 4 pertanyaan ini lewat WhatsApp dan simpan tangkapan layar sebagai bukti.')
