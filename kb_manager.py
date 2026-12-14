"""
Knowledge Base Manager
======================
Mengelola CSV knowledge base dengan versioning (audit trail) tanpa menghapus data.

Aturan:
  - Tambah  : ID baru (3 digit), Versi=1, Status=AKTIF
  - Edit    : baris lama -> NONAKTIF (data tetap), baris baru Versi+1 -> AKTIF
  - Nonaktif: baris aktif -> NONAKTIF (soft delete), bisa diaktifkan kembali
  - Hanya baris AKTIF yang dipakai chatbot (`active_entries`)
  - Tanggal = waktu baris dibuat (atau terakhir dinonaktifkan/diaktifkan manual)
  - Alasan  = catatan opsional "mengapa diubah" (audit); kolom ini boleh tidak ada di CSV lama
  - Pulihkan: salin isi versi lama menjadi versi BARU (riwayat tidak pernah ditulis ulang)
  - Variasi : daftar variasi pertanyaan (dipisah '|') yang ikut di-embed agar bahasa sehari-hari
    tetap menemukan entri yang sama. Kolom ini opsional; jika tidak dikirim saat edit/import,
    nilai lama dipertahankan.
  - Sub_Kategori : topik entri. Satu pasangan (Kategori, Sub_Kategori) hanya boleh punya SATU entri aktif;
    data bertopik sama harus di-edit, bukan ditambah
  - Bentrok : Pertanyaan/Variasi tidak boleh sama maksudnya dengan milik entri aktif lain
  - Cek versi (optimistic lock): edit/nonaktif dengan `base_version` ditolak (409) jika entri
    sudah berubah sejak dibuka
"""

import csv
import hashlib
import io
import json
import os
import shutil
import threading
from datetime import datetime

from textnorm import match_key

COLUMNS = ['ID', 'Kategori', 'Sub_Kategori', 'Pertanyaan', 'Variasi', 'Jawaban', 'Versi', 'Status', 'Tanggal', 'Alasan']
# 'Variasi' dan 'Alasan' opsional agar CSV lama tetap terbaca
REQUIRED_COLUMNS = ['ID', 'Kategori', 'Pertanyaan', 'Jawaban', 'Versi', 'Status', 'Tanggal']
VAR_SEP = '|'
MAX_VARIASI = 30          # jumlah variasi per entri
MAX_VARIASI_LEN = 300     # panjang tiap variasi
AKTIF, NONAKTIF = 'AKTIF', 'NONAKTIF'
MAX_LEN = {'Kategori': 40, 'Sub_Kategori': 60, 'Pertanyaan': 300, 'Jawaban': 2000}
MAX_REASON = 200


class KBError(ValueError):
    """Input tidak valid / aksi tidak diizinkan (HTTP 400)."""


class KBNotFound(KBError):
    """ID tidak ditemukan (HTTP 404)."""


class KBConflict(KBError):
    """Entri sudah diubah pihak lain sejak dibuka (HTTP 409)."""


def _norm(s):
    return " ".join((s or "").lower().split())


def parse_variasi(text):
    """'a | b | c' -> ['a', 'b', 'c'] (tanpa kosong/duplikat)."""
    out, seen = [], set()
    for part in str(text or '').replace('\n', VAR_SEP).split(VAR_SEP):
        v = " ".join(part.split())
        if v and _norm(v) not in seen:
            seen.add(_norm(v))
            out.append(v)
    return out


class KBManager:

    def __init__(self, path, on_change=None):
        self.path = path
        self.on_change = on_change  # dipanggil setelah data berubah (sinkron embedding)
        self._lock = threading.RLock()
        if not os.path.exists(path):
            self._write_rows([])

    # ── I/O ───────────────────────────────────────────────────

    def _read_rows(self):
        with open(self.path, newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
            if missing:
                raise KBError(f"Kolom CSV hilang: {', '.join(missing)}")
            rows = []
            for r in reader:
                row = {c: (r.get(c) or '').strip() for c in COLUMNS}
                row['Versi'] = str(self._int(row['Versi']))
                row['Status'] = row['Status'].upper() or AKTIF
                rows.append(row)
            return rows

    def _write_rows(self, rows):
        if os.path.exists(self.path):
            shutil.copy2(self.path, self.path + '.bak')  # cadangan 1 langkah
        tmp = self.path + '.tmp'
        with open(tmp, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, self.path)

    @staticmethod
    def _int(v, default=1):
        try:
            return int(str(v).strip())
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _now():
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    def _notify(self):
        if self.on_change:
            self.on_change()

    # ── Validasi ──────────────────────────────────────────────

    @staticmethod
    def _clean(kategori, pertanyaan, jawaban, variasi=None, sub_kategori=None):
        """variasi=None -> kunci 'Variasi' tidak ikut (nilai lama dipertahankan oleh pemanggil)."""
        data = {'Kategori': (kategori or '').strip(),
                'Pertanyaan': (pertanyaan or '').strip(),
                'Jawaban': (jawaban or '').strip()}
        for k, v in data.items():
            if not v:
                raise KBError(f"{k} tidak boleh kosong")
            if len(v) > MAX_LEN[k]:
                raise KBError(f"{k} maksimal {MAX_LEN[k]} karakter")
        if sub_kategori is not None:
            sub = " ".join(str(sub_kategori).split())
            if len(sub) > MAX_LEN['Sub_Kategori']:
                raise KBError(f"Sub kategori maksimal {MAX_LEN['Sub_Kategori']} karakter")
            data['Sub_Kategori'] = sub
        if variasi is not None:
            items = list(variasi) if isinstance(variasi, (list, tuple)) else parse_variasi(variasi)
            items = [v for v in parse_variasi(VAR_SEP.join(items)) if _norm(v) != _norm(data['Pertanyaan'])]
            if len(items) > MAX_VARIASI:
                raise KBError(f"Variasi maksimal {MAX_VARIASI} per entri")
            if any(len(v) > MAX_VARIASI_LEN for v in items):
                raise KBError(f"Tiap variasi maksimal {MAX_VARIASI_LEN} karakter")
            data['Variasi'] = f" {VAR_SEP} ".join(items)
        return data

    @staticmethod
    def _reason(alasan):
        a = " ".join((alasan or "").split())
        if len(a) > MAX_REASON:
            raise KBError(f"Alasan maksimal {MAX_REASON} karakter")
        return a

    @staticmethod
    def _check_base(row, base_version):
        """Tolak jika entri sudah berganti versi sejak form dibuka."""
        if base_version in (None, ''):
            return
        if str(row['Versi']) != str(base_version):
            raise KBConflict(f"Entri sudah diubah orang lain (sekarang v{row['Versi']}, Anda membuka v{base_version}). "
                             "Muat ulang untuk melihat versi terbaru.")

    @staticmethod
    def _next_id(rows):
        nums = [int(r['ID']) for r in rows if r['ID'].isdigit()]
        return f"{(max(nums) + 1 if nums else 1):03d}"

    @staticmethod
    def _active(rows, entry_id):
        return next((r for r in rows if r['ID'] == entry_id and r['Status'] == AKTIF), None)

    @staticmethod
    def _versions(rows, entry_id):
        return sorted((r for r in rows if r['ID'] == entry_id), key=lambda r: int(r['Versi']))

    @staticmethod
    def _find_sub(rows, kategori, sub, exclude_id=None):
        if not sub:
            return None
        return next((r for r in rows if r['Status'] == AKTIF and r['ID'] != exclude_id
                     and _norm(r['Kategori']) == _norm(kategori) and _norm(r['Sub_Kategori']) == _norm(sub)), None)

    def _check_duplicate(self, rows, data, exclude_id=None):
        same = self._find_sub(rows, data['Kategori'], data.get('Sub_Kategori'), exclude_id)
        if same:
            raise KBError(f"Sub kategori '{same['Sub_Kategori']}' sudah ada di ID {same['ID']}. Edit entri itu, jangan tambah baru")
        mine = {match_key(t): t for t in [data['Pertanyaan'], *parse_variasi(data.get('Variasi'))]}
        for r in rows:
            if r['Status'] != AKTIF or r['ID'] == exclude_id:
                continue
            for t in [r['Pertanyaan'], *parse_variasi(r['Variasi'])]:
                k = match_key(t)
                if k in mine:
                    raise KBError(f"Bentrok: '{mine[k]}' sama dengan '{t}' di ID {r['ID']} ({r['Sub_Kategori'] or r['Kategori']})")

    # ── Baca ──────────────────────────────────────────────────

    def active_entries(self):
        with self._lock:
            return [r for r in self._read_rows() if r['Status'] == AKTIF]

    @staticmethod
    def signature_of(rows):
        payload = [[r['ID'], r['Versi'], r['Kategori'], r['Pertanyaan'], r.get('Variasi', ''), r['Jawaban']]
                   for r in rows]
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()

    def active_signature(self):
        return self.signature_of(self.active_entries())

    def entries(self, status=None, q=None, kategori=None, edited_only=False):
        """Satu baris per ID: versi aktif, atau versi terbaru jika sudah dinonaktifkan."""
        with self._lock:
            rows = self._read_rows()
        by_id = {}
        for r in rows:
            by_id.setdefault(r['ID'], []).append(r)
        out = []
        for eid, versions in by_id.items():
            active = next((v for v in versions if v['Status'] == AKTIF), None)
            rep = active or max(versions, key=lambda v: int(v['Versi']))
            out.append({**rep, 'ID': eid, 'n_versions': len(versions)})
        out.sort(key=lambda r: (int(r['ID']) if r['ID'].isdigit() else 10**9, r['ID']))
        if status:
            out = [r for r in out if r['Status'] == status.upper()]
        if kategori:
            out = [r for r in out if r['Kategori'].lower() == kategori.lower()]
        if edited_only:
            out = [r for r in out if r['n_versions'] > 1]
        if q:
            n = _norm(q)
            out = [r for r in out if n in _norm(r['Pertanyaan']) or n in _norm(r['Jawaban'])
                   or n in _norm(r['Kategori']) or n in _norm(r['Sub_Kategori']) or n == r['ID']]
        return out

    def categories(self):
        with self._lock:
            return sorted({r['Kategori'] for r in self._read_rows() if r['Kategori']})

    def history(self, entry_id):
        with self._lock:
            versions = self._versions(self._read_rows(), entry_id)
        if not versions:
            raise KBNotFound(f"ID {entry_id} tidak ditemukan")
        out = []
        for i, v in enumerate(versions):
            nxt = versions[i + 1] if i + 1 < len(versions) else None
            out.append({**v, 'superseded_by': int(nxt['Versi']) if nxt else None})
        return out

    def stats(self):
        with self._lock:
            rows = self._read_rows()
        ids = {r['ID'] for r in rows}
        active_ids = {r['ID'] for r in rows if r['Status'] == AKTIF}
        return {
            'total': len(ids),
            'aktif': len(active_ids),
            'nonaktif': len(ids - active_ids),
            'versi_lama': sum(1 for r in rows if r['Status'] == NONAKTIF and r['ID'] in active_ids),
            'kategori': len({r['Kategori'] for r in rows}),
        }

    # ── Ubah ──────────────────────────────────────────────────

    def add(self, kategori, pertanyaan, jawaban, alasan='', variasi=None, sub_kategori=None):
        data = self._clean(kategori, pertanyaan, jawaban, variasi if variasi is not None else '', sub_kategori or '')
        if not data['Sub_Kategori']:
            raise KBError("Sub kategori wajib diisi")
        alasan = self._reason(alasan)
        with self._lock:
            rows = self._read_rows()
            self._check_duplicate(rows, data)
            row = {'ID': self._next_id(rows), **data, 'Versi': '1', 'Status': AKTIF, 'Tanggal': self._now(), 'Alasan': alasan}
            rows.append(row)
            self._write_rows(rows)
        self._notify()
        return row

    def edit(self, entry_id, kategori, pertanyaan, jawaban, alasan='', base_version=None, variasi=None,
             sub_kategori=None):
        """Versioning: baris lama NONAKTIF, baris baru Versi+1 AKTIF. Return None bila tidak ada perubahan.
        variasi=None mempertahankan variasi lama."""
        data = self._clean(kategori, pertanyaan, jawaban, variasi, sub_kategori or None)
        alasan = self._reason(alasan)
        with self._lock:
            rows = self._read_rows()
            old = self._active(rows, entry_id)
            if old is None:
                if not self._versions(rows, entry_id):
                    raise KBNotFound(f"ID {entry_id} tidak ditemukan")
                raise KBError("Entri nonaktif. Aktifkan kembali sebelum mengedit")
            self._check_base(old, base_version)
            data.setdefault('Variasi', old['Variasi'])
            data.setdefault('Sub_Kategori', old['Sub_Kategori'])
            if all(old[k] == data[k] for k in data):
                return None
            self._check_duplicate(rows, data, exclude_id=entry_id)
            old['Status'] = NONAKTIF
            new = {'ID': entry_id, **data, 'Versi': str(max(int(r['Versi']) for r in self._versions(rows, entry_id)) + 1),
                   'Status': AKTIF, 'Tanggal': self._now(), 'Alasan': alasan}
            rows.append(new)
            self._write_rows(rows)
        self._notify()
        return new

    @staticmethod
    def _append_reason(row, label, alasan):
        if alasan:
            row['Alasan'] = f"{row['Alasan']} · {label}: {alasan}" if row.get('Alasan') else f"{label}: {alasan}"

    def deactivate(self, entry_id, alasan='', base_version=None):
        alasan = self._reason(alasan)
        with self._lock:
            rows = self._read_rows()
            row = self._active(rows, entry_id)
            if row is None:
                if not self._versions(rows, entry_id):
                    raise KBNotFound(f"ID {entry_id} tidak ditemukan")
                raise KBError("Entri sudah nonaktif")
            self._check_base(row, base_version)
            row['Status'], row['Tanggal'] = NONAKTIF, self._now()
            self._append_reason(row, 'Dinonaktifkan', alasan)
            self._write_rows(rows)
        self._notify()
        return row

    def reactivate(self, entry_id, alasan=''):
        alasan = self._reason(alasan)
        with self._lock:
            rows = self._read_rows()
            versions = self._versions(rows, entry_id)
            if not versions:
                raise KBNotFound(f"ID {entry_id} tidak ditemukan")
            if self._active(rows, entry_id):
                raise KBError("Entri sudah aktif")
            latest = versions[-1]
            self._check_duplicate(rows, latest, exclude_id=entry_id)
            latest['Status'], latest['Tanggal'] = AKTIF, self._now()
            self._append_reason(latest, 'Diaktifkan kembali', alasan)
            self._write_rows(rows)
        self._notify()
        return latest

    def restore(self, entry_id, version, alasan='', base_version=None):
        """Pulihkan isi versi lama sebagai versi BARU (Versi+1). Riwayat tidak diubah."""
        alasan = self._reason(alasan)
        with self._lock:
            rows = self._read_rows()
            versions = self._versions(rows, entry_id)
            if not versions:
                raise KBNotFound(f"ID {entry_id} tidak ditemukan")
            target = next((v for v in versions if v['Versi'] == str(version)), None)
            if target is None:
                raise KBNotFound(f"Versi {version} untuk ID {entry_id} tidak ditemukan")
            cur = self._active(rows, entry_id)
            if cur is None:
                raise KBError("Entri nonaktif. Aktifkan kembali sebelum memulihkan versi")
            self._check_base(cur, base_version)
            data = {k: target[k] for k in ('Kategori', 'Sub_Kategori', 'Pertanyaan', 'Variasi', 'Jawaban')}
            data['Sub_Kategori'] = data['Sub_Kategori'] or cur['Sub_Kategori']
            if all(cur[k] == data[k] for k in data):
                raise KBError(f"Isi v{version} sama dengan versi aktif saat ini")
            self._check_duplicate(rows, data, exclude_id=entry_id)
            cur['Status'] = NONAKTIF
            new = {'ID': entry_id, **data, 'Versi': str(max(int(v['Versi']) for v in versions) + 1),
                   'Status': AKTIF, 'Tanggal': self._now(),
                   'Alasan': alasan or f"Dipulihkan dari v{version}"}
            rows.append(new)
            self._write_rows(rows)
        self._notify()
        return new

    # ── Import / Export ───────────────────────────────────────

    def export_csv(self):
        with self._lock:
            rows = self._read_rows()
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
        return buf.getvalue()

    def import_csv(self, text, dry_run=False):
        """Merge massal. Kolom wajib: Kategori, Pertanyaan, Jawaban (ID opsional).

        - ID cocok dengan entri aktif   -> versi baru jika isi berbeda, selain itu dilewati
        - tanpa ID, Pertanyaan sama     -> diperlakukan sebagai update entri tsb
        - lainnya                       -> entri baru
        Semua baris divalidasi dulu; jika ada error, tidak ada yang disimpan.
        dry_run=True: hitung & kembalikan ringkasan + `detail` per baris tanpa menulis apa pun.
        """
        reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
        fields = reader.fieldnames or []
        miss = [c for c in ('Kategori', 'Pertanyaan', 'Jawaban') if c not in fields]
        if miss:
            raise KBError(f"Kolom wajib hilang: {', '.join(miss)}")
        incoming = list(reader)
        if not incoming:
            raise KBError("File CSV kosong")
        if len(incoming) > 2000:
            raise KBError("Maksimal 2000 baris per import")

        summary = {'ditambah': 0, 'diperbarui': 0, 'tidak_berubah': 0, 'errors': [], 'detail': [], 'dry_run': bool(dry_run)}
        with self._lock:
            rows = self._read_rows()
            for line, raw in enumerate(incoming, start=2):
                try:
                    data = self._clean(raw.get('Kategori'), raw.get('Pertanyaan'), raw.get('Jawaban'),
                                       raw.get('Variasi') if 'Variasi' in fields else None,
                                       (raw.get('Sub_Kategori') or '').strip() or None)
                    eid = (raw.get('ID') or '').strip()
                    active = self._active(rows, eid) if eid else None
                    if active is None and not eid:
                        active = next((r for r in rows if r['Status'] == AKTIF
                                       and _norm(r['Pertanyaan']) == _norm(data['Pertanyaan'])), None)
                    if active is None and not eid:
                        active = self._find_sub(rows, data['Kategori'], data.get('Sub_Kategori'))
                    if active:
                        data.setdefault('Sub_Kategori', active['Sub_Kategori'])
                        data.setdefault('Variasi', active['Variasi'])
                        if all(active[k] == data[k] for k in data):
                            summary['tidak_berubah'] += 1
                            summary['detail'].append({'baris': line, 'aksi': 'tidak_berubah', 'id': active['ID'],
                                                      'pertanyaan': data['Pertanyaan']})
                            continue
                        self._check_duplicate(rows, data, exclude_id=active['ID'])
                        old_vals = dict(active)
                        active['Status'] = NONAKTIF
                        ver = max(int(r['Versi']) for r in self._versions(rows, active['ID'])) + 1
                        rows.append({'ID': active['ID'], **data, 'Versi': str(ver), 'Status': AKTIF, 'Tanggal': self._now(),
                                     'Alasan': 'Import CSV'})
                        summary['diperbarui'] += 1
                        summary['detail'].append({
                            'baris': line, 'aksi': 'diperbarui', 'id': active['ID'], 'versi': ver,
                            'pertanyaan': data['Pertanyaan'],
                            'berubah': [k for k in data if old_vals[k] != data[k]]})
                    else:
                        if eid and self._versions(rows, eid):
                            raise KBError(f"ID {eid} nonaktif; aktifkan dulu lewat dashboard")
                        if not data.get('Sub_Kategori'):
                            raise KBError("Sub kategori wajib diisi untuk entri baru")
                        self._check_duplicate(rows, data)
                        new_id = eid if eid.isdigit() else self._next_id(rows)
                        data.setdefault('Variasi', '')
                        rows.append({'ID': new_id, **data, 'Versi': '1', 'Status': AKTIF, 'Tanggal': self._now(),
                                     'Alasan': 'Import CSV'})
                        summary['ditambah'] += 1
                        summary['detail'].append({'baris': line, 'aksi': 'ditambah', 'id': new_id,
                                                  'pertanyaan': data['Pertanyaan']})
                except KBError as e:
                    summary['errors'].append({'baris': line, 'pesan': str(e)})
            if summary['errors'] or dry_run:
                return summary  # atomik / pratinjau: tidak ada yang ditulis
            if summary['ditambah'] or summary['diperbarui']:
                self._write_rows(rows)
        if summary['ditambah'] or summary['diperbarui']:
            self._notify()
        return summary
