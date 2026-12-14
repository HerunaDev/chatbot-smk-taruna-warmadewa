"""Normalisasi teks bahasa chat. Dipakai rag_engine (pencocokan) dan kb_manager (cek bentrok)."""
import re

_SLANG = {
    'dmn': 'di mana', 'dimana': 'di mana', 'dmna': 'di mana', 'dimn': 'di mana', 'dimna': 'di mana', 'mn': 'mana',
    'brp': 'berapa', 'brapa': 'berapa', 'brpa': 'berapa',
    'gmn': 'bagaimana', 'gmna': 'bagaimana', 'gimana': 'bagaimana', 'gmana': 'bagaimana', 'bgmn': 'bagaimana',
    'kpn': 'kapan', 'sklh': 'sekolah', 'skolah': 'sekolah', 'sekolahan': 'sekolah', 'skul': 'sekolah',
    'kls': 'kelas', 'jrsn': 'jurusan', 'jurusn': 'jurusan', 'pljrn': 'pelajaran', 'dftr': 'daftar',
    'pendaftran': 'pendaftaran', 'almt': 'alamat', 'alamt': 'alamat', 'nmr': 'nomor', 'no': 'nomor', 'nomer': 'nomor',
    'tlp': 'telepon', 'telp': 'telepon', 'tlpn': 'telepon', 'telpon': 'telepon', 'hp': 'telepon',
    'bayarnya': 'bayar', 'byr': 'bayar', 'bln': 'bulan', 'thn': 'tahun', 'jm': 'jam',
    'ga': 'tidak', 'gak': 'tidak', 'gk': 'tidak', 'nggak': 'tidak', 'enggak': 'tidak', 'engga': 'tidak', 'ngga': 'tidak',
    'yg': 'yang', 'dgn': 'dengan', 'utk': 'untuk', 'bs': 'bisa', 'sy': 'saya', 'aja': 'saja', 'ajah': 'saja',
    'udah': 'sudah', 'udh': 'sudah', 'blm': 'belum', 'fnb': 'f&b', 'praktek': 'praktik', 'perbulan': 'per bulan', 'pertahun': 'per tahun',
}
_KELAS = {'10': 'x', '11': 'xi', '12': 'xii'}
# Kata yang tidak mengubah maksud pertanyaan
_FILLER = {
    'sih', 'dong', 'donk', 'kak', 'kakak', 'min', 'mimin', 'admin', 'ya', 'yah', 'nih', 'deh', 'tuh', 'loh', 'lho',
    'kah', 'nya', 'halo', 'hai', 'permisi', 'maaf', 'tolong', 'mau', 'ingin', 'pengen', 'tanya', 'nanya', 'tau', 'tahu',
    'di', 'itu', 'ini', 'yang', 'saja', 'apa', 'apakah', 'sekolah', 'smk', 'taruna', 'warmadewa', 'tarunawarmadewa', 'sini',
}


def normalize(text):
    """'Dimana alamatnya?' -> 'di mana alamat'."""
    t = str(text or '').lower()
    t = re.sub(r'\bf\s*(?:&|n|and)\s*b\b', 'fnb', t)
    out = []
    for w in re.findall(r'[a-z0-9]+', t):
        if len(w) > 5 and w.endswith('nya') and w not in ('hanya', 'punya', 'tanya', 'bertanya'):
            w = w[:-3]
        out.extend(_SLANG.get(w, w).split())
    for i in range(1, len(out)):
        if out[i - 1] == 'kelas' and out[i] in _KELAS:
            out[i] = _KELAS[out[i]]
    return ' '.join(out).replace('f&b', 'fnb')


def match_key(text):
    """Kunci pencocokan tanpa memedulikan urutan kata, slang, dan kata pengisi."""
    words = set(normalize(text).split())
    return frozenset(words - _FILLER or words)
