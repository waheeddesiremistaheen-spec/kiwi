"""Download model with full lifecycle state.

State machine::

    QUEUED -> CONNECTING -> DOWNLOADING -> VERIFYING -> COMPLETED
                  |            |    ^
                  |            v    |
                  +--------> PAUSED (user)
    DOWNLOADING -> WAITING_NETWORK -> DOWNLOADING  (temporary network loss)
    DOWNLOADING -> RETRYING -> DOWNLOADING         (HTTP 5xx/429/408 with backoff)
    any       -> CANCELLED                          (user)
    RETRYING  -> FAILED                             (attempts exhausted / 4xx)
    VERIFYING -> VERIFICATION_FAILED                (size or checksum mismatch)
"""
from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.app_setting import utcnow


class DownloadStatus(str, enum.Enum):
    QUEUED = "queued"
    CONNECTING = "connecting"
    DOWNLOADING = "downloading"
    PAUSED = "paused"
    WAITING_NETWORK = "waiting_network"
    RETRYING = "retrying"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    VERIFICATION_FAILED = "verification_failed"


TERMINAL_STATUSES = {
    DownloadStatus.COMPLETED,
    DownloadStatus.FAILED,
    DownloadStatus.CANCELLED,
    DownloadStatus.VERIFICATION_FAILED,
}


class Download(Base):
    __tablename__ = "downloads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    game_id: Mapped[str | None] = mapped_column(String(160), default=None)
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(1500))
    filename: Mapped[str] = mapped_column(String(300))
    file_path: Mapped[str] = mapped_column(String(1000))       # final path
    part_path: Mapped[str] = mapped_column(String(1000))       # in-progress path
    expected_sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    total_bytes: Mapped[int | None] = mapped_column(BigInteger, default=None)
    downloaded_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(
        String(24), default=DownloadStatus.QUEUED.value, index=True
    )
    priority: Mapped[int] = mapped_column(default=0)            # lower runs first
    accept_ranges: Mapped[bool | None] = mapped_column(default=None)
    etag: Mapped[str | None] = mapped_column(String(300), default=None)
    speed_bps: Mapped[int] = mapped_column(BigInteger, default=0)
    eta_seconds: Mapped[int | None] = mapped_column(default=None)
    attempt: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    message: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    @property
    def status_enum(self) -> DownloadStatus:
        try:
            return DownloadStatus(self.status)
        except ValueError:
            return DownloadStatus.FAILED

    def as_dict(self) -> dict:
        total = self.total_bytes
        progress = 0.0
        if total:
            progress = round(min(100.0, self.downloaded_bytes / total * 100.0), 2)
        elif self.status == DownloadStatus.COMPLETED.value:
            progress = 100.0
        return {
            "download_id": self.id,
            "game_id": self.game_id,
            "title": self.title,
            "url": self.url,
            "filename": self.filename,
            "file_path": self.file_path,
            "part_path": self.part_path,
            "status": self.status,
            "progress": progress,
            "downloaded_bytes": self.downloaded_bytes,
            "total_bytes": total,
            "expected_sha256": self.expected_sha256,
            "speed_bytes_per_second": self.speed_bps,
            "eta_seconds": self.eta_seconds,
            "attempt": self.attempt,
            "priority": self.priority,
            "accept_ranges": self.accept_ranges,
            "error": self.error,
            "message": self.message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
