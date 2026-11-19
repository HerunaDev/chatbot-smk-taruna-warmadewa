import shutil

import pytest

from conftest import KB, FakeClient
from rag_engine import EmbeddingError, MSG_ERROR, RAGEngine
from smalltalk import match_smalltalk


@pytest.mark.parametrize("t", ["halo", "Halo kak!", "haloooo", "selamat pagi min", "tes", "p",
                               "Assalamu'alaikum wr wb", "terima kasih", "makasih kak", "oke", "siapa ini"])
def test_smalltalk_hit(t):
    assert match_smalltalk(t)


@pytest.mark.parametrize("t", ["halo cara daftar gimana", "biaya", "jurusan apa aja", "no", "tes jurusan"])
def test_smalltalk_miss(t):
    assert match_smalltalk(t) is None


def test_greeting_uses_no_api(engine, client):
    calls = client.embed_calls
    r = engine.get_response("halo")
    assert r['status'] == 'smalltalk' and client.embed_calls == calls and not client.chat_calls


def test_threshold_default_is_05(engine):
    assert engine.threshold == 0.5


def test_short_queries_retrieve(engine):
    for q, cat in [("biaya", "Biaya"), ("jurusan", None), ("cara daftar", "SPMB")]:
        docs = engine.retrieve(q)
        assert docs, q
        if cat:
            assert docs[0]['kategori'] == cat


def test_gibberish_no_match(engine):
    r = engine.get_response("zxqv wkjh plmn")
    assert r['status'] == 'no_match' and not engine.client.chat_calls


def test_success_path(engine):
    r = engine.get_response("Jurusan apa saja yang ada di SMK Taruna Warmadewa?")
    assert r['status'] == 'success' and r['answer'] == "JAWABAN-LLM" and r['retrieved_docs']


def test_cache_reused_and_invalidated(client, tmp_path):
    cache = str(tmp_path / 'c.npz')
    RAGEngine(KB, cache_file=cache, client=client)
    first = client.embed_calls
    RAGEngine(KB, cache_file=cache, client=client)
    assert client.embed_calls == first  # dari cache

    kb2 = tmp_path / 'kb.csv'
    shutil.copy(KB, kb2)
    kb2.write_text(kb2.read_text(encoding='utf-8').replace("Apa visi SMK", "Apa tujuan SMK", 1), encoding='utf-8')
    RAGEngine(str(kb2), cache_file=cache, client=client)
    assert client.embed_calls > first  # Pertanyaan berubah -> re-embed


def test_embedding_failure_at_startup_is_loud(tmp_path):
    c = FakeClient()
    c.fail_embed = True
    import rag_engine
    rag_engine.time.sleep = lambda s: None
    with pytest.raises(EmbeddingError):
        RAGEngine(KB, cache_file=str(tmp_path / 'x.npz'), client=c)


def test_query_embedding_failure_status_error(engine, client, monkeypatch):
    import rag_engine
    monkeypatch.setattr(rag_engine.time, 'sleep', lambda s: None)
    client.fail_embed = True
    r = engine.get_response("jurusan apa aja")
    assert r['status'] == 'error' and r['answer'] == MSG_ERROR


def test_llm_failure_status_error(engine, client):
    client.fail_chat = True
    assert engine.get_response("jurusan apa aja")['status'] == 'error'


def test_followup_rewrite_only_with_history(engine, client):
    engine.get_response("kalau perhotelan?")
    assert not any('PERTANYAAN TERAKHIR' in c['messages'][0]['content'] for c in client.chat_calls)
    client.rewrite_to = "Apa itu jurusan perhotelan?"
    r = engine.get_response("kalau perhotelan?", [("jurusan apa aja", "DKV dan Perhotelan")])
    assert r['query_used'] == "Apa itu jurusan perhotelan?"


def test_rewrite_failure_falls_back(engine, client):
    client.fail_chat = True
    assert engine.rewrite_query("kalau perhotelan?", [("a", "b")]) == "kalau perhotelan?"


def test_long_query_truncated(engine):
    assert len(engine.get_response("a " * 1000)['query_used']) <= engine.max_query_chars


def test_search_ranks_with_pass_flags(engine):
    r = engine.search('Apa itu SMK Taruna Warmadewa?', limit=4)
    assert r[0]['id'] == '001' and r[0]['used'] and [x['rank'] for x in r] == [1, 2, 3, 4]
    assert sum(x['used'] for x in r) <= engine.top_k
    assert all(x['passed'] == (x['similarity'] >= engine.threshold) for x in r)


def test_new_category_gets_keyword_expansion():
    from rag_engine import derive_expansions
    exp = derive_expansions(['Beasiswa', 'Beasiswa', 'SPMB'], ['Apa syarat beasiswa prestasi?', 'Kapan pendaftaran beasiswa prestasi dibuka?', 'x'])
    assert exp['SPMB'].startswith('SPMB Pendaftaran') and exp['Beasiswa'].startswith('Beasiswa ') and 'prestasi' in exp['Beasiswa']
    assert derive_expansions(['Beasiswa'], ['Apa syarat beasiswa prestasi?']) == derive_expansions(['Beasiswa'], ['Apa syarat beasiswa prestasi?'])
