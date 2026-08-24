"""Download manager: persistent queue, concurrency scheduler, live events,
startup recovery and filesystem bookkeeping.

All downloads run inside the backend process (never the browser), so they
survive page refreshes and can be recovered after an application restart.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse, unquote

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings as env_settings
from app.database import SessionLocal
from app.downloader.worker import DownloadWorker
from app.models import Download, DownloadStatus
from app.services import json_export, settings_service
from app.services.logger import get_logger
from app.services.security import sanitize_filename, validate_download_url

log = get_logger("downloader")

_RESUMABLE_AT_STARTUP = {
    DownloadStatus.QUEUED.value,
    DownloadStatus.CONNECTING.value,
    DownloadStatus.DOWNLOADING.value,
    DownloadStatus.WAITING_NETWORK.value,
    DownloadStatus.RETRYING.value,
    DownloadStatus.VERIFYING.value,
}


class DownloadRepo:
    """Thin synchronous persistence layer over the Download table."""

    def __init__(self, session_factory: sessionmaker):
        self._sf = session_factory

    def _session(self) -> Session:
        return self._sf()

    def get(self, download_id: str) -> dict | None:
        with self._session() as db:
            row = db.get(Download, download_id)
            return row.as_dict() if row else None

    def list(self, statuses: list[str] | None = None, limit: int | None = None) -> list[dict]:
        with self._session() as db:
            q = select(Download).order_by(Download.priority, Download.created_at)
            if statuses:
                q = q.where(Download.status.in_(statuses))
            if limit:
                q = q.limit(limit)
            return [r.as_dict() for r in db.execute(q).scalars()]

    def update(self, download_id: str, **fields) -> dict:
        with self._session() as db:
            row = db.get(Download, download_id)
            if row is None:
                raise KeyError(f"download {download_id} not found")
            for key, value in fields.items():
                setattr(row, key, value)
            db.commit()
            db.refresh(row)
            return row.as_dict()

    def create(self, **fields) -> dict:
        with self._session() as db:
            row = Download(**fields)
            db.add(row)
            db.commit()
            return row.as_dict()

    def delete(self, download_id: str) -> dict | None:
        with self._session() as db:
            row = db.get(Download, download_id)
            if row is None:
                return None
            data = row.as_dict()
            db.delete(row)
            db.commit()
            return data


class DownloadManager:
    def __init__(self, session_factory: sessionmaker | None = None):
        self.session_factory = session_factory or SessionLocal
        self.repo = DownloadRepo(self.session_factory)
        self._workers: dict[str, DownloadWorker] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._subscribers: set[asyncio.Queue] = set()
        self._wake = asyncio.Event()
        self._scheduler_task: asyncio.Task | None = None
        self._running = False
        self.effective: settings_service.EffectiveSettings
        self._allowed_hosts: set[str] = set()
        self._client_factory: Callable[[], httpx.AsyncClient] | None = None
        self.reload_settings()

    # ------------------------------------------------------------------ setup
    def reload_settings(self) -> None:
        """Refresh effective settings + allowlist from the database."""
        with self.session_factory() as db:
            overrides = settings_service.load_overrides(db)
            base = env_settings.model_copy()
            eff = settings_service.EffectiveSettings(base, overrides)
            from app.services.allowlist import allowed_hosts

            self._allowed_hosts = allowed_hosts(db)
        self.effective = eff
        self.kick()

    def set_client_factory(self, factory: Callable[[], httpx.AsyncClient]) -> None:
        """Test hook: provide httpx clients with a custom transport."""
        self._client_factory = factory

    def new_client(self) -> httpx.AsyncClient:
        if self._client_factory:
            return self._client_factory()
        return httpx.AsyncClient(
            timeout=httpx.Timeout(
                self.effective.get("connect_timeout_seconds"),
                read=self.effective.get("read_timeout_seconds"),
                write=30.0,
                pool=self.effective.get("connect_timeout_seconds"),
            ),
            limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
            follow_redirects=True,
            headers={"User-Agent": env_settings.scraper_user_agent},
        )

    def check_redirect_allowed(self, response: httpx.Response) -> bool:
        if not response.history:
            return True
        from app.services.security import validate_redirect_url

        return validate_redirect_url(str(response.url), allowed_hosts=self.allowed_hosts_now)

    @property
    def allowed_hosts_now(self) -> set[str]:
        return self._allowed_hosts

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self.recover_interrupted()
        self._scheduler_task = asyncio.create_task(self._scheduler_loop(), name="dl-scheduler")
        await self.export_state()
        log.info(
            "download manager started",
            extra={"ctx": {"recovered": True, "hosts": sorted(self._allowed_hosts)}},
        )

    async def shutdown(self) -> None:
        self._running = False
        self.kick()
        for task in self._tasks.values():
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        if self._scheduler_task:
            self._scheduler_task.cancel()
            await asyncio.gather(self._scheduler_task, return_exceptions=True)
        # mark anything still mid-flight as queued so the next boot resumes it
        for dl in self.repo.list():
            if dl["status"] in _RESUMABLE_AT_STARTUP:
                self.repo.update(dl["download_id"], status=DownloadStatus.QUEUED.value)
        await self.export_state()
        log.info("download manager stopped")

    # ------------------------------------------------------------- recovery
    def recover_interrupted(self) -> list[dict]:
        """Startup recovery: find incomplete downloads, inspect .part files,
        resume when the server supports ranges (checked again by the worker)."""
        recovered: list[dict] = []
        for dl in self.repo.list():
            status = dl["status"]
            part = Path(dl["part_path"])
            if status in _RESUMABLE_AT_STARTUP:
                actual = part.stat().st_size if part.exists() else 0
                self.repo.update(
                    dl["download_id"],
                    status=DownloadStatus.QUEUED.value,
                    downloaded_bytes=actual,
                    speed_bps=0,
                    eta_seconds=None,
                    message="Recovered after restart" + (f" — resuming from {actual / 1e6:.1f} MB" if actual else ""),
                )
                recovered.append(dl)
            elif status == DownloadStatus.PAUSED.value and part.exists():
                # keep paused but make the byte count truthful
                self.repo.update(dl["download_id"], downloaded_bytes=part.stat().st_size)
        if recovered:
            log.info("recovered %d interrupted downloads", len(recovered))
        return recovered

    # -------------------------------------------------------------- scheduler
    def kick(self) -> None:
        self._wake.set()

    async def _scheduler_loop(self) -> None:
        while self._running:
            try:
                self._tick()
            except Exception:  # pragma: no cover
                log.exception("scheduler tick failed")
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=0.5)
            except asyncio.TimeoutError:
                pass
            self._wake.clear()

    def _tick(self) -> None:
        max_concurrent = max(1, int(self.effective.max_concurrent_downloads))
        slots = max_concurrent - len(self._workers)
        if slots <= 0:
            return
        queued = self.repo.list(statuses=[DownloadStatus.QUEUED.value])
        for dl in queued:
            if slots <= 0:
                break
            if dl["download_id"] in self._workers:
                continue
            self._spawn(dl["download_id"])
            slots -= 1

    def _spawn(self, download_id: str) -> None:
        worker = DownloadWorker(self, download_id)
        self._workers[download_id] = worker

        async def _runner():
            try:
                await worker.run()
            except asyncio.CancelledError:
                pass
            finally:
                self._workers.pop(download_id, None)
                self.kick()

        self._tasks[download_id] = asyncio.create_task(_runner(), name=f"dl-{download_id}")

    @property
    def active_count(self) -> int:
        return len(self._workers)

    # ----------------------------------------------------------------- events
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    async def broadcast(self, payload: dict) -> None:
        for q in list(self._subscribers):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                # drop oldest then enqueue the newest
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except Exception:
                    pass

    async def broadcast_update(self, data: dict) -> None:
        await self.broadcast({"type": "update", "data": data})

    async def snapshot(self) -> list[dict]:
        return self.repo.list()

    # -------------------------------------------------------------- queue ops
    def request_pause(self, download_id: str) -> dict | None:
        worker = self._workers.get(download_id)
        dl = self.repo.get(download_id)
        if dl is None:
            return None
        if worker:
            worker.request_pause()
            return dl
        if dl["status"] in (DownloadStatus.QUEUED.value, DownloadStatus.RETRYING.value,
                            DownloadStatus.WAITING_NETWORK.value):
            part = Path(dl["part_path"])
            self.repo.update(
                download_id,
                status=DownloadStatus.PAUSED.value,
                speed_bps=0,
                eta_seconds=None,
                downloaded_bytes=part.stat().st_size if part.exists() else 0,
                message="Paused",
            )
        return self.repo.get(download_id)

    def request_cancel(self, download_id: str) -> dict | None:
        dl = self.repo.get(download_id)
        if dl is None:
            return None
        if dl["status"] == DownloadStatus.COMPLETED.value:
            return dl  # nothing to cancel
        worker = self._workers.get(download_id)
        if worker:
            worker.request_cancel()
            return dl
        _remove_quietly(dl["part_path"])
        self.repo.update(
            download_id,
            status=DownloadStatus.CANCELLED.value,
            speed_bps=0,
            eta_seconds=None,
            message="Cancelled",
            error=None,
        )
        return self.repo.get(download_id)

    def request_resume(self, download_id: str) -> dict | None:
        dl = self.repo.get(download_id)
        if dl is None:
            return None
        if dl["status"] in (
            DownloadStatus.PAUSED.value,
            DownloadStatus.CANCELLED.value,
            DownloadStatus.FAILED.value,
        ):
            self.repo.update(
                download_id,
                status=DownloadStatus.QUEUED.value,
                error=None,
                message="Resuming…",
            )
            self.kick()
        return self.repo.get(download_id)

    def request_retry(self, download_id: str) -> dict | None:
        dl = self.repo.get(download_id)
        if dl is None:
            return None
        if dl["status"] not in (
            DownloadStatus.FAILED.value,
            DownloadStatus.CANCELLED.value,
            DownloadStatus.VERIFICATION_FAILED.value,
        ):
            return dl
        # a checksum failure can never be fixed by resuming — start clean
        if dl["status"] == DownloadStatus.VERIFICATION_FAILED.value:
            _remove_quietly(dl["part_path"])
            self.repo.update(download_id, downloaded_bytes=0)
        self.repo.update(
            download_id,
            status=DownloadStatus.QUEUED.value,
            attempt=0,
            error=None,
            message="Retrying…",
        )
        self.kick()
        return self.repo.get(download_id)

    async def delete(self, download_id: str, remove_file: bool = False) -> dict | None:
        dl = self.repo.get(download_id)
        if dl is None:
            return None
        worker = self._workers.get(download_id)
        if worker:
            worker.request_cancel()
            task = self._tasks.get(download_id)
            if task:
                await asyncio.wait_for(asyncio.shield(task), timeout=10)
        self.repo.delete(download_id)
        if remove_file:
            _remove_quietly(dl["part_path"])
            _remove_quietly(dl["file_path"])
        await self.export_state()
        return dl

    async def reorder(self, ordered_ids: list[str]) -> None:
        for index, download_id in enumerate(ordered_ids):
            dl = self.repo.get(download_id)
            if dl and dl["status"] in (DownloadStatus.QUEUED.value, DownloadStatus.PAUSED.value):
                self.repo.update(download_id, priority=index)
        self.kick()
        await self.export_state()

    async def pause_all(self) -> None:
        for dl in self.repo.list(statuses=[DownloadStatus.QUEUED.value]):
            self.request_pause(dl["download_id"])
        for worker in list(self._workers.values()):
            worker.request_pause()

    # ---------------------------------------------------------------- create
    def _resolve_url(self, url: str) -> str:
        """Resolve app-relative (demo) URLs against the backend base URL."""
        if url.startswith("/"):
            return self.effective.get("server_base_url").rstrip("/") + url
        return url

    def _unique_final_path(self, directory: Path, filename: str) -> Path:
        candidate = directory / filename
        stem, suffix = candidate.stem, candidate.suffix
        counter = 1
        while candidate.exists() or self._path_in_use(candidate):
            candidate = directory / f"{stem} ({counter}){suffix}"
            counter += 1
        return candidate

    def _path_in_use(self, final: Path) -> bool:
        target = str(final)
        for dl in self.repo.list():
            if dl["file_path"] == target and dl["status"] not in (
                DownloadStatus.CANCELLED.value,
            ):
                return True
        return False

    def validate_url(self, url: str) -> str:
        resolved = self._resolve_url(url)
        validate_download_url(
            resolved,
            allowed_hosts=self._allowed_hosts,
            allow_local_hosts=self.effective.allow_local_hosts,
        )
        return resolved

    def create_download(
        self,
        *,
        url: str,
        title: str,
        filename: str | None = None,
        game_id: str | None = None,
        sha256: str | None = None,
        size_bytes: int | None = None,
    ) -> tuple[dict, bool]:
        """Create (or return an existing) download. Returns (row, created)."""
        resolved = self.validate_url(url)

        existing = self.repo.list()
        for dl in existing:
            if dl["url"] == resolved and dl["status"] not in (
                DownloadStatus.COMPLETED.value,
                DownloadStatus.CANCELLED.value,
                DownloadStatus.FAILED.value,
                DownloadStatus.VERIFICATION_FAILED.value,
            ):
                return dl, False

        if not filename:
            path = unquote(urlparse(resolved).path)
            filename = sanitize_filename(path.rsplit("/", 1)[-1] or f"{title}.bin")
        filename = sanitize_filename(filename, fallback="download.bin")

        directory = Path(self.effective.download_dir)
        directory.mkdir(parents=True, exist_ok=True)
        final = self._unique_final_path(directory, filename)

        if size_bytes:
            from app.services.storage import ensure_free_space

            ensure_free_space(str(directory), size_bytes)
            limit = self.effective.max_file_size_bytes
            if limit and size_bytes > limit:
                raise ValueError(
                    f"File exceeds the configured maximum size "
                    f"({size_bytes / 1024**3:.2f} GB > {limit / 1024**3:.1f} GB)."
                )

        row = self.repo.create(
            id=str(uuid.uuid4()),
            game_id=game_id,
            title=title,
            url=resolved,
            filename=final.name,
            file_path=str(final),
            part_path=str(final) + ".part",
            expected_sha256=sha256,
            total_bytes=size_bytes,
            downloaded_bytes=0,
            status=DownloadStatus.QUEUED.value,
            priority=self._next_priority(),
            message="Queued",
        )
        self.kick()
        return row, True

    def _next_priority(self) -> int:
        rows = self.repo.list()
        return (max((r["priority"] for r in rows), default=0) + 1)

    # ------------------------------------------------------------- callbacks
    def on_download_completed(self, download_id: str) -> None:
        """Hook called by workers after successful verification."""
        dl = self.repo.get(download_id)
        if not dl or not dl["game_id"]:
            return
        with self.session_factory() as db:
            from app.models import Game

            game = db.get(Game, dl["game_id"])
            if game:
                game.download_count = (game.download_count or 0) + 1
                db.commit()
        asyncio.ensure_future(_export_later(self))

    async def export_state(self) -> None:
        await asyncio.to_thread(json_export.export_downloads, self.repo.list())


async def _export_later(manager: DownloadManager) -> None:
    await manager.export_state()


def _remove_quietly(path: str | None) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        log.exception("failed to remove file %s", path)
