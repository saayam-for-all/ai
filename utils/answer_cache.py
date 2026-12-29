"""Bounded, container-local TTL cache for initial generated answers."""

import hashlib
import json
from collections import OrderedDict
from threading import Lock
from time import monotonic

DEFAULT_TTL_SECONDS = 900
DEFAULT_MAX_ENTRIES = 128


def build_answer_cache_key(
    *,
    request_id: str,
    caller_identity: str,
    category: str,
    subject: str,
    description: str,
    location=None,
    gender=None,
    age=None,
) -> str:
    """Build a deterministic key for an authorized initial request."""
    if (
        not isinstance(request_id, str)
        or not request_id.strip()
        or not isinstance(caller_identity, str)
        or not caller_identity.strip()
    ):
        raise ValueError("Request and caller identity are required")

    payload = {
        "version": 1,
        "request_id": request_id,
        "caller_identity": caller_identity,
        "category": category,
        "subject": subject,
        "description": description,
        "location": location,
        "gender": gender,
        "age": age,
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class AnswerCache:
    """Store successful answers for a limited time and capacity."""

    def __init__(
        self,
        ttl_seconds=DEFAULT_TTL_SECONDS,
        max_entries=DEFAULT_MAX_ENTRIES,
        clock=monotonic,
    ):
        if ttl_seconds <= 0:
            raise ValueError("Cache TTL must be positive")

        if max_entries <= 0:
            raise ValueError("Cache capacity must be positive")

        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._clock = clock
        self._entries = OrderedDict()
        self._lock = Lock()

    def _remove_expired(self, now):
        expired = [
            key for key, (_, expires_at) in self._entries.items() if expires_at <= now
        ]

        for key in expired:
            del self._entries[key]

    def get(self, key):
        """Return an unexpired cached answer, or None."""
        with self._lock:
            self._remove_expired(self._clock())

            if key not in self._entries:
                return None

            answer, _ = self._entries[key]
            self._entries.move_to_end(key)

            return answer

    def put(self, key, answer):
        """Store a non-empty answer and enforce the cache capacity."""
        if not isinstance(answer, str) or not answer.strip():
            return

        with self._lock:
            now = self._clock()
            self._remove_expired(now)

            self._entries[key] = (
                answer,
                now + self._ttl,
            )
            self._entries.move_to_end(key)

            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def clear(self):
        """Remove all cached answers."""
        with self._lock:
            self._entries.clear()
