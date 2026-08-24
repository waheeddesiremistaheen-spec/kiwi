"""Pydantic request schemas (responses reuse model.as_dict())."""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class DownloadCreate(BaseModel):
    game_id: str | None = None
    # direct URL mode (must still pass the allowlist)
    url: str | None = None
    title: str | None = None
    filename: str | None = None
    sha256: str | None = Field(default=None, min_length=64, max_length=64)
    size_bytes: int | None = Field(default=None, ge=0)

    @field_validator("sha256")
    @classmethod
    def _hex(cls, v: str | None) -> str | None:
        if v is None:
            return None
        import re

        if not re.fullmatch(r"[0-9a-fA-F]{64}", v):
            raise ValueError("sha256 must be a 64-character hex digest")
        return v.lower()


class ReorderRequest(BaseModel):
    ids: list[str] = Field(min_length=1)


class SettingsUpdate(BaseModel):
    download_dir: str | None = None
    max_concurrent_downloads: int | None = Field(default=None, ge=1, le=5)
    max_file_size_gb: float | None = Field(default=None, ge=0)
    allow_local_hosts: bool | None = None
    extra_allowed_hosts: str | None = None
    admin_token: str | None = None
    scraper_default_delay_seconds: float | None = Field(default=None, ge=0, le=60)
    scraper_default_concurrency: int | None = Field(default=None, ge=1, le=8)
    verify_checksums: bool | None = None


class ScraperStart(BaseModel):
    source_id: str
    url: str | None = None
    max_pages: int | None = Field(default=None, ge=1, le=1000)
    delay_seconds: float | None = Field(default=None, ge=0, le=120)
    concurrency: int | None = Field(default=None, ge=1, le=8)
    output_path: str | None = None


class SourceCreate(BaseModel):
    id: str | None = None
    name: str
    base_url: str
    allowed_domains: list[str] = Field(min_length=1)
    license_status: str = "authorized"
    kind: str = "scraper"
    notes: str | None = None

    @field_validator("base_url")
    @classmethod
    def _http(cls, v: str) -> str:
        if not v.lower().startswith(("http://", "https://")):
            raise ValueError("base_url must be http(s)")
        return v


class SourceUpdate(BaseModel):
    enabled: bool | None = None
    name: str | None = None
    allowed_domains: list[str] | None = None
    notes: str | None = None
