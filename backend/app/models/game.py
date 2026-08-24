"""Game / software catalog model."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.app_setting import utcnow


class Game(Base):
    __tablename__ = "games"

    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    developer: Mapped[str | None] = mapped_column(String(300), default=None)
    publisher: Mapped[str | None] = mapped_column(String(300), default=None)
    release_date: Mapped[str | None] = mapped_column(String(32), default=None)
    genres: Mapped[list] = mapped_column(JSON, default=list)
    platforms: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    cover_image: Mapped[str | None] = mapped_column(String(1000), default=None)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, default=None)
    version: Mapped[str | None] = mapped_column(String(64), default=None)
    download_url: Mapped[str] = mapped_column(String(1500))
    filename: Mapped[str | None] = mapped_column(String(300), default=None)
    sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    source: Mapped[str] = mapped_column(String(120))
    license: Mapped[str] = mapped_column(String(120), default="authorized")
    popularity: Mapped[int] = mapped_column(default=0)
    download_count: Mapped[int] = mapped_column(default=0)
    scraped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "developer": self.developer,
            "publisher": self.publisher,
            "release_date": self.release_date,
            "genres": self.genres or [],
            "platforms": self.platforms or [],
            "tags": self.tags or [],
            "cover_image": self.cover_image,
            "size_bytes": self.size_bytes,
            "version": self.version,
            "download_url": self.download_url,
            "filename": self.filename,
            "sha256": self.sha256,
            "source": self.source,
            "license": self.license,
            "popularity": self.popularity,
            "download_count": self.download_count,
            "scraped_at": self.scraped_at.isoformat() if self.scraped_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
