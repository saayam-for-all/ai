"""Cache utilities for More Organizations results (#277)."""

import hashlib
import json

from utils.answer_cache import AnswerCache


DEFAULT_TTL_SECONDS = 300
DEFAULT_MAX_ENTRIES = 128


def build_org_search_cache_key(
    *,
    caller_scope: str,
    subject: str,
    description: str,
    location: str,
    category: str | None = None,
) -> str:
    """Build a deterministic key for a scoped organization search."""
    if not isinstance(caller_scope, str) or not caller_scope.strip():
        raise ValueError("Caller scope is required")

    if not isinstance(description, str) or not description.strip():
        raise ValueError("Description is required")

    payload = {
        "version": 1,
        "service": "search_orgs",
        "caller_scope": caller_scope,
        "subject": subject,
        "description": description,
        "location": location,
        "category": category,
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )

    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


MAX_ENTRY_BYTES = 256 * 1024


class OrganizationSearchCache:
    """Bounded TTL cache for successful organization search results."""

    def __init__(
        self,
        ttl_seconds=DEFAULT_TTL_SECONDS,
        max_entries=DEFAULT_MAX_ENTRIES,
        clock=None,
    ):
        kwargs = {
            "ttl_seconds": ttl_seconds,
            "max_entries": max_entries,
        }

        if clock is not None:
            kwargs["clock"] = clock

        self._cache = AnswerCache(**kwargs)

    @staticmethod
    def _is_cacheable(result):
        if not isinstance(result, dict):
            return False

        if "error" in result or "code" in result:
            return False

        organizations = result.get("organizations")

        if not isinstance(organizations, list) or not organizations:
            return False

        return all(
            isinstance(org, dict)
            and isinstance(org.get("organization_name"), str)
            and bool(org["organization_name"].strip())
            for org in organizations
        )

    def get(self, key):
        """Return an independent copy of an unexpired result."""
        serialized = self._cache.get(key)

        if serialized is None:
            return None

        try:
            result = json.loads(serialized)
        except (TypeError, ValueError):
            return None

        return result if self._is_cacheable(result) else None

    def put(self, key, result):
        """Store a structurally valid, nonempty organization result."""
        if not self._is_cacheable(result):
            return

        try:
            serialized = json.dumps(
                result,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

            if len(serialized.encode("utf-8")) > MAX_ENTRY_BYTES:
                return

        except (TypeError, ValueError, OverflowError):
            return

        self._cache.put(key, serialized)

    def clear(self):
        """Remove all cached organization results."""
        self._cache.clear()
