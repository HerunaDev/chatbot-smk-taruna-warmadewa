"""Engine <-> KBManager: re-embedding hanya untuk entri yang berubah."""


def test_add_embeds_only_new_question(live_engine, client):
    client.embedded_texts.clear()
    live_engine.manager.add("Biaya", "Apakah ada beasiswa prestasi?", "Ada, hubungi TU.")
    assert client.embedded_texts == ["Apakah ada beasiswa prestasi?"]  # kategori sudah di-cache
    assert live_engine.sync_status()['synced']
    docs = live_engine.retrieve("Apakah ada beasiswa prestasi?")
    assert docs[0]['id'] == "101"


def test_answer_only_edit_needs_no_embedding(live_engine, client):
    e = live_engine.manager.entries(q="biaya spp")[0]
    client.embedded_texts.clear()
    live_engine.manager.edit(e['ID'], e['Kategori'], e['Pertanyaan'], "Rp999.999 per bulan")
    assert client.embedded_texts == []
    assert live_engine.sync_status()['synced']
    assert "Rp999.999" in live_engine.kb.set_index('ID').loc[e['ID'], 'Jawaban']


def test_question_edit_embeds_one_text(live_engine, client):
    e = live_engine.manager.entries(q="biaya spp")[0]
    client.embedded_texts.clear()
    live_engine.manager.edit(e['ID'], e['Kategori'], "Berapa tarif SPP bulanan sekarang?", e['Jawaban'])
    assert client.embedded_texts == ["Berapa tarif SPP bulanan sekarang?"]


def test_deactivated_entry_not_retrievable(live_engine):
    e = live_engine.manager.add("Umum", "Pertanyaan unik zzyx qwerty", "Jawab")
    assert any(d['id'] == e['ID'] for d in live_engine.retrieve("Pertanyaan unik zzyx qwerty"))
    live_engine.manager.deactivate(e['ID'])
    assert not any(d['id'] == e['ID'] for d in live_engine.retrieve("Pertanyaan unik zzyx qwerty"))


def test_failed_sync_keeps_serving_old_data_then_recovers(live_engine, client):
    client.fail_embed = True
    live_engine.manager.add("Umum", "Pertanyaan saat API mati", "Jawab")  # data tersimpan
    st = live_engine.sync_status()
    assert not st['synced'] and st['error']
    client.fail_embed = False
    assert live_engine.get_response("jurusan apa aja")['status'] == 'success'  # engine lama tetap jalan
    assert live_engine.reload()['ok'] and live_engine.sync_status()['synced']


def test_force_rebuild_reembeds_everything(live_engine, client):
    client.embedded_texts.clear()
    r = live_engine.reload(force=True)
    assert r['ok'] and r['embedded'] == len(client.embedded_texts) > 100
