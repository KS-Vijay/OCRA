import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from pydantic import BaseModel


class ProviderProvenance(BaseModel):
    """Attribution, acquisition timestamp, and staleness metadata per data feed."""

    agency: str
    dataset: str
    access_tier: str
    acquired_at: str
    is_live: bool = True
    is_stale: bool = False
    note: Optional[str] = None


class TTLCache:
    """In-process TTL cache with stale-fallback support (P0 Redis equivalent)."""

    def __init__(self, ttl_seconds: int = 900) -> None:
        self.ttl_seconds = ttl_seconds
        self._store: Dict[str, Tuple[float, Any]] = {}

    def get(self, key: str, allow_stale: bool = False) -> Tuple[Optional[Any], bool]:
        entry = self._store.get(key)
        if not entry:
            return None, False
        stored_at, value = entry
        is_stale = (time.monotonic() - stored_at) > self.ttl_seconds
        if is_stale and not allow_stale:
            return None, True
        return value, is_stale

    def set(self, key: str, value: Any) -> None:
        self._store[key] = (time.monotonic(), value)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
