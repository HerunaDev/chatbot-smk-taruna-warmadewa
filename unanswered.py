"""Kotak pertanyaan belum terjawab: baca log percakapan, ambil status `no_match`, kelompokkan."""

import hashlib
import json
import os
import re
import threading

STATE_FILE = 'unanswered_state.json'


def _canon(text):
    """Huruf kecil tanpa tanda baca/spasi ganda, agar 'Ada beasiswa?' = 'ada  beasiswa'."""
    return ' '.join(re.sub(r'[^\w\s]', ' ', str(text).lower()).split())


def question_key(text):
    return hashlib.sha1(_canon(text).encode('utf-8')).hexdigest()[:16]


class UnansweredInbox:

    def __init__(self, log_dir, log_name='conversations.jsonl', backups=3):
        self.log_dir = log_dir
        self.paths = [os.path.join(log_dir, log_name)] + [os.path.join(log_dir, f'{log_name}.{i}') for i in range(1, backups + 1)]
        self.state_path = os.path.join(log_dir, STATE_FILE)
        self._lock = threading.Lock()

    def _state(self):
        try:
            with open(self.state_path, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _lines(self):
        for path in self.paths:
            try:
                with open(path, encoding='utf-8') as f:
                    yield from f
            except OSError:
                continue

    def items(self, known_questions=()):
        """Daftar pertanyaan unik (terbanyak dulu). Yang sudah ditangani/diabaikan atau
        sudah ada di KB aktif tidak ditampilkan."""
        state = self._state()
        known = {_canon(q) for q in known_questions}
        groups = {}
        for line in self._lines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if not isinstance(r, dict) or r.get('status') != 'no_match':
                continue
            text = " ".join(str(r.get('query_used') or r.get('user') or '').split())
            if not text or _canon(text) in known:
                continue
            k = question_key(text)
            if k in state:
                continue
            g = groups.setdefault(k, {'key': k, 'question': text, 'count': 0, 'first_seen': r.get('ts', ''),
                                      'last_seen': r.get('ts', ''), 'original': ''})
            g['count'] += 1
            ts = r.get('ts', '')
            g['first_seen'], g['last_seen'] = min(g['first_seen'] or ts, ts), max(g['last_seen'], ts)
            orig = " ".join(str(r.get('user') or '').split())
            if orig and _canon(orig) != _canon(text):
                g['original'] = orig
        return sorted(groups.values(), key=lambda g: (-g['count'], g['question']))[:200]

    def resolve(self, text, status):
        """status: 'ditambahkan' (sudah masuk KB) atau 'diabaikan'."""
        if status not in ('ditambahkan', 'diabaikan'):
            raise ValueError('status tidak valid')
        os.makedirs(self.log_dir, exist_ok=True)
        with self._lock:
            st = self._state()
            st[question_key(text)] = status
            tmp = self.state_path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(st, f, ensure_ascii=False)
            os.replace(tmp, self.state_path)
