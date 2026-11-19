import io
import re

import pytest

from conftest import FakeClient
from rag_engine import RAGEngine

PW = "pw-admin-123"


class NullFonnte:
    def send_message(self, *a):
        return {'success': True, 'error': None}

    def parse_incoming_message(self, d):
        return {}


def make_client(tmp_path, kb_copy, monkeypatch, password=PW):
    monkeypatch.setenv('WEBHOOK_SECRET', 'x' * 20)
    monkeypatch.setenv('LOG_DIR', str(tmp_path / 'logs'))
    if password:
        monkeypatch.setenv('ADMIN_PASSWORD', password)
    else:
        monkeypatch.delenv('ADMIN_PASSWORD', raising=False)
    from app_fonnte import create_app
    eng = RAGEngine(kb_copy, cache_file=str(tmp_path / 'c.npz'), client=FakeClient())
    return create_app(engine=eng, fonnte=NullFonnte()).test_client(), eng


@pytest.fixture
def adm(tmp_path, kb_copy, monkeypatch):
    c, eng = make_client(tmp_path, kb_copy, monkeypatch)
    assert c.post('/admin/login', data={'password': PW}).status_code == 302
    html = c.get('/admin/knowledge-base').get_data(as_text=True)
    csrf = re.search(r'const CSRF="([^"]+)"', html).group(1)
    return c, {'X-CSRF-Token': csrf}, eng


def test_disabled_without_password(tmp_path, kb_copy, monkeypatch):
    c, _ = make_client(tmp_path, kb_copy, monkeypatch, password=None)
    assert c.get('/admin/login').status_code == 404


def test_requires_login(tmp_path, kb_copy, monkeypatch):
    c, _ = make_client(tmp_path, kb_copy, monkeypatch)
    assert c.get('/admin/knowledge-base').status_code == 302
    assert c.get('/admin/api/kb/entries').status_code == 401
    assert c.post('/admin/login', data={'password': 'salah'}).status_code == 401


def test_login_rate_limited(tmp_path, kb_copy, monkeypatch):
    c, _ = make_client(tmp_path, kb_copy, monkeypatch)
    codes = [c.post('/admin/login', data={'password': 'salah'}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429


def test_page_headers_and_nonce(adm):
    c, _, _ = adm
    r = c.get('/admin/knowledge-base')
    csp = r.headers['Content-Security-Policy']
    nonce = re.search(r"nonce-([\w-]+)", csp).group(1)
    assert f'nonce="{nonce}"' in r.get_data(as_text=True)
    assert r.headers['X-Frame-Options'] == 'DENY' and 'no-store' in r.headers['Cache-Control']


def test_blocked_through_proxy(adm):
    c, _, _ = adm
    assert c.get('/admin/knowledge-base', headers={'X-Forwarded-For': '1.2.3.4'}).status_code == 403
    assert c.get('/admin/login', headers={'X-Forwarded-Host': 'x.ngrok-free.dev'}).status_code == 403


def test_csrf_required(adm):
    c, csrf, _ = adm
    body = {'kategori': 'Umum', 'pertanyaan': 'Tes csrf', 'jawaban': 'x'}
    assert c.post('/admin/api/kb/entries', json=body).status_code == 403
    assert c.post('/admin/api/kb/entries', json=body, headers={'X-CSRF-Token': 'salah'}).status_code == 403
    assert c.post('/admin/api/kb/entries', json=body, headers=csrf).status_code == 201


def test_full_flow(adm):
    c, csrf, eng = adm
    r = c.get('/admin/api/kb/entries').get_json()
    assert r['stats']['total'] == 100 and r['sync']['synced']

    e = c.post('/admin/api/kb/entries', headers=csrf,
               json={'kategori': 'Biaya', 'pertanyaan': 'Berapa uang gedung?', 'jawaban': 'Rp1.000.000'}).get_json()['entry']
    assert e['ID'] == '101' and e['Versi'] == '1'

    r = c.put('/admin/api/kb/entries/101', headers=csrf,
              json={'kategori': 'Biaya', 'pertanyaan': 'Berapa uang gedung?', 'jawaban': 'Rp1.500.000'}).get_json()
    assert r['changed'] and r['entry']['Versi'] == '2' and r['sync']['synced']
    r = c.put('/admin/api/kb/entries/101', headers=csrf,
              json={'kategori': 'Biaya', 'pertanyaan': 'Berapa uang gedung?', 'jawaban': 'Rp1.500.000'}).get_json()
    assert r['changed'] is False

    h = c.get('/admin/api/kb/entries/101/history').get_json()['history']
    assert [v['Status'] for v in h] == ['NONAKTIF', 'AKTIF']

    assert c.post('/admin/api/kb/entries/101/deactivate', headers=csrf).status_code == 200
    assert c.post('/admin/api/kb/entries/101/deactivate', headers=csrf).status_code == 400
    assert c.get('/admin/api/kb/entries?status=NONAKTIF').get_json()['entries'][0]['ID'] == '101'
    assert c.post('/admin/api/kb/entries/101/reactivate', headers=csrf).status_code == 200
    assert c.get('/admin/api/kb/entries/999/history').status_code == 404
    assert c.put('/admin/api/kb/entries/101', headers=csrf, data='bukan json').status_code == 400

    assert c.post('/admin/api/kb/rebuild', headers=csrf, json={}).get_json()['result']['ok']


def test_export_import(adm):
    c, csrf, _ = adm
    r = c.get('/admin/api/kb/export')
    assert r.mimetype == 'text/csv' and r.data.startswith(b'\xef\xbb\xbf') and b'attachment' in r.headers['Content-Disposition'].encode()
    up = lambda txt: c.post('/admin/api/kb/import', headers=csrf, content_type='multipart/form-data',
                            data={'file': (io.BytesIO(txt.encode('utf-8')), 'x.csv')}).get_json()
    s = up("Kategori,Pertanyaan,Jawaban\nUmum,Soal impor satu,Jawab satu\n")['summary']
    assert s['ditambah'] == 1
    s = up("Kategori,Pertanyaan,Jawaban\nUmum,,Jawab\n")['summary']
    assert s['errors'] and c.get('/admin/api/kb/entries').get_json()['stats']['total'] == 101


def test_logout(adm):
    c, csrf, _ = adm
    assert c.post('/admin/logout', headers=csrf).status_code == 200
    assert c.get('/admin/api/kb/entries').status_code == 401


def test_audit_conflict_restore_api(adm):
    c, csrf, _ = adm
    body = {'kategori': 'Biaya', 'pertanyaan': 'Berapa uang gedung?', 'jawaban': 'Rp1.000.000'}
    c.post('/admin/api/kb/entries', headers=csrf, json={**body, 'alasan': 'awal'})
    r = c.put('/admin/api/kb/entries/101', headers=csrf, json={**body, 'jawaban': 'Rp2.000.000', 'alasan': 'naik', 'base_version': 1})
    assert r.status_code == 200 and r.get_json()['entry']['Alasan'] == 'naik'
    stale = c.put('/admin/api/kb/entries/101', headers=csrf, json={**body, 'jawaban': 'Rp3.000.000', 'base_version': 1})
    assert stale.status_code == 409 and 'v2' in stale.get_json()['error']
    r = c.post('/admin/api/kb/entries/101/restore', headers=csrf, json={'version': 1})
    assert r.status_code == 200 and r.get_json()['entry']['Jawaban'] == 'Rp1.000.000'
    assert c.post('/admin/api/kb/entries/101/restore', headers=csrf, json={}).status_code == 400


def test_import_preview_endpoint(adm):
    c, csrf, _ = adm
    up = lambda **extra: c.post('/admin/api/kb/import', headers=csrf, content_type='multipart/form-data',
                                data={'file': (io.BytesIO("Kategori,Pertanyaan,Jawaban\nUmum,Soal pratinjau,Ya\n".encode()), 'x.csv'), **extra}).get_json()
    assert up(dry_run='1')['summary']['dry_run'] is True
    assert c.get('/admin/api/kb/entries').get_json()['stats']['total'] == 100
    assert up()['summary']['ditambah'] == 1


def test_test_panel(adm):
    c, csrf, _ = adm
    r = c.post('/admin/api/kb/test', headers=csrf, json={'query': 'Apa itu SMK Taruna Warmadewa?', 'answer': True}).get_json()
    assert r['results'][0]['id'] == '001' and r['results'][0]['used'] and r['matched'] and r['answer'] == 'JAWABAN-LLM'
    assert len(r['results']) == 6 and 'index' not in r['results'][0]
    r = c.post('/admin/api/kb/test', headers=csrf, json={'query': 'zzzz qqqq xxxx'}).get_json()
    assert r['matched'] is False and r['answer'] is None
    assert c.post('/admin/api/kb/test', headers=csrf, json={'query': '  '}).status_code == 400


def test_unanswered_inbox(adm, tmp_path):
    import json
    c, csrf, _ = adm
    log = tmp_path / 'logs' / 'conversations.jsonl'
    rows = [{'status': 'no_match', 'user': 'ada studio podcast?', 'query_used': 'Apakah ada studio podcast?', 'ts': '2026-11-01T10:00:00'},
            {'status': 'no_match', 'user': 'apakah ada studio podcast', 'query_used': 'apakah ada  studio podcast', 'ts': '2026-11-02T10:00:00'},
            {'status': 'no_match', 'user': 'ekskul apa saja', 'query_used': 'ekskul apa saja', 'ts': '2026-11-02T11:00:00'},
            {'status': 'success', 'user': 'halo', 'query_used': 'halo', 'ts': '2026-11-02T12:00:00'}]
    log.parent.mkdir(exist_ok=True)
    log.write_text("\n".join(json.dumps(r) for r in rows) + "\nrusak{\n", encoding='utf-8')
    d = c.get('/admin/api/kb/unanswered').get_json()
    assert d['count'] == 2 and d['items'][0]['count'] == 2 and 'studio podcast' in d['items'][0]['question'].lower()
    assert c.post('/admin/api/kb/unanswered/resolve', headers=csrf, json={'question': 'Apakah ada studio podcast?', 'status': 'diabaikan'}).status_code == 200
    assert c.get('/admin/api/kb/unanswered').get_json()['count'] == 1
    assert c.post('/admin/api/kb/unanswered/resolve', headers=csrf, json={'question': 'x', 'status': 'aneh'}).status_code == 400
    # pertanyaan yang sudah ada di KB aktif tidak muncul lagi
    c.post('/admin/api/kb/entries', headers=csrf, json={'kategori': 'Umum', 'pertanyaan': 'Ekskul apa saja', 'jawaban': 'x'})
    assert c.get('/admin/api/kb/unanswered').get_json()['count'] == 0


def test_static_assets_and_csp(adm):
    c, _, _ = adm
    assert c.get('/static/admin/admin.js').status_code == 200 and c.get('/static/admin/admin.css').status_code == 200
    assert c.get('/static/admin/fonts/plus-jakarta-sans-latin-wght-normal.woff2').status_code == 200
    csp = c.get('/admin/knowledge-base').headers['Content-Security-Policy']
    assert "font-src 'self'" in csp and "script-src 'nonce-" in csp and 'unsafe-eval' not in csp
