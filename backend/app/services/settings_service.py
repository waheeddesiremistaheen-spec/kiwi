"""Runtime settings service.

Environment/.env values are the defaults; anything the user changes through the
Settings UI is persisted in the ``app_settings`` table and takes precedence.
"""
from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import AppSetting

_LOCK = threading.Lock()

# Settings the user may change at runtime through the API.
_RUNTIME_KEYS: dict[str, str] = {
    "download_dir": "download_dir",
    "max_concurrent_downloads": "max_concurrent_downloads",
    "max_file_size_gb": "max_file_size_gb",
    "admin_token": "admin_token",
    "allow_local_hosts": "allow_local_hosts",
    "extra_allowed_hosts": "extra_allowed_hosts",
    "scraper_default_delay_seconds": "scraper_default_delay_seconds",
    "scraper_default_concurrency": "scraper_default_concurrency",
    "verify_checksums": "verify_checksums",
}

_BOOL_KEYS = {"allow_local_hosts", "verify_checksums"}
_INT_KEYS = {"max_concurrent_downloads"}
_FLOAT_KEYS = {"max_file_size_gb", "scraper_default_delay_seconds", "scraper_default_concurrency"}


class EffectiveSettings:
    """Env defaults merged with persisted overrides."""

    def __init__(self, base: Settings, overrides: dict[str, str]):
        self._base = base
        self._overrides = overrides

    def get(self, key: str) -> Any:
        if key in _RUNTIME_KEYS and key in self._overrides:
            raw = self._overrides[key]
            if key in _BOOL_KEYS:
                return raw.lower() in ("1", "true", "yes", "on")
            if key in _INT_KEYS:
                return int(float(raw))
            if key in _FLOAT_KEYS:
                return float(raw)
            return raw
        return getattr(self._base, key)

    # convenience accessors -------------------------------------------------
    @property
    def download_dir(self) -> str:
        return str(self.get("download_dir"))

    @property
    def chunk_size_bytes(self) -> int:
        return int(self.get("chunk_size_bytes"))

    @property
    def retry_base_delay_seconds(self) -> float:
        return float(self.get("retry_base_delay_seconds"))

    @property
    def max_retry_delay_seconds(self) -> float:
        return float(self.get("max_retry_delay_seconds"))

    @property
    def max_http_attempts(self) -> int:
        return int(self.get("max_http_attempts"))

    @property
    def network_max_wait_seconds(self) -> float:
        return float(self.get("network_max_wait_seconds"))

    @property
    def read_timeout_seconds(self) -> float:
        return float(self.get("read_timeout_seconds"))

    @property
    def max_concurrent_downloads(self) -> int:
        return int(self.get("max_concurrent_downloads"))

    @property
    def admin_token(self) -> str:
        return str(self.get("admin_token") or "")

    @property
    def allow_local_hosts(self) -> bool:
        return bool(self.get("allow_local_hosts"))

    @property
    def extra_allowed_hosts_list(self) -> list[str]:
        raw = str(self.get("extra_allowed_hosts") or "")
        return [h.strip().lower() for h in raw.split(",") if h.strip()]

    @property
    def max_file_size_bytes(self) -> int | None:
        gb = float(self.get("max_file_size_gb") or 0)
        return int(gb * 1024**3) if gb > 0 else None

    @property
    def verify_checksums(self) -> bool:
        return bool(self.get("verify_checksums"))

    def as_dict(self) -> dict:
        base = self._base.model_dump()
        out: dict[str, Any] = {}
        for key in _RUNTIME_KEYS:
            out[key] = self.get(key)
        for key, value in base.items():
            out.setdefault(key, value)
        # hide the token value itself; expose only whether auth is on
        out["admin_auth_enabled"] = bool(self.admin_token)
        out.pop("admin_token", None)
        return out


def load_overrides(db: Session) -> dict[str, str]:
    rows = db.execute(select(AppSetting)).scalars().all()
    return {r.key: r.value for r in rows if r.key in _RUNTIME_KEYS}


def save_overrides(db: Session, changes: dict[str, Any]) -> dict[str, str]:
    """Persist (a subset of) runtime settings; returns stored overrides."""
    with _LOCK:
        for key, value in changes.items():
            if key not in _RUNTIME_KEYS:
                raise ValueError(f"unknown or read-only setting: {key}")
            if key in _BOOL_KEYS and isinstance(value, bool):
                value = "true" if value else "false"
            db.merge(AppSetting(key=key, value=str(value)))
        db.commit()
        return load_overrides(db)
