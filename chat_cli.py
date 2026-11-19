"""Tes interaktif di terminal (tanpa WhatsApp). Ketik 'exit' untuk keluar."""

from memory import ConversationMemory
from rag_engine import RAGEngine
import os

engine = RAGEngine(os.getenv('KNOWLEDGE_BASE_PATH', 'knowledge_base_smk_taruna_warmadewa.csv'))
memory = ConversationMemory()

while True:
    q = input("\nKamu: ").strip()
    if q.lower() in ('exit', 'quit'):
        break
    r = engine.get_response(q, memory.get('cli'))
    if r['status'] == 'success':
        memory.add('cli', q, r['answer'])
    print(f"Bot : {r['answer']}")
    print(f"      [{r['status']} | top={r['top_similarity']:.2f} | "
          f"docs={[d['id'] for d in r['retrieved_docs']]} | query={r['query_used']!r}]")
