import os

import pytest

from kb_manager import AKTIF, NONAKTIF, KBError, KBManager, KBNotFound, KBConflict


@pytest.fixture
def m(kb_copy):
    return KBManager(kb_copy)


def test_add_assigns_id_version_status(m):
    e = m.add("Profil", "Siapa kepala sekolah?", "Bapak X.")
    assert (e['ID'], e['Versi'], e['Status']) == ("101", "1", AKTIF)
    assert m.stats()['total'] == 101 and os.path.exists(m.path + '.bak')


def test_add_rejects_empty_duplicate_toolong(m):
    with pytest.raises(KBError):
        m.add("Profil", " ", "x")
    with pytest.raises(KBError):
        m.add("Profil", "q", "x" * 2001)
    q = m.entries()[0]['Pertanyaan']
    with pytest.raises(KBError, match="sudah ada"):
        m.add("Profil", q.upper(), "x")


def test_edit_versions_without_deleting(m):
    old = m.entries(q="biaya spp")[0]
    new = m.edit(old['ID'], old['Kategori'], old['Pertanyaan'], "Rp400.000 per bulan")
    assert new['Versi'] == "2" and new['Status'] == AKTIF
    h = m.history(old['ID'])
    assert [v['Versi'] for v in h] == ["1", "2"]
    assert [v['Status'] for v in h] == [NONAKTIF, AKTIF] and h[0]['superseded_by'] == 2
    assert h[0]['Jawaban'] == old['Jawaban']  # data lama utuh
    assert len([r for r in m.active_entries() if r['ID'] == old['ID']]) == 1
    third = m.edit(old['ID'], old['Kategori'], old['Pertanyaan'], "Rp450.000")
    assert third['Versi'] == "3"


def test_edit_no_change_and_errors(m):
    e = m.entries()[0]
    assert m.edit(e['ID'], e['Kategori'], e['Pertanyaan'], e['Jawaban']) is None
    assert len(m.history(e['ID'])) == 1
    with pytest.raises(KBNotFound):
        m.edit("999", "a", "b", "c")


def test_soft_delete_and_reactivate(m):
    e = m.entries()[0]
    m.deactivate(e['ID'])
    assert e['ID'] not in {r['ID'] for r in m.active_entries()}   # tidak dimuat chatbot
    assert m.history(e['ID'])                                     # tapi tetap tercatat
    s = m.stats()
    assert s['nonaktif'] == 1 and s['aktif'] == 99 and s['total'] == 100
    with pytest.raises(KBError):
        m.edit(e['ID'], e['Kategori'], e['Pertanyaan'], "baru")
    with pytest.raises(KBError):
        m.deactivate(e['ID'])
    m.reactivate(e['ID'])
    assert m.stats()['aktif'] == 100


def test_entries_filters(m):
    e = m.entries(q="biaya spp")[0]
    m.edit(e['ID'], e['Kategori'], e['Pertanyaan'], "baru")
    m.deactivate(m.entries()[0]['ID'])
    assert len(m.entries(status='NONAKTIF')) == 1
    assert [r['ID'] for r in m.entries(edited_only=True)] == [e['ID']]
    assert all(r['Kategori'] == e['Kategori'] for r in m.entries(kategori=e['Kategori']))


def test_export_keeps_history(m):
    e = m.entries()[0]
    m.edit(e['ID'], e['Kategori'], e['Pertanyaan'], "jawaban baru")
    out = m.export_csv()
    assert out.count(f"\n{e['ID']},") == 2 and out.splitlines()[0].startswith("ID,Kategori")


def test_import_merge(m):
    e = m.entries(q="biaya spp")[0]
    csv_text = ("Kategori,Pertanyaan,Jawaban\n"
                f"{e['Kategori']},{e['Pertanyaan']},Jawaban impor\n"      # update (cocok by pertanyaan)
                "Umum,Pertanyaan baru sekali,Jawaban baru\n")              # tambah
    s = m.import_csv(csv_text)
    assert (s['ditambah'], s['diperbarui'], s['errors']) == (1, 1, [])
    assert m.history(e['ID'])[-1]['Jawaban'] == "Jawaban impor"
    assert m.import_csv(csv_text)['tidak_berubah'] == 2  # idempoten


def test_import_is_atomic_on_error(m):
    before = open(m.path, encoding='utf-8-sig').read()
    s = m.import_csv("Kategori,Pertanyaan,Jawaban\nUmum,ok baru,jawab\nUmum,,kosong\n")
    assert s['errors'] and s['errors'][0]['baris'] == 3
    assert open(m.path, encoding='utf-8-sig').read() == before
    with pytest.raises(KBError):
        m.import_csv("A,B\n1,2\n")


def test_multiline_and_comma_roundtrip(m):
    e = m.add("Umum", "Tes, koma?", 'Baris 1\nBaris "2", ok')
    assert m.history(e['ID'])[0]['Jawaban'] == 'Baris 1\nBaris "2", ok'


# ── Fitur audit & keamanan edit ──────────────────────────────

def test_reason_saved_and_restore(live_engine):
    m = live_engine.manager
    e = m.add('Biaya', 'Berapa uang gedung?', 'Rp1.000.000', alasan='Data awal dari TU')
    assert e['Alasan'] == 'Data awal dari TU'
    m.edit(e['ID'], 'Biaya', 'Berapa uang gedung?', 'Rp1.500.000', alasan='SK baru')
    new = m.restore(e['ID'], 1)
    assert new['Versi'] == '3' and new['Jawaban'] == 'Rp1.000.000' and new['Alasan'] == 'Dipulihkan dari v1'
    h = m.history(e['ID'])
    assert [v['Status'] for v in h] == ['NONAKTIF', 'NONAKTIF', 'AKTIF'] and h[1]['Alasan'] == 'SK baru'
    with pytest.raises(KBError):  # isi sama dengan versi aktif
        m.restore(e['ID'], 1)
    with pytest.raises(KBNotFound):
        m.restore(e['ID'], 9)


def test_base_version_conflict(live_engine):
    m = live_engine.manager
    m.edit('001', 'Profil', 'Apa itu SMK Taruna Warmadewa?', 'Jawaban A', base_version=1)
    with pytest.raises(KBConflict):  # tab kedua masih memegang v1
        m.edit('001', 'Profil', 'Apa itu SMK Taruna Warmadewa?', 'Jawaban B', base_version=1)
    assert m.edit('001', 'Profil', 'Apa itu SMK Taruna Warmadewa?', 'Jawaban B', base_version=2)['Versi'] == '3'
    with pytest.raises(KBConflict):
        m.deactivate('001', base_version=1)


def test_reason_too_long_and_legacy_csv(tmp_path):
    p = tmp_path / 'old.csv'  # CSV lama tanpa kolom Alasan tetap terbaca
    p.write_text('ID,Kategori,Pertanyaan,Jawaban,Versi,Status,Tanggal\n001,Umum,Tes?,Jawab,1,AKTIF,2026-01-01\n', encoding='utf-8')
    m = KBManager(str(p))
    assert m.active_entries()[0]['Alasan'] == ''
    with pytest.raises(KBError):
        m.add('Umum', 'Soal baru', 'x', alasan='a' * 201)
    m.deactivate('001', alasan='salah ketik')
    assert 'Dinonaktifkan: salah ketik' in m.history('001')[0]['Alasan']
    assert 'Alasan' in p.read_text(encoding='utf-8-sig').splitlines()[0]


def test_import_dry_run_writes_nothing(live_engine):
    m = live_engine.manager
    before = m.export_csv()
    s = m.import_csv("ID,Kategori,Pertanyaan,Jawaban\n001,Profil,Apa itu SMK Taruna Warmadewa?,Beda\n,Umum,Baru sekali,Ya\n", dry_run=True)
    assert s['dry_run'] and s['ditambah'] == 1 and s['diperbarui'] == 1
    assert {d['aksi'] for d in s['detail']} == {'ditambah', 'diperbarui'}
    assert [d for d in s['detail'] if d['aksi'] == 'diperbarui'][0]['berubah'] == ['Jawaban']
    assert m.export_csv() == before
