"""Memori percakapan singkat per pengguna (in-memory, TTL)."""

import threading
import time
from collections import OrderedDict


class ConversationMemory:
    def __init__(self, max_turns: int = 3, ttl: float = 1800.0, max_users: int = 5000):
        self.max_turns = max_turns
        self.ttl = ttl
        self.max_users = max_users
        self._data = OrderedDict()  # user -> (last_ts, [(q, a), ...])
        self._lock = threading.Lock()

    def get(self, user: str):
        now = time.monotonic()
        with self._lock:
            item = self._data.get(user)
            if not item:
                return []
            ts, turns = item
            if now - ts > self.ttl:
                del self._data[user]
                return []
            return list(turns)

    def add(self, user: str, question: str, answer: str):
        now = time.monotonic()
        with self._lock:
            _, turns = self._data.pop(user, (now, []))
            turns = (turns + [(question, answer)])[-self.max_turns:]
            self._data[user] = (now, turns)
            while len(self._data) > self.max_users:
                self._data.popitem(last=False)
