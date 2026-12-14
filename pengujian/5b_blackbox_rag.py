"""Black box testing sistem RAG (Tabel 4.22).  python pengujian/5b_blackbox_rag.py"""
from _common import engine, save

# (aktivitas, pertanyaan, hasil yang diharapkan, ID dokumen relevan di KB)
CASES = [
    ('Pertanyaan berkata kunci', 'Cara Daftar SMK Taruna Warmadewa', 'Dokumen sesuai pertanyaan', ['040']),
    ('Pertanyaan ambigu', 'Apa aja yang dibutuhin buat daftar?', 'Dokumen paling relevan lewat semantic search', ['041']),
    ('Pertanyaan typo', 'jurusan pa aj yg ada?', 'Tetap mengembalikan dokumen relevan', ['007']),
    ('Pertanyaan parafrase', 'Ada program keahlian apa di sini?', 'Menemukan dokumen relevan', ['007']),
]

eng = engine(); rows = []
for nama, q, harapan, exp in CASES:
    r = eng.get_response(q); ids = [str(d['id']).zfill(3) for d in r['retrieved_docs']]
    ok = r['status'] == 'success' and bool(set(exp) & set(ids))
    hasil = f"Dokumen {', '.join(ids)} terambil" if ids else f"Tidak ada dokumen (status={r['status']})"
    rows.append([f'{nama}: "{q}"', harapan, hasil, 'Berhasil' if ok else 'Gagal'])
save('blackbox_rag.csv', ['Aktivitas', 'Hasil yang Diharapkan', 'Hasil Aktual', 'Status'], rows, 'BLACK BOX - SISTEM RAG')
print('Kirim juga 4 pertanyaan ini lewat WhatsApp dan simpan tangkapan layar sebagai bukti.')
