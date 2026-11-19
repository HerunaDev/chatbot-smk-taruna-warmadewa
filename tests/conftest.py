import os
import sys
import zlib
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                  'knowledge_base_smk_taruna_warmadewa.csv')


class FakeClient:
    """Embedding bag-of-words (hash) + chat palsu. Tanpa jaringan."""

    def __init__(self):
        self.embed_calls = 0
        self.embedded_texts = []
        self.chat_calls = []
        self.fail_embed = False
        self.fail_chat = False
        self.rewrite_to = None
        self.embeddings = SimpleNamespace(create=self._embed)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat))

    @staticmethod
    def vec(text, dim=256):
        v = np.zeros(dim)
        for t in str(text).lower().split():
            v[zlib.crc32(t.strip('?.,!').encode()) % dim] += 1
        return v.tolist()

    def _embed(self, model, input):
        self.embed_calls += 1
        if self.fail_embed:
            raise RuntimeError("boom")
        self.embedded_texts.extend(input)
        return SimpleNamespace(data=[SimpleNamespace(embedding=self.vec(t)) for t in input])

    def _chat(self, **kw):
        self.chat_calls.append(kw)
        if self.fail_chat:
            raise RuntimeError("boom")
        system = kw['messages'][0]['content']
        text = (self.rewrite_to or "rewritten") if 'PERTANYAAN TERAKHIR' in system else "JAWABAN-LLM"
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


@pytest.fixture
def client():
    return FakeClient()


@pytest.fixture
def engine(client, tmp_path):
    from rag_engine import RAGEngine
    return RAGEngine(KB, cache_file=str(tmp_path / 'cache.npz'), client=client)


@pytest.fixture
def kb_copy(tmp_path):
    import shutil
    p = tmp_path / 'kb.csv'
    shutil.copy(KB, p)
    return str(p)


@pytest.fixture
def live_engine(client, kb_copy, tmp_path, monkeypatch):
    """Engine di atas salinan KB yang boleh diubah."""
    import rag_engine
    monkeypatch.setattr(rag_engine.time, 'sleep', lambda s: None)
    from rag_engine import RAGEngine
    return RAGEngine(kb_copy, cache_file=str(tmp_path / 'c.npz'), client=client)
