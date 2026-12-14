"""Dashboard admin Knowledge Base: /admin/knowledge-base (login + CSRF + API JSON)."""

import os
import secrets
from datetime import datetime

from flask import (Blueprint, Response, abort, g, jsonify, redirect, render_template,
                   request, session, url_for)

from kb_manager import KBConflict, KBError, KBNotFound
from rag_engine import EmbeddingError
from security import RateLimiter, safe_equal
from unanswered import UnansweredInbox

IMPORT_MAX_BYTES = 2 * 1024 * 1024


def create_admin_blueprint(engine):
    bp = Blueprint('admin', __name__, url_prefix='/admin')
    password = os.getenv('ADMIN_PASSWORD', '')
    allow_remote = os.getenv('ADMIN_ALLOW_REMOTE', '').lower() in ('1', 'true', 'yes')
    login_limiter = RateLimiter(5, 300)
    test_limiter = RateLimiter(20, 60)  # panel uji memakai kuota API embedding
    inbox = UnansweredInbox(os.getenv('LOG_DIR', 'logs'))
    mgr = engine.manager

    @bp.before_request
    def guard():
        g.nonce = secrets.token_urlsafe(16)
        if not password:
            abort(404)  # admin nonaktif jika ADMIN_PASSWORD kosong
        # Request lewat proxy/ngrok membawa X-Forwarded-*; admin hanya untuk akses lokal.
        if not allow_remote and (request.headers.get('X-Forwarded-For') or request.headers.get('X-Forwarded-Host')):
            abort(403)
        if request.endpoint in ('admin.login', 'admin.login_post'):
            return None
        if not session.get('admin'):
            if request.path.startswith('/admin/api/'):
                return jsonify(error='unauthorized'), 401
            return redirect(url_for('admin.login'))
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            if not safe_equal(request.headers.get('X-CSRF-Token', ''), session.get('csrf', '')):
                return jsonify(error='csrf token salah, muat ulang halaman'), 403
            if request.path == '/admin/api/kb/import':
                request.max_content_length = IMPORT_MAX_BYTES
        return None

    @bp.after_request
    def secure_headers(resp):
        resp.headers['Cache-Control'] = 'no-store'
        resp.headers['X-Frame-Options'] = 'DENY'
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        resp.headers['Content-Security-Policy'] = (
            f"default-src 'none'; script-src 'nonce-{getattr(g, 'nonce', '')}'; "
            "style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; "
            "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        return resp

    @bp.errorhandler(KBError)
    def kb_error(e):
        code = 404 if isinstance(e, KBNotFound) else 409 if isinstance(e, KBConflict) else 400
        return jsonify(error=str(e)), code

    # ── Halaman ───────────────────────────────────────────────

    @bp.get('/')
    def index():
        return redirect(url_for('admin.page'))

    @bp.get('/login')
    def login():
        return render_template('admin_login.html', error=None, nonce=g.nonce)

    @bp.post('/login')
    def login_post():
        if not login_limiter.allow(request.remote_addr or '-'):
            return render_template('admin_login.html', error='Terlalu banyak percobaan. Coba lagi 5 menit.', nonce=g.nonce), 429
        if not safe_equal(request.form.get('password', ''), password):
            return render_template('admin_login.html', error='Password salah.', nonce=g.nonce), 401
        session.clear()
        session.permanent = True
        session['admin'] = True
        session['csrf'] = secrets.token_urlsafe(24)
        return redirect(url_for('admin.page'))

    @bp.post('/logout')
    def logout():
        session.clear()
        return jsonify(ok=True)

    @bp.get('/knowledge-base')
    def page():
        return render_template('admin_kb.html', csrf=session['csrf'], nonce=g.nonce)

    # ── API ───────────────────────────────────────────────────

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise KBError("Body JSON tidak valid")
        return data

    def fields(d):
        return d.get('kategori'), d.get('pertanyaan'), d.get('jawaban')

    def optional(d):
        """alasan (catatan audit) & base_version (cek tabrakan edit), keduanya opsional."""
        return {'alasan': d.get('alasan') or '', 'base_version': d.get('base_version')}

    @bp.get('/api/kb/entries')
    def entries():
        a = request.args
        return jsonify(
            entries=mgr.entries(status=a.get('status') or None, q=a.get('q') or None,
                                kategori=a.get('kategori') or None, edited_only=a.get('edited') == '1'),
            stats=mgr.stats(), categories=mgr.categories(), sync=engine.sync_status())

    @bp.get('/api/kb/entries/<eid>/history')
    def history(eid):
        return jsonify(id=eid, history=mgr.history(eid))

    @bp.post('/api/kb/entries')
    def add():
        d = body()
        entry = mgr.add(*fields(d), alasan=d.get('alasan') or '', variasi=d.get('variasi'),
                        sub_kategori=d.get('sub_kategori'))
        return jsonify(entry=entry, sync=engine.sync_status()), 201

    @bp.put('/api/kb/entries/<eid>')
    def edit(eid):
        d = body()
        entry = mgr.edit(eid, *fields(d), variasi=d.get('variasi'),
                         sub_kategori=d.get('sub_kategori'), **optional(d))
        return jsonify(entry=entry, changed=entry is not None, sync=engine.sync_status())

    @bp.post('/api/kb/entries/<eid>/deactivate')
    def deactivate(eid):
        d = request.get_json(silent=True) or {}
        return jsonify(entry=mgr.deactivate(eid, **optional(d)), sync=engine.sync_status())

    @bp.post('/api/kb/entries/<eid>/reactivate')
    def reactivate(eid):
        d = request.get_json(silent=True) or {}
        return jsonify(entry=mgr.reactivate(eid, alasan=d.get('alasan') or ''), sync=engine.sync_status())

    @bp.post('/api/kb/entries/<eid>/restore')
    def restore(eid):
        d = body()
        if d.get('version') in (None, ''):
            raise KBError("Versi yang dipulihkan wajib diisi")
        return jsonify(entry=mgr.restore(eid, d['version'], **optional(d)), sync=engine.sync_status()), 200

    @bp.post('/api/kb/rebuild')
    def rebuild():
        force = bool((request.get_json(silent=True) or {}).get('force'))
        return jsonify(result=engine.reload(force=force), sync=engine.sync_status())

    @bp.get('/api/kb/export')
    def export():
        name = f"knowledge_base_{datetime.now():%Y%m%d_%H%M}.csv"
        return Response(b'\xef\xbb\xbf' + mgr.export_csv().encode('utf-8'), mimetype='text/csv',
                        headers={'Content-Disposition': f'attachment; filename={name}'})

    @bp.post('/api/kb/import')
    def import_csv():
        f = request.files.get('file')
        if not f:
            raise KBError("File CSV tidak ada")
        raw = f.read()
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('cp1252', errors='replace')  # CSV dari Excel Windows
        preview = request.form.get('dry_run') == '1'
        return jsonify(summary=mgr.import_csv(text, dry_run=preview), sync=engine.sync_status())

    # ── Panel uji: lihat entri apa yang diambil bot ───────────

    @bp.post('/api/kb/test')
    def test_query():
        d = body()
        query = " ".join(str(d.get('query') or '').split())
        if not query:
            raise KBError("Pertanyaan uji tidak boleh kosong")
        if not test_limiter.allow('admin'):
            return jsonify(error='Terlalu sering menguji. Tunggu sebentar.'), 429
        try:
            results = engine.search(query)
            answer = None
            if d.get('answer') and any(r['used'] for r in results):
                answer = engine.generate(query, [r for r in results if r['used']])
        except EmbeddingError as e:
            return jsonify(error=f'Embedding gagal: {e}'), 502
        for r in results:
            r.pop('index', None)
        return jsonify(query=query, threshold=engine.threshold, top_k=engine.top_k, results=results,
                       matched=any(r['used'] for r in results), answer=answer)

    # ── Kotak pertanyaan belum terjawab ───────────────────────

    @bp.get('/api/kb/unanswered')
    def unanswered():
        known = [e['Pertanyaan'] for e in mgr.active_entries()]
        items = inbox.items(known)
        return jsonify(items=items, count=len(items))

    @bp.post('/api/kb/unanswered/resolve')
    def unanswered_resolve():
        d = body()
        q, status = str(d.get('question') or '').strip(), d.get('status')
        if not q or status not in ('ditambahkan', 'diabaikan'):
            raise KBError("Data tidak valid")
        inbox.resolve(q, status)
        return jsonify(ok=True)

    return bp
