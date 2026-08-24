"""Downloader engine tests (no real network — in-process ASGI server)."""
from __future__ import annotations

import asyncio
import hashlib
import secrets
from pathlib import Path

import httpx
import pytest

from app.downloader.manager import DownloadManager
from app.models import DownloadStatus as DS
from tests import mock_server
from tests.conftest import make_memory_manager, wait_for_status

PAYLOAD = secrets.token_bytes(2 * 1024 * 1024 + 12345)  # ~2 MB
GOOD_SHA = hashlib.sha256(PAYLOAD).hexdigest()


def _url(name: str) -> str:
    return f"http://testserver/files/{name}"


async def _seed(name: str = "game.zip", **scenario):
    mock_server.reset(files={name: PAYLOAD}, state={name: scenario} if scenario else {})
    return name


@pytest.fixture()
async def manager(tmp_path, transport):
    mgr = make_memory_manager(transport, download_dir=tmp_path / "dl")
    await mgr.start()
    yield mgr
    await mgr.shutdown()


# --------------------------------------------------------------- happy paths
async def test_normal_download_with_checksum(manager):
    await _seed()
    row, created = manager.create_download(
        url=_url("game.zip"), title="Example Game", sha256=GOOD_SHA,
        size_bytes=len(PAYLOAD), filename="example.zip",
    )
    assert created
    done = await wait_for_status(manager, row["download_id"], {DS.COMPLETED.value})
    assert done["downloaded_bytes"] == len(PAYLOAD)
    final = Path(done["file_path"])
    assert final.exists()
    assert final.read_bytes() == PAYLOAD
    assert not Path(done["part_path"]).exists()   # part renamed away
    assert mock_server.REQUESTS["game.zip"] == [None] or len(mock_server.REQUESTS["game.zip"]) >= 1


async def test_download_without_any_expectations(manager):
    # no checksum / size known — still completes (nothing to verify against)
    await _seed()
    row, _ = manager.create_download(url=_url("game.zip"), title="G")
    await wait_for_status(manager, row["download_id"], DS.COMPLETED.value)


# ---------------------------------------------------------------- verification
async def test_wrong_checksum_marks_verification_failed(manager):
    await _seed()
    bad = "0" * 64
    row, _ = manager.create_download(
        url=_url("game.zip"), title="G", sha256=bad, size_bytes=len(PAYLOAD),
    )
    done = await wait_for_status(manager, row["download_id"], DS.VERIFICATION_FAILED.value)
    assert "Checksum mismatch" in done["error"]
    assert Path(done["part_path"]).exists()          # kept for retry decision
    assert not Path(done["file_path"]).exists()      # NEVER renamed to final


async def test_retry_after_verification_failure_downloads_clean(manager):
    await _seed()
    row, _ = manager.create_download(url=_url("game.zip"), title="G", sha256="1" * 64)
    await wait_for_status(manager, row["download_id"], DS.VERIFICATION_FAILED.value)
    # fix the expectation, retry, expect success
    manager.repo.update(row["download_id"], expected_sha256=GOOD_SHA)
    manager.request_retry(row["download_id"])
    done = await wait_for_status(manager, row["download_id"], DS.COMPLETED.value)
    assert Path(done["file_path"]).read_bytes() == PAYLOAD


# ------------------------------------------------------------------- pausing
async def test_pause_and_resume(manager):
    name = await _seed("big.zip")
    payload = secrets.token_bytes(3 * 1024 * 1024)
    mock_server.FILES[name] = payload
    row, _ = manager.create_download(url=_url(name), title="G", filename="big.zip")

    downloading = await wait_for_status(manager, row["download_id"], DS.DOWNLOADING.value)
    assert downloading["downloaded_bytes"] < len(payload)  # mid-flight
    manager.request_pause(row["download_id"])
    paused = await wait_for_status(manager, row["download_id"], DS.PAUSED.value)
    part = Path(paused["part_path"])
    assert part.exists()
    assert paused["downloaded_bytes"] == part.stat().st_size

    manager.request_resume(row["download_id"])
    done = await wait_for_status(manager, row["download_id"], DS.COMPLETED.value)
    assert Path(done["file_path"]).read_bytes() == payload


# ------------------------------------------------------------------- resume
async def test_interrupted_download_resumes_from_offset(manager):
    await _seed("resume.zip", reset_after=64 * 1024)
    row, _ = manager.create_download(url=_url("resume.zip"), title="G", filename="resume.zip")
    # the first attempt dies mid-stream -> retries -> eventually completes
    done = await wait_for_status(manager, row["download_id"],
                                 {DS.COMPLETED.value, DS.WAITING_NETWORK.value, DS.RETRYING.value})
    done = await wait_for_status(manager, row["download_id"], DS.COMPLETED.value, timeout=30)
    assert Path(done["file_path"]).read_bytes() == PAYLOAD
    # at least one request carried a Range header (resume actually happened)
    ranges = mock_server.REQUESTS["resume.zip"]
    assert any(r and r.startswith("bytes=") for r in ranges), ranges


async def test_recovery_after_manager_restart(tmp_path, transport):
    """Simulate an app restart: .part file survives, new manager resumes it."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database import Base
    from app.models import SourceConfig
    from app.services import settings_service

    db_file = tmp_path / "restart.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with sf() as db:
        db.add(SourceConfig(id="mock", name="Mock", allowed_domains=["testserver"],
                            base_url="http://testserver", enabled=True))
        settings_service.save_overrides(db, {"download_dir": str(tmp_path / "dl")})
        db.commit()

    mock_server.reset(files={"restart.zip": PAYLOAD},
                          state={"restart.zip": {"delay": 0.004}})

    def make_mgr() -> "DownloadManager":
        mgr = DownloadManager(sf)
        mgr.set_client_factory(
            lambda: httpx.AsyncClient(transport=transport, base_url="http://testserver")
        )
        mgr.reload_settings()
        return mgr

    # --- phase 1: start downloading, then "crash" the process -----------------
    mgr = make_mgr()
    await mgr.start()
    row, _ = mgr.create_download(url=_url("restart.zip"), title="G", filename="restart.zip")
    dl_id = row["download_id"]
    part_path = Path(row["part_path"])

    # wait until the .part file holds real partial progress, then "crash"
    deadline = asyncio.get_event_loop().time() + 15
    while asyncio.get_event_loop().time() < deadline:
        size = part_path.stat().st_size if part_path.exists() else 0
        if 0 < size < len(PAYLOAD):
            break
        await asyncio.sleep(0.005)
    await mgr.shutdown()          # worker cancelled mid-download; .part remains

    part_bytes = part_path.stat().st_size if part_path.exists() else 0
    assert 0 < part_bytes < len(PAYLOAD), "partial progress should survive the restart"

    # --- phase 2: fresh manager recovers and finishes --------------------------
    mgr2 = make_mgr()
    await mgr2.start()
    try:
        done = await wait_for_status(mgr2, dl_id, DS.COMPLETED.value, timeout=30)
    finally:
        await mgr2.shutdown()
    assert done["downloaded_bytes"] == len(PAYLOAD)
    assert Path(done["file_path"]).read_bytes() == PAYLOAD
    # the second manager resumed instead of restarting from zero
    ranges = [r for r in mock_server.REQUESTS["restart.zip"] if r]
    assert ranges, "no Range request seen — download restarted instead of resuming"


# ---------------------------------------------------------------- HTTP errors
async def test_http_500_then_success(manager):
    await _seed("e500.zip", fail_status=500, remaining=1)
    row, _ = manager.create_download(url=_url("e500.zip"), title="G")
    done = await wait_for_status(manager, row["download_id"], DS.COMPLETED.value, timeout=30)
    assert Path(done["file_path"]).read_bytes() == PAYLOAD


async def test_http_503_retry(manager):
    await _seed("e503.zip", fail_status=503, remaining=2)
    row, _ = manager.create_download(url=_url("e503.zip"), title="G")
    done = await wait_for_status(manager, row["download_id"], DS.COMPLETED.value, timeout=30)
    assert done["status"] == DS.COMPLETED.value


async def test_http_429_respects_retry_after(manager):
    await _seed("e429.zip", fail_status=429, remaining=1, retry_after=1)
    row, _ = manager.create_download(url=_url("e429.zip"), title="G")
    done = await wait_for_status(manager, row["download_id"], DS.COMPLETED.value, timeout=30)
    assert done["status"] == DS.COMPLETED.value


async def test_http_404_is_permanent_failure(manager):
    mock_server.reset()
    row, _ = manager.create_download(url=_url("missing.zip"), title="G")
    done = await wait_for_status(manager, row["download_id"], DS.FAILED.value)
    assert "404" in done["error"]
    assert not Path(done["file_path"]).exists()


async def test_gives_up_after_max_attempts(manager):
    await _seed("dead.zip", fail_status=503, remaining=99)
    row, _ = manager.create_download(url=_url("dead.zip"), title="G")
    done = await wait_for_status(manager, row["download_id"], DS.FAILED.value, timeout=60)
    assert "attempts" in done["error"]


async def test_read_timeout_is_retried(tmp_path):
    """A server that stalls past the read timeout triggers retry, then success.

    Uses a real TCP socket (the ASGI transport does not model read timeouts).
    """
    payload = PAYLOAD[:512 * 1024]
    served = {"n": 0}

    async def handler(reader, writer):
        # read the full request head (+ body for probes)
        data = b""
        while b"\r\n\r\n" not in data:
            data += await reader.read(65536)
        served["n"] += 1
        if served["n"] == 1:
            try:
                writer.write(
                    b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nAccept-Ranges: bytes\r\n\r\n"
                    % len(payload)
                )
                await writer.drain()
                await asyncio.sleep(30)   # stall → client read timeout
            except (ConnectionError, RuntimeError):
                pass
            finally:
                writer.close()
            return
        body = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nAccept-Ranges: bytes\r\nETag: \"v1\"\r\n\r\n" % len(payload) + payload
        writer.write(body)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]

    manager = make_memory_manager(download_dir=tmp_path / "dl")  # real network client
    await manager.start()
    try:
        row, _ = manager.create_download(url=f"http://127.0.0.1:{port}/slow.bin", title="G")
        manager.repo.update(row["download_id"],
                            expected_sha256=hashlib.sha256(payload).hexdigest())
        done = await wait_for_status(
            manager, row["download_id"], DS.COMPLETED.value, timeout=30
        )
        assert Path(done["file_path"]).read_bytes() == payload
        assert served["n"] >= 2  # stalled once, then served fully
    finally:
        await manager.shutdown()
        server.close()
        await server.wait_closed()


# ------------------------------------------------------------------ no ranges
async def test_server_without_range_support_restarts_cleanly(manager):
    await _seed("norange.zip", no_range=True)
    row, _ = manager.create_download(url=_url("norange.zip"), title="G", sha256=GOOD_SHA)
    done = await wait_for_status(manager, row["download_id"], DS.COMPLETED.value)
    assert Path(done["file_path"]).read_bytes() == PAYLOAD


# ------------------------------------------------------------- user controls
async def test_cancel_removes_part_file(manager):
    await _seed("cancel.zip")
    row, _ = manager.create_download(url=_url("cancel.zip"), title="G", filename="cancel.zip")
    await wait_for_status(manager, row["download_id"], DS.DOWNLOADING.value)
    manager.request_cancel(row["download_id"])
    done = await wait_for_status(manager, row["download_id"], DS.CANCELLED.value)
    assert not Path(done["part_path"]).exists()


async def test_paused_download_via_api_flow(manager):
    await _seed("p.zip")
    row, _ = manager.create_download(url=_url("p.zip"), title="G")
    await wait_for_status(manager, row["download_id"], DS.DOWNLOADING.value)
    manager.request_pause(row["download_id"])
    await wait_for_status(manager, row["download_id"], DS.PAUSED.value)
    manager.request_resume(row["download_id"])
    await wait_for_status(manager, row["download_id"], DS.COMPLETED.value)


# ------------------------------------------------------------------- limits
async def test_insufficient_storage_refuses_to_start(manager, monkeypatch):
    """The pre-flight free-space check must refuse to even queue the download."""
    from app.services import storage as storage_svc

    def boom(*a, **k):
        raise storage_svc.StorageError("Not enough storage. Required: 80 GB, available: 25 GB.")

    monkeypatch.setattr(storage_svc, "ensure_free_space", boom)
    await _seed("huge.zip")
    with pytest.raises(storage_svc.StorageError, match="Not enough storage"):
        manager.create_download(url=_url("huge.zip"), title="G", size_bytes=80 * 1024**3)
    assert manager.repo.list() == []  # nothing queued


async def test_disk_runs_out_mid_download(manager, monkeypatch):
    """Free space disappearing mid-stream fails the download cleanly."""
    import app.downloader.worker as worker_mod
    from app.services.storage import StorageError

    calls = {"n": 0}

    def boom(directory, required):
        calls["n"] += 1
        if calls["n"] > 1:
            raise StorageError("Not enough storage. Required: 2 MB, available: 0 B.")

    await _seed("fill.zip")
    monkeypatch.setattr(worker_mod, "ensure_free_space", boom)
    monkeypatch.setattr(worker_mod, "_SPACE_CHECK_INTERVAL", 16 * 1024)  # check often
    row, _ = manager.create_download(url=_url("fill.zip"), title="G")
    done = await wait_for_status(manager, row["download_id"], DS.FAILED.value)
    assert "Not enough storage" in done["error"]
    assert not Path(done["file_path"]).exists()


async def test_max_file_size_limit(manager, tmp_path):
    from app.services import settings_service

    with manager.session_factory() as db:
        settings_service.save_overrides(db, {"max_file_size_gb": 0.000001})  # ~1KB
    manager.reload_settings()
    await _seed("toolarge.zip")
    row, _ = manager.create_download(url=_url("toolarge.zip"), title="G")
    done = await wait_for_status(manager, row["download_id"], DS.FAILED.value)
    assert "exceeds the configured maximum" in done["error"]


async def test_concurrency_is_capped(manager, monkeypatch):
    from app.downloader.worker import DownloadWorker

    active_peak = 0

    class SpyWorker(DownloadWorker):
        async def _download_pass(self, dl):
            nonlocal active_peak
            active_peak = max(active_peak, len(self.m._workers))
            return await super()._download_pass(dl)

    monkeypatch.setattr("app.downloader.manager.DownloadWorker", SpyWorker)
    for i in range(5):
        name = f"c{i}.zip"
        mock_server.FILES[name] = PAYLOAD[:512 * 1024]
        mock_server.REQUESTS.setdefault(name, [])
        mock_server.STATE[name] = {"delay": 0}  # fast — no artificial latency
        manager.create_download(url=_url(name), title=f"G{i}")
    for row in manager.repo.list():
        await wait_for_status(manager, row["download_id"], DS.COMPLETED.value, timeout=90)
    assert active_peak <= manager.effective.max_concurrent_downloads
