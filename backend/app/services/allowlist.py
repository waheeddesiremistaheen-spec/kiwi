"""Compute the download host allowlist from registered sources + settings."""
from __future__ import annotations

from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import SourceConfig
from app.services import settings_service


def _server_hosts() -> set[str]:
    hosts = set()
    for url in (
        settings.server_base_url,
        f"http://127.0.0.1:{settings.backend_port}",
        f"http://localhost:{settings.backend_port}",
    ):
        try:
            h = urlparse(url).hostname
        except ValueError:
            h = None
        if h:
            hosts.add(h.lower())
    return hosts


def allowed_hosts(db: Session) -> set[str]:
    """Hosts permitted for downloads: enabled sources + user extras + this backend."""
    hosts: set[str] = set(settings.extra_allowed_host_list)
    overrides = settings_service.load_overrides(db)
    raw_extra = overrides.get("extra_allowed_hosts", "")
    if raw_extra:
        hosts.update(h.strip().lower() for h in raw_extra.split(",") if h.strip())

    for src in db.execute(select(SourceConfig)).scalars():
        if not src.enabled:
            continue
        for d in src.allowed_domains or []:
            if d and d.strip():
                hosts.add(d.strip().lower())
        if src.base_url:
            try:
                h = urlparse(src.base_url).hostname
            except ValueError:
                h = None
            if h:
                hosts.add(h.lower())

    # demo files are served by this backend itself
    hosts.update(_server_hosts())
    return {h for h in hosts if h}
