import json
import os

import pytest

from conftest import KB, FakeClient
from rag_engine import RAGEngine

SECRET = "s3cret-s3cret-s3cret"
ADMIN = "admin-key"


class FakeFonnte:
    def __init__(self):
        self.sent = []

    def send_message(self, to, msg):
        self.sent.append((to, msg))
        return {'success': True, 'error': None}

    def parse_incoming_message(self, d):
        from fonnte_handler import FonnteHandler
        return FonnteHandler.parse_incoming_message(d)


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    monkeypatch.setenv('WEBHOOK_SECRET', SECRET)
    monkeypatch.setenv('ADMIN_API_KEY', ADMIN)
    monkeypatch.setenv('LOG_DIR', str(tmp_path / 'logs'))
    from app_fonnte import create_app
    fonnte = FakeFonnte()
    eng = RAGEngine(KB, cache_file=str(tmp_path / 'c.npz'), client=FakeClient())
    app = create_app(engine=eng, fonnte=fonnte)
    return app.test_client(), fonnte, tmp_path


def post(c, body, key=SECRET):
    return c.post(f'/webhook?key={key}', json=body)


def test_startup_requires_secret(monkeypatch):
    monkeypatch.delenv('WEBHOOK_SECRET', raising=False)
    from app_fonnte import create_app
    with pytest.raises(RuntimeError):
        create_app(engine=object(), fonnte=object())


def test_webhook_auth(ctx):
    c, f, _ = ctx
    body = {'sender': '6281200001111', 'message': 'halo'}
    assert c.post('/webhook', json=body).status_code == 401
    assert post(c, body, key='wrong').status_code == 401
    assert not f.sent
    assert post(c, body).status_code == 200 and len(f.sent) == 1


def test_webhook_header_secret(ctx):
    c, f, _ = ctx
    r = c.post('/webhook', json={'sender': '6281200001111', 'message': 'halo'},
               headers={'X-Webhook-Secret': SECRET})
    assert r.status_code == 200 and f.sent


def test_form_encoded_payload(ctx):
    c, f, _ = ctx
    r = c.post(f'/webhook?key={SECRET}', data={'sender': '6281200001111', 'message': 'halo'})
    assert r.status_code == 200 and f.sent


def test_ignores_group_self_empty_duplicate(ctx):
    c, f, _ = ctx
    assert post(c, {'sender': '1@g.us', 'message': 'halo'}).get_json()['reason'] == 'group'
    assert post(c, {'sender': '628111', 'member': '628222', 'message': 'halo'}).get_json()['reason'] == 'group'
    assert post(c, {'sender': '628111', 'device': '628111', 'message': 'halo'}).get_json()['reason'] == 'self'
    assert post(c, {'sender': '628111', 'message': '  '}).get_json()['reason'] == 'empty'
    b = {'sender': '6281200001111', 'message': 'halo', 'id': 'abc'}
    assert post(c, b).get_json()['status'] == 'success'
    assert post(c, b).get_json()['reason'] == 'duplicate'
    assert len(f.sent) == 1


def test_rate_limit(ctx):
    c, f, _ = ctx
    for i in range(10):
        assert post(c, {'sender': '6281299990000', 'message': 'halo', 'id': f'i{i}'}).get_json()['status'] == 'success'
    assert post(c, {'sender': '6281299990000', 'message': 'halo', 'id': 'x'}).get_json()['reason'] == 'rate_limited'


def test_send_endpoint_removed(ctx):
    c, _, _ = ctx
    assert c.post('/send', json={'to': '1', 'message': 'x'}).status_code in (404, 405)


def test_admin_endpoints_need_key(ctx):
    c, _, _ = ctx
    assert c.get('/stats').status_code == 401
    assert c.get('/stats', headers={'X-API-Key': 'bad'}).status_code == 401
    assert c.get('/stats', headers={'X-API-Key': ADMIN}).status_code == 200
    assert c.post('/test', json={'query': 'biaya'}).status_code == 401
    assert c.post('/test', json={'query': 'biaya'}, headers={'X-API-Key': ADMIN}).status_code == 200


def test_admin_disabled_without_key(tmp_path, monkeypatch):
    monkeypatch.setenv('WEBHOOK_SECRET', SECRET)
    monkeypatch.delenv('ADMIN_API_KEY', raising=False)
    monkeypatch.setenv('LOG_DIR', str(tmp_path / 'l'))
    from app_fonnte import create_app
    eng = RAGEngine(KB, cache_file=str(tmp_path / 'c.npz'), client=FakeClient())
    c = create_app(engine=eng, fonnte=FakeFonnte()).test_client()
    assert c.get('/stats').status_code == 503


def test_home_leaks_nothing(ctx):
    c, _, _ = ctx
    assert c.get('/').get_json() == {'status': 'ok'}


def test_log_masks_number_and_memory_works(ctx):
    c, f, tmp = ctx
    num = '6281246427185'
    post(c, {'sender': num, 'message': 'jurusan apa aja', 'id': '1'})
    post(c, {'sender': num, 'message': 'kalau perhotelan?', 'id': '2'})
    lines = (tmp / 'logs' / 'conversations.jsonl').read_text(encoding='utf-8').splitlines()
    assert len(lines) == 2
    assert num not in ''.join(lines) and '62812' in lines[0]
    assert json.loads(lines[1])['query_used'] == 'rewritten'  # history dipakai
