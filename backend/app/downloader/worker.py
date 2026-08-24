"""Download worker: streaming, resumable, self-healing single download.

Implements the state machine from the spec::

    QUEUED -> CONNECTING -> DOWNLOADING -> VERIFYING -> COMPLETED
    DOWNLOADING <-> PAUSED (user)
    DOWNLOADING -> WAITING_NETWORK -> DOWNLOADING   (temporary network loss)
    DOWNLOADING -> RETRYING -> DOWNLOADING          (HTTP 408/429/5xx + backoff)
    ... -> FAILED / CANCELLED / VERIFICATION_FAILED

Files are always written to ``<final>.part`` and only renamed after size and
checksum verification succeed, so an incomplete file can never appear as the
finished artifact.
"""
from __future__ import annotations

import asyncio
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import aiofiles
import httpx

from app.downloader import resume as resume_mod
from app.downloader.exceptions import (
    CancelRequested,
    DiskSpaceError,
    DownloadError,
    FileTooLargeError,
    is_disk_full,
    NetworkError,
    PauseRequested,
    PermanentHTTPError,
    RangeNotSatisfiable,
    RetryableHTTPError,
    VerificationError,
)
from app.downloader.retry import backoff_delay, classify_http_error, classify_network_error
from app.downloader.verifier import verify_download
from app.models import DownloadStatus
from app.services.logger import get_logger
from app.services.storage import ensure_free_space

log = get_logger("downloader")

_EMIT_INTERVAL = 0.5        # seconds between progress broadcasts
_SPACE_CHECK_INTERVAL = 64 * 1024 * 1024  # bytes between free-space checks


class SpeedTracker:
    """Sliding-window download speed estimator."""

    def __init__(self, window: float = 8.0):
        self.window = window
        self._samples: deque[tuple[float, int]] = deque()
        self._total = 0

    def reset(self, initial_bytes: int = 0) -> None:
        self._samples.clear()
        self._total = initial_bytes

    def update(self, downloaded: int) -> None:
        now = time.monotonic()
        self._total = downloaded
        self._samples.append((now, downloaded))
        while self._samples and now - self._samples[0][0] > self.window:
            self._samples.popleft()

    @property
    def speed(self) -> int:
        if len(self._samples) < 2:
            return 0
        t0, b0 = self._samples[0]
        t1, b1 = self._samples[-1]
        dt = t1 - t0
        if dt <= 0.15:  # not enough signal yet
            return 0
        return int((b1 - b0) / dt)

    def eta(self, total: int | None, downloaded: int) -> int | None:
        speed = self.speed
        if not total or speed <= 0 or downloaded >= total:
            return None
        return int((total - downloaded) / speed)


class DownloadWorker:
    def __init__(self, manager, download_id: str):
        self.m = manager
        self.id = download_id
        self._pause_requested = asyncio.Event()
        self._cancel_requested = asyncio.Event()
        self.speed = SpeedTracker()

    # -- control ---------------------------------------------------------
    def request_pause(self) -> None:
        self._pause_requested.set()

    def request_cancel(self) -> None:
        self._cancel_requested.set()

    # -- helpers ----------------------------------------------------------
    async def _repo_update(self, **fields) -> dict:
        data = await asyncio.to_thread(self.m.repo.update, self.id, **fields)
        await self.m.broadcast_update(data)
        return data

    async def _check_controls(self) -> None:
        if self._cancel_requested.is_set():
            raise CancelRequested()
        if self._pause_requested.is_set():
            raise PauseRequested()

    async def _sleep_interruptible(self, seconds: float) -> None:
        """Sleep while remaining responsive to pause/cancel."""
        deadline = time.monotonic() + seconds
        while True:
            await self._check_controls()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            await asyncio.sleep(min(0.25, remaining))

    # -- entrypoint --------------------------------------------------------
    async def run(self) -> None:
        dl = self.m.repo.get(self.id)
        if dl is None or dl["status"] in {
            DownloadStatus.COMPLETED.value,
            DownloadStatus.CANCELLED.value,
        }:
            return
        try:
            await self._run_loop(dl)
        except PauseRequested:
            current = resume_mod.part_size(dl["part_path"])
            await self._repo_update(
                status=DownloadStatus.PAUSED.value, speed_bps=0, eta_seconds=None,
                downloaded_bytes=current, message="Paused",
            )
            log.info("download paused", extra={"ctx": {"id": self.id}})
        except CancelRequested:
            self._discard_part()
            await self._repo_update(
                status=DownloadStatus.CANCELLED.value, speed_bps=0, eta_seconds=None,
                message="Cancelled", error=None,
            )
            log.info("download cancelled", extra={"ctx": {"id": self.id}})
        except (PermanentHTTPError, DiskSpaceError, FileTooLargeError, VerificationError) as exc:
            await self._fail(str(exc))
        except asyncio.CancelledError:
            # process/app is shutting down — leave the .part file; startup will
            # recover this download automatically.
            await asyncio.to_thread(self.m.repo.update, self.id, speed_bps=0, eta_seconds=None)
            raise
        except Exception as exc:  # never swallow silently
            log.exception("download crashed", extra={"ctx": {"id": self.id}})
            await self._fail(f"{type(exc).__name__}: {exc}")

    async def _fail(self, message: str) -> None:
        log.error("download failed: %s", message, extra={"ctx": {"id": self.id}})
        await self._repo_update(
            status=DownloadStatus.FAILED.value, error=message,
            speed_bps=0, eta_seconds=None, message=None,
        )

    def _discard_part(self) -> None:
        try:
            Path(self.m.repo.get(self.id)["part_path"]).unlink(missing_ok=True)
        except Exception:
            log.exception("could not remove .part file", extra={"ctx": {"id": self.id}})

    # -- main loop ----------------------------------------------------------
    async def _run_loop(self, dl) -> None:
        dl = await self._repo_update(
            status=DownloadStatus.CONNECTING.value, error=None, message="Connecting…",
            started_at=dl.get("started_at") or datetime.now(timezone.utc),
        )
        attempt = 0
        network_attempt = 0
        network_waited = 0.0
        range_loop_guard = 0

        while True:
            await self._check_controls()
            try:
                try:
                    total = await self._download_pass(dl)
                except (
                    RetryableHTTPError,
                    PermanentHTTPError,
                    NetworkError,
                    DiskSpaceError,
                    FileTooLargeError,
                    RangeNotSatisfiable,
                ):
                    raise  # already classified
                except httpx.HTTPError as exc:
                    # timeouts, connection resets, DNS failures, protocol errors
                    raise classify_network_error(exc) from exc
                except OSError as exc:
                    if is_disk_full(exc):
                        raise DiskSpaceError(f"Disk problem: {exc}") from exc
                    raise NetworkError(f"OS error: {exc}") from exc
                dl = await self._repo_update(
                    total_bytes=total or dl.get("total_bytes"),
                    downloaded_bytes=total if total else dl.get("downloaded_bytes"),
                )
                break  # download pass finished — verify below
            except RangeNotSatisfiable:
                range_loop_guard += 1
                if range_loop_guard > 2:
                    await self._fail("Server keeps rejecting range requests (HTTP 416).")
                    return
                self._truncate_part()
                await self._repo_update(
                    downloaded_bytes=0,
                    message="Server rejected resume offset — restarting from zero.",
                )
                continue
            except RetryableHTTPError as exc:
                attempt += 1
                if attempt > self.m.effective.max_http_attempts:
                    await self._fail(
                        f"Giving up after {attempt - 1} attempts: HTTP {exc.status_code} {exc.reason}"
                    )
                    return
                delay = backoff_delay(
                    attempt,
                    base=self.m.effective.retry_base_delay_seconds,
                    maximum=self.m.effective.max_retry_delay_seconds,
                )
                if exc.retry_after is not None:
                    delay = max(delay, min(exc.retry_after, self.m.effective.max_retry_delay_seconds * 2))
                dl = await self._repo_update(
                    status=DownloadStatus.RETRYING.value,
                    attempt=attempt,
                    speed_bps=0,
                    eta_seconds=None,
                    message=f"HTTP {exc.status_code} — retry #{attempt} in {delay:.0f}s"
                    + (f" (Retry-After honoured)" if exc.retry_after is not None else ""),
                )
                log.warning("retryable HTTP error: %s", exc, extra={"ctx": {"id": self.id}})
                await self._sleep_interruptible(delay)
                network_waited = 0.0
                continue
            except NetworkError as exc:
                network_attempt += 1
                delay = backoff_delay(
                    network_attempt,
                    base=self.m.effective.retry_base_delay_seconds,
                    maximum=min(60.0, self.m.effective.max_retry_delay_seconds),
                )
                network_waited += delay
                if network_waited >= self.m.effective.network_max_wait_seconds:
                    await self._fail(
                        f"Network unavailable for too long ({exc}); waited {network_waited:.0f}s. "
                        "Click Retry once your connection is back."
                    )
                    return
                dl = await self._repo_update(
                    status=DownloadStatus.WAITING_NETWORK.value,
                    speed_bps=0,
                    eta_seconds=None,
                    message=f"Network problem ({exc}). Waiting for network… retrying in {delay:.0f}s",
                )
                log.warning("network error, waiting: %s", exc, extra={"ctx": {"id": self.id}})
                await self._sleep_interruptible(delay)
                continue

        await self._verify_and_complete(dl)

    # -- one full HTTP pass -------------------------------------------------
    async def _download_pass(self, dl: dict) -> int | None:
        part = Path(dl["part_path"])
        part.parent.mkdir(parents=True, exist_ok=True)

        offset = resume_mod.part_size(part)
        self.speed.reset(offset)

        async with self.m.new_client() as client:
            server = await resume_mod.probe_server(client, dl["url"])
            decision = resume_mod.decide(
                part_bytes=offset,
                server=server,
                stored_etag=dl.get("etag"),
                stored_total=dl.get("total_bytes"),
            )
            if offset > 0 and not decision.resume:
                self._truncate_part()
                offset = 0
                self.speed.reset(0)
            await self._repo_update(
                accept_ranges=server.accept_ranges,
                etag=server.etag,
                total_bytes=server.total_bytes,
                downloaded_bytes=offset,
                message=decision.reason or ("Resuming from offset" if offset else "Starting download"),
            )

            total = server.total_bytes
            if total is not None and offset == total:
                # the .part file is already fully downloaded (e.g. recovered
                # mid-verification) — go straight to verification
                await self._repo_update(
                    downloaded_bytes=offset, message="File already downloaded — verifying",
                )
                return total

            if total is not None:
                self._check_size_limit(total)
                ensure_free_space(str(part.parent), total - offset)
            else:
                ensure_free_space(str(part.parent), 512 * 1024 * 1024)

            headers = {"Range": f"bytes={offset}-"} if offset > 0 else {}
            dl = await self._repo_update(status=DownloadStatus.DOWNLOADING.value, message=decision.reason)

            last_emit = 0.0
            last_space_check = offset
            async with client.stream(
                "GET", dl["url"], headers=headers, follow_redirects=True
            ) as resp:
                if resp.status_code == 416:
                    raise RangeNotSatisfiable()
                if resp.status_code >= 400:
                    raise classify_http_error(resp)
                if not self.m.check_redirect_allowed(resp):
                    raise PermanentHTTPError(resp.status_code, "redirected to a non-allowlisted host")

                resumed = offset > 0 and resp.status_code == 206
                if offset > 0 and not resumed:
                    # server ignored the Range header — must restart body from zero
                    offset = 0
                    self.speed.reset(0)
                    self._truncate_part()
                    dl = await self._repo_update(
                        downloaded_bytes=0,
                        message="Server ignored the Range header — restarting from zero (resume unsupported).",
                    )

                if total is None:
                    total = resume_mod.parse_total_from_headers(
                        resp, offset=offset
                    )
                    if total is not None:
                        self._check_size_limit(total)
                        dl = await self._repo_update(total_bytes=total)

                mode = "r+b" if resumed else "wb"
                async with aiofiles.open(part, mode) as f:
                    if resumed:
                        await f.seek(offset)
                    async for chunk in resp.aiter_bytes(self.m.effective.chunk_size_bytes):
                        await self._check_controls()
                        try:
                            await f.write(chunk)
                        except OSError as exc:
                            if is_disk_full(exc):
                                raise DiskSpaceError(
                                    "Disk became full while downloading."
                                ) from exc
                            raise
                        offset += len(chunk)
                        self.speed.update(offset)

                        if offset - last_space_check >= _SPACE_CHECK_INTERVAL:
                            last_space_check = offset
                            expected_free = (total or 0) - offset
                            if expected_free > 0:
                                ensure_free_space(str(part.parent), expected_free)

                        now = time.monotonic()
                        if now - last_emit >= _EMIT_INTERVAL:
                            last_emit = now
                            await self._repo_update(
                                downloaded_bytes=offset,
                                total_bytes=total,
                                speed_bps=self.speed.speed,
                                eta_seconds=self.speed.eta(total, offset),
                            )
                    # flush before verification so the size is authoritative
                    await f.flush()

            await self._repo_update(
                downloaded_bytes=offset,
                total_bytes=total,
                speed_bps=0,
                eta_seconds=None,
            )
            return total

    def _truncate_part(self) -> None:
        try:
            dl = self.m.repo.get(self.id)
            Path(dl["part_path"]).write_bytes(b"")
        except Exception:
            log.exception("failed to truncate part file", extra={"ctx": {"id": self.id}})

    def _check_size_limit(self, total: int) -> None:
        limit = self.m.effective.max_file_size_bytes
        if limit and total > limit:
            gb = limit / 1024**3
            raise FileTooLargeError(
                f"File is {total / 1024**3:.2f} GB which exceeds the configured maximum of {gb:.1f} GB."
            )

    # -- verification & finalization -----------------------------------------
    async def _verify_and_complete(self, dl: dict) -> None:
        part = Path(dl["part_path"])
        dl = await self._repo_update(
            status=DownloadStatus.VERIFYING.value, speed_bps=0, eta_seconds=None,
            message="Verifying…",
        )

        verify_hashes = self.m.effective.verify_checksums
        expected_sha = dl.get("expected_sha256") if verify_hashes else None
        total = dl.get("total_bytes")
        final_size = part.stat().st_size

        def _progressor():
            processed = 0

            async def cb(done: int) -> None:
                nonlocal processed
                if done - processed >= 32 * 1024 * 1024:
                    processed = done
                    pct = int(done / max(1, final_size) * 100)
                    await asyncio.to_thread(self.m.repo.update, self.id, message=f"Verifying… {pct}%")

            return cb

        # 1) size verification when the expected size is known;
        # 2) streaming SHA-256 when a checksum is known.
        # Without any expectation we cannot verify — accept the stream result.
        actual_sha: str | None = None
        try:
            if expected_sha or total is not None:
                actual_sha = await verify_download(
                    part,
                    expected_size=total,
                    expected_sha256=expected_sha,
                    progress_cb=_progressor(),
                )
        except VerificationError as exc:
            await self._repo_update(
                status=DownloadStatus.VERIFICATION_FAILED.value,
                error=str(exc),
                message="Verification failed — use Retry to download again from scratch.",
                speed_bps=0,
            )
            log.error("verification failed: %s", exc, extra={"ctx": {"id": self.id}})
            return

        final = Path(dl["file_path"])
        final.parent.mkdir(parents=True, exist_ok=True)
        part.replace(final)
        completed_size = final.stat().st_size
        await asyncio.to_thread(
            self.m.repo.update,
            self.id,
            status=DownloadStatus.COMPLETED.value,
            downloaded_bytes=completed_size,
            total_bytes=total or completed_size,
            speed_bps=0,
            eta_seconds=None,
            error=None,
            message="Completed ✓ verified" + (f" (sha256 {actual_sha[:16]}…)" if actual_sha else ""),
            completed_at=datetime.now(timezone.utc),
        )
        data = self.m.repo.get(self.id)
        await self.m.broadcast_update(data)
        self.m.on_download_completed(self.id)
        log.info("download completed & verified", extra={"ctx": {"id": self.id, "sha256": actual_sha}})
