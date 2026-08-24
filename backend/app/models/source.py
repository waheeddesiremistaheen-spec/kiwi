"""Registered (authorized) content source."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.app_setting import utcnow


class SourceConfig(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="scraper")  # scraper | local
    base_url: Mapped[str | None] = mapped_column(String(1000), default=None)
    allowed_domains: Mapped[list] = mapped_column(JSON, default=list)
    license_status: Mapped[str] = mapped_column(String(120), default="authorized")
    requires_js: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    last_scraped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "base_url": self.base_url,
            "allowed_domains": self.allowed_domains or [],
            "license_status": self.license_status,
            "requires_js": self.requires_js,
            "enabled": self.enabled,
            "notes": self.notes,
            "last_scraped_at": self.last_scraped_at.isoformat() if self.last_scraped_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
