import threading
import time
import uuid
from typing import Any, Dict, Optional

from config import MAX_SESSIONS, SESSION_TTL_SECONDS


class InMemorySessionStore:
    """
    Privacy-first ephemeral in-memory store for extracted PDF text & quiz state.
    - Nothing is saved permanently to disk.
    - Entries expire automatically after SESSION_TTL_SECONDS.
    - Oldest entries are evicted once MAX_SESSIONS is exceeded.
    """

    def __init__(self, ttl_seconds: int = SESSION_TTL_SECONDS, max_sessions: int = MAX_SESSIONS):
        self._ttl = ttl_seconds
        self._max_sessions = max_sessions
        self._store: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def _cleanup_unlocked(self) -> None:
        now = time.time()
        expired = [k for k, v in self._store.items() if now - v["updated_at"] > self._ttl]
        for k in expired:
            self._store.pop(k, None)

        if len(self._store) >= self._max_sessions:
            sorted_keys = sorted(self._store.keys(), key=lambda k: self._store[k]["updated_at"])
            for k in sorted_keys[: len(self._store) - self._max_sessions + 1]:
                self._store.pop(k, None)

    def create(self, payload: Dict[str, Any]) -> str:
        doc_id = uuid.uuid4().hex
        now = time.time()
        with self._lock:
            self._cleanup_unlocked()
            self._store[doc_id] = {
                "data": payload,
                "created_at": now,
                "updated_at": now,
            }
        return doc_id

    def get(self, doc_id: str) -> Optional[Dict[str, Any]]:
        if not doc_id:
            return None
        with self._lock:
            self._cleanup_unlocked()
            entry = self._store.get(doc_id)
            if not entry:
                return None
            entry["updated_at"] = time.time()
            return entry["data"]

    def update(self, doc_id: str, updates: Dict[str, Any]) -> bool:
        if not doc_id:
            return False
        with self._lock:
            self._cleanup_unlocked()
            entry = self._store.get(doc_id)
            if not entry:
                return False
            entry["data"].update(updates)
            entry["updated_at"] = time.time()
            return True

    def delete(self, doc_id: str) -> bool:
        if not doc_id:
            return False
        with self._lock:
            return self._store.pop(doc_id, None) is not None


session_store = InMemorySessionStore()
