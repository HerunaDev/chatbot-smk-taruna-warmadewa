"""
Flask server: webhook WhatsApp (Fonnte) + RAG.

Keamanan:
  - /webhook   : wajib WEBHOOK_SECRET (query ?key=... atau header X-Webhook-Secret)
  - /admin/*   : dashboard KB, login ADMIN_PASSWORD + CSRF, hanya akses lokal (bukan via ngrok)
  - /test,/stats: wajib header X-API-Key = ADMIN_API_KEY (nonaktif jika tidak di-set)
  - Rate limit per nomor, dedupe retry, abaikan grup/pesan sendiri
  - Nomor di-mask pada log
"""

import json
import logging
import os
import secrets
import time
from datetime import datetime
from functools import wraps
from logging.handlers import RotatingFileHandler

from dotenv import load_dotenv
from flask import Flask, jsonify, request

from admin_kb import create_admin_blueprint
from fonnte_handler import FonnteHandler
from memory import ConversationMemory
from rag_engine import RAGEngine
from security import Deduper, RateLimiter, mask_number, safe_equal

load_dotenv()
logger = logging.getLogger(__name__)


def _conversation_logger():
    log_dir = os.getenv('LOG_DIR', 'logs')
    os.makedirs(log_dir, exist_ok=True)
    path = os.path.abspath(os.path.join(log_dir, 'conversations.jsonl'))
    conv = logging.getLogger('conversations')
    conv.setLevel(logging.INFO)
    conv.propagate = False
    if not any(getattr(h, 'baseFilename', None) == path for h in conv.handlers):
        h = RotatingFileHandler(path, maxBytes=5_000_000, backupCount=3, encoding='utf-8')
        h.setFormatter(logging.Formatter('%(message)s'))
        conv.addHandler(h)
    return conv


def create_app(engine=None, fonnte=None):
    webhook_secret = os.getenv('WEBHOOK_SECRET', '')
    admin_key = os.getenv('ADMIN_API_KEY', '')
    if len(webhook_secret) < 16:
        raise RuntimeError(
            "WEBHOOK_SECRET wajib di-set di .env (min 16 karakter). Buat dengan: "
            "python -c \"import secrets; print(secrets.token_urlsafe(32))\"")

    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 64 * 1024
    app.secret_key = os.getenv('SECRET_KEY') or secrets.token_hex(32)  # tanpa SECRET_KEY: login reset tiap restart
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      PERMANENT_SESSION_LIFETIME=8 * 3600)

    engine = engine or RAGEngine(
        kb_path=os.getenv('KNOWLEDGE_BASE_PATH', 'knowledge_base_smk_taruna_warmadewa.csv'))
    fonnte = fonnte or FonnteHandler()
    memory = ConversationMemory()
    limiter = RateLimiter(int(os.getenv('RATE_LIMIT_PER_MIN', 10)), 60)
    dedupe = Deduper()
    conv_log = _conversation_logger()

    def admin_required(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not admin_key:
                return jsonify(error='endpoint dinonaktifkan'), 503
            if not safe_equal(request.headers.get('X-API-Key', ''), admin_key):
                return jsonify(error='unauthorized'), 401
            return fn(*a, **kw)
        return wrapper

    def log_turn(sender, text, resp, t_recv=None, t_sent=None):
        conv_log.info(json.dumps({
            'ts': datetime.now().isoformat(timespec='seconds'),
            'recv': datetime.fromtimestamp(t_recv).isoformat(timespec='milliseconds') if t_recv else None,
            'sent': datetime.fromtimestamp(t_sent).isoformat(timespec='milliseconds') if t_sent else None,
            'rt': round(t_sent - t_recv, 3) if t_recv and t_sent else None,
            'from': mask_number(sender),
            'user': text,
            'bot': resp['answer'],
            'status': resp['status'],
            'top_similarity': resp['top_similarity'],
            'docs': [d['id'] for d in resp['retrieved_docs']],
            'query_used': resp.get('query_used'),
        }, ensure_ascii=False))

    @app.get('/')
    def home():
        return jsonify(status='ok')

    @app.post('/webhook')
    def webhook():
        t_recv = time.time()
        supplied = request.args.get('key') or request.headers.get('X-Webhook-Secret', '')
        if not safe_equal(supplied, webhook_secret):
            return jsonify(status='error', message='unauthorized'), 401
        try:
            data = request.get_json(silent=True) or request.form.to_dict()
            if not data:
                return jsonify(status='error', message='no data'), 400

            msg = fonnte.parse_incoming_message(data)
            sender, text = msg['from'], msg['body'].strip()
            masked = mask_number(sender)

            if not sender or not text:
                return jsonify(status='ignored', reason='empty'), 200
            if msg['is_group']:
                return jsonify(status='ignored', reason='group'), 200
            if msg['device'] and sender == msg['device']:
                return jsonify(status='ignored', reason='self'), 200
            if dedupe.seen(msg['id'], sender, text):
                return jsonify(status='ignored', reason='duplicate'), 200
            if not limiter.allow(sender):
                logger.warning("Rate limit: %s", masked)
                return jsonify(status='ignored', reason='rate_limited'), 200

            logger.info("Pesan masuk %s: %.100s", masked, text)
            resp = engine.get_response(text, memory.get(sender))
            if resp['status'] == 'success':
                memory.add(sender, text, resp['answer'])

            sent = fonnte.send_message(sender, resp['answer'])
            t_sent = time.time()
            if not sent['success']:
                logger.error("Gagal kirim ke %s: %s", masked, sent['error'])
            log_turn(sender, text, resp, t_recv, t_sent)
            return jsonify(status='success'), 200
        except Exception:
            logger.exception("Error di webhook")
            return jsonify(status='error', message='internal error'), 500

    @app.post('/test')
    @admin_required
    def test():
        query = (request.get_json(silent=True) or {}).get('query', '')
        if not query:
            return jsonify(error='query tidak boleh kosong'), 400
        return jsonify(query=query, response=engine.get_response(query)), 200

    @app.get('/stats')
    @admin_required
    def stats():
        return jsonify(engine.get_statistics()), 200

    app.register_blueprint(create_admin_blueprint(engine))
    return app


if __name__ == '__main__':
    from waitress import serve

    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    host, port = os.getenv('HOST', '127.0.0.1'), int(os.getenv('PORT', 5000))
    logger.info("Server di http://%s:%s (waitress)", host, port)
    serve(create_app(), host=host, port=port, threads=int(os.getenv('THREADS', 4)))
