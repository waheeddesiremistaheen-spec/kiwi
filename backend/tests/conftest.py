"""Test configuration.

Environment overrides are applied BEFORE any app import so that module-level
settings/engine point at a temporary directory.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="kiwihub-tests-"))
os.environ.setdefault("KH_DATA_DIR", str(TMP / "data"))
os.environ.setdefault("KH_DOWNLOAD_DIR", str(TMP / "downloads"))
os.environ.setdefault("KH_LOG_DIR", str(TMP / "logs"))
os.environ.setdefault("KH_SERVER_BASE_URL", "http://127.0.0.1:8765")
os.environ.setdefault("KH_BACKEND_PORT", "8765")
os.environ.setdefault("KH_RETRY_BASE_DELAY_SECONDS", "0.2")
os.environ.setdefault("KH_MAX_RETRY_DELAY_SECONDS", "1.0")
os.environ.setdefault("KH_NETWORK_MAX_WAIT_SECONDS", "8")
os.environ.setdefault("KH_READ_TIMEOUT_SECONDS", "1.5")
os.environ.setdefault("KH_CONNECT_TIMEOUT_SECONDS", "2")
os.environ.setdefault("KH_SCRAPER_DEFAULT_DELAY_SECONDS", "0")

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base  # noqa: E402
from app.downloader.manager import DownloadManager  # noqa: E402
from app.models import SourceConfig  # noqa: E402
from tests import mock_server  # noqa: E402


@pytest.fixture()
def transport():
    return httpx.ASGITransport(app=mock_server.app)


def client_factory(transport):
    return lambda: httpx.AsyncClient(transport=transport, base_url="http://testserver")


def make_memory_manager(transport=None, download_dir: Path | None = None,
                        db_path: Path | None = None) -> DownloadManager:
    """A DownloadManager backed by a fresh SQLite database.

    A *file* database (WAL) is used even in tests: the download workers touch
    the DB from ``asyncio.to_thread`` threads, and a single shared in-memory
    connection would be unsafe under concurrency.
    """
    if db_path is None:
        db_path = Path(tempfile.mkdtemp(prefix="kh-mgr-")) / "manager.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )
    Base.metadata.create_all(engine)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with sf() as db:
        db.add(SourceConfig(
            id="mock",
            name="Mock source",
            kind="scraper",
            base_url="http://testserver",
            allowed_domains=["testserver"],
            license_status="authorized",
            enabled=True,
        ))
        db.commit()
    manager = DownloadManager(sf)
    if transport is not None:
        manager.set_client_factory(client_factory(transport))
    if download_dir is not None:
        from app.services import settings_service

        with sf() as db:
            settings_service.save_overrides(db, {"download_dir": str(download_dir)})
        manager.reload_settings()
    return manager


async def wait_for_status(manager: DownloadManager, download_id: str, statuses,
                          timeout: float = 20.0, interval: float = 0.05) -> dict:
    import time

    if isinstance(statuses, str):
        statuses = {statuses}
    statuses = set(statuses)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = manager.repo.get(download_id)
        if row and row["status"] in statuses:
            return row
        await __import__("asyncio").sleep(interval)
    row = manager.repo.get(download_id)
    raise AssertionError(
        f"download did not reach {sorted(statuses)} within {timeout}s — "
        f"status={row and row['status']} error={row and row['error']}"
    )
