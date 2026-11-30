"""Pengujian RAGAS (ragas>=0.2) untuk 100 soal dari dataset_uji.csv. Jalankan 2_ground_truth.py dulu.
  pip install ragas langchain-openai
  python pengujian/3_ragas.py
Belum diuji di lingkungan penyusun (tanpa jaringan)."""
import asyncio, json, os, sys
from dotenv import load_dotenv
from _common import OUT

src = os.path.join(OUT, 'ragas_input.json')
if not os.path.exists(src): sys.exit('ragas_input.json belum ada: jalankan python pengujian/2_ground_truth.py dulu.')
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
from ragas import EvaluationDataset, evaluate
from ragas.run_config import RunConfig
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall, ResponseRelevancy

load_dotenv()
data = json.load(open(src, encoding='utf-8'))
kw = dict(api_key=os.getenv('AIVENE_API_KEY'), base_url=os.getenv('AIVENE_BASE_URL', 'https://api.aivene.com/v1'))
llm = LangchainLLMWrapper(ChatOpenAI(model=os.getenv('RAGAS_MODEL') or os.getenv('GENERATION_MODEL', 'gemini-2.5-flash-lite'), temperature=0, **kw))
emb = LangchainEmbeddingsWrapper(OpenAIEmbeddings(model=os.getenv('EMBEDDING_MODEL', 'text-embedding-3-large'), **kw))
# strictness=1: API hanya mengembalikan 1 generasi (bukan 3); prompt diadaptasi ke bahasa Indonesia
rel, fai = ResponseRelevancy(strictness=1), Faithfulness()
for m in (rel, fai): m.set_prompts(**asyncio.run(m.adapt_prompts('indonesian', llm)))
res = evaluate(EvaluationDataset.from_list(data),
               metrics=[LLMContextPrecisionWithReference(), LLMContextRecall(), rel, fai],
               llm=llm, embeddings=emb, run_config=RunConfig(timeout=180, max_workers=8, max_retries=5))
df = res.to_pandas(); df.to_csv(os.path.join(OUT, 'ragas_per_soal.csv'), index=False, encoding='utf-8-sig')
print('\nRAGAS: rata-rata skor (0-1)'); print(df.select_dtypes('number').mean().round(4).to_string())
print('\nPer soal: pengujian/hasil/ragas_per_soal.csv')
