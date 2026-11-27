from __future__ import annotations

import json
import logging
import threading
import time
from typing import Protocol

import httpx

from backend.core.config import Settings

logger = logging.getLogger(__name__)


class VaultStore(Protocol):
    backend_name: str

    def set_json(self, key: str, value: dict[str, str], ttl_seconds: int) -> None: ...
    def get_json(self, key: str) -> dict[str, str] | None: ...
    def delete(self, key: str) -> None: ...


class InMemoryTTLStore:
    backend_name = "memory_ttl"

    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def _evict_expired(self, now: float) -> None:
        expired = [k for k, (exp, _) in self._data.items() if exp <= now]
        for key in expired:
            del self._data[key]

    def set_json(self, key: str, value: dict[str, str], ttl_seconds: int) -> None:
        now = time.monotonic()
        encoded = json.dumps(value, ensure_ascii=False)
        with self._lock:
            self._evict_expired(now)
            self._data[key] = (now + max(1, ttl_seconds), encoded)

    def get_json(self, key: str) -> dict[str, str] | None:
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            exp, encoded = item
            if exp <= now:
                del self._data[key]
                return None
            return json.loads(encoded)

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)


class UpstashRedisStore:
    backend_name = "upstash_redis"

    def __init__(
        self,
        rest_url: str,
        rest_token: str,
        fallback: InMemoryTTLStore | None = None,
    ) -> None:
        self._base_url = rest_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {rest_token}"}
        self._fallback = fallback or InMemoryTTLStore()

    def _command(self, args: list[object]) -> object:
        response = httpx.post(
            self._base_url,
            headers=self._headers,
            json=args,
            timeout=3.0,
        )
        response.raise_for_status()
        payload = response.json()
        return payload.get("result")

    def set_json(self, key: str, value: dict[str, str], ttl_seconds: int) -> None:
        encoded = json.dumps(value, ensure_ascii=False)
        try:
            self._command(["SET", key, encoded, "EX", max(1, ttl_seconds)])
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Upstash SET failed, falling back to memory TTL store: %s", exc)
            self._fallback.set_json(key, value, ttl_seconds)

    def get_json(self, key: str) -> dict[str, str] | None:
        try:
            raw = self._command(["GET", key])
            if isinstance(raw, str):
                return json.loads(raw)
            return None
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Upstash GET failed, falling back to memory TTL store: %s", exc)
            return self._fallback.get_json(key)

    def delete(self, key: str) -> None:
        try:
            self._command(["DEL", key])
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Upstash DEL failed: %s", exc)
        self._fallback.delete(key)


_DEFAULT_MEMORY_STORE = InMemoryTTLStore()


def get_vault_store(settings: Settings) -> VaultStore:
    if settings.has_upstash and settings.upstash_redis_rest_url and settings.upstash_redis_rest_token:
        return UpstashRedisStore(
            rest_url=settings.upstash_redis_rest_url,
            rest_token=settings.upstash_redis_rest_token,
            fallback=_DEFAULT_MEMORY_STORE,
        )
    return _DEFAULT_MEMORY_STORE
