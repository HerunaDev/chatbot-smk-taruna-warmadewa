"""Helper keamanan: perbandingan aman, masking nomor, rate limit, dedupe."""

import hashlib
import hmac
import re
import threading
import time
from collections import OrderedDict, deque


def safe_equal(a: str, b: str) -> bool:
    """Perbandingan constant-time (anti timing attack)."""
    return hmac.compare_digest((a or "").encode(), (b or "").encode())


def mask_number(number: str) -> str:
    """628123456789 -> 62812****6789 (untuk log)."""
    digits = re.sub(r"\D", "", number or "")
    if len(digits) <= 8:
        return "*" * len(digits)
    return f"{digits[:5]}{'*' * (len(digits) - 9)}{digits[-4:]}"


class RateLimiter:
    """Sliding window per kunci (nomor pengirim)."""

    def __init__(self, max_events: int = 10, window: float = 60.0, max_keys: int = 10000):
        self.max_events = max_events
        self.window = window
        self.max_keys = max_keys
        self._events = OrderedDict()
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._events.pop(key, None) or deque()
            while q and now - q[0] > self.window:
                q.popleft()
            allowed = len(q) < self.max_events
            if allowed:
                q.append(now)
            self._events[key] = q
            while len(self._events) > self.max_keys:
                self._events.popitem(last=False)
            return allowed


class Deduper:
    """Abaikan webhook ganda (retry Fonnte).

    Pakai ID pesan jika ada (TTL panjang); jika tidak, pakai (pengirim+isi)
    dengan TTL pendek supaya user yang sengaja kirim ulang tetap dilayani.
    """

    def __init__(self, id_ttl: float = 600.0, content_ttl: float = 3.0, max_items: int = 10000):
        self.id_ttl = id_ttl
        self.content_ttl = content_ttl
        self.max_items = max_items
        self._seen = OrderedDict()
        self._lock = threading.Lock()

    def seen(self, msg_id, sender: str, text: str) -> bool:
        now = time.monotonic()
        if msg_id:
            key, ttl = "id:" + str(msg_id), self.id_ttl
        else:
            key = "c:" + hashlib.sha256(f"{sender}|{text}".encode()).hexdigest()
            ttl = self.content_ttl
        with self._lock:
            ts = self._seen.get(key)
            if ts is not None and now - ts < ttl:
                return True
            self._seen.pop(key, None)
            self._seen[key] = now
            while len(self._seen) > self.max_items:
                self._seen.popitem(last=False)
            return False
