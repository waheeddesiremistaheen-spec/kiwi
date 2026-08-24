"""Application configuration.

Environment variables (prefix ``KH_``) provide defaults; user-editable runtime
settings (download directory, concurrency, ...) live in the database and are
merged on top of these defaults by :mod:`app.services.settings_service`.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> backend/ -> repo root
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KH_",
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- server -------------------------------------------------------
    host: str = "127.0.0.1"
    backend_port: int = 8000
    server_base_url: str = "http://127.0.0.1:8000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # --- paths --------------------------------------------------------
    data_dir: str = str(PROJECT_ROOT / "data")
    download_dir: str = str(PROJECT_ROOT / "downloads")
    log_dir: str = str(PROJECT_ROOT / "logs")

    # --- downloader ---------------------------------------------------
    max_concurrent_downloads: int = 3
    chunk_size_bytes: int = 65536
    retry_base_delay_seconds: float = 2.0
    max_retry_delay_seconds: float = 60.0
    max_http_attempts: int = 8
    network_max_wait_seconds: float = 1800.0
    max_file_size_gb: float = 0.0
    read_timeout_seconds: float = 30.0
    connect_timeout_seconds: float = 10.0
    verify_checksums: bool = True

    # --- security -----------------------------------------------------
    admin_token: str = ""
    allow_local_hosts: bool = True
    extra_allowed_hosts: str = ""

    # --- scraper ------------------------------------------------------
    scraper_respect_robots: bool = True
    scraper_default_delay_seconds: float = 2.0
    scraper_default_concurrency: int = 2
    scraper_default_max_pages: int = 100
    scraper_user_agent: str = "KiwiHub/1.0 (+local personal catalog manager)"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def extra_allowed_host_list(self) -> list[str]:
        return [h.strip().lower() for h in self.extra_allowed_hosts.split(",") if h.strip()]

    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "kiwihub.db"

    @property
    def games_json_path(self) -> Path:
        return Path(self.data_dir) / "games.json"

    @property
    def downloads_json_path(self) -> Path:
        return Path(self.data_dir) / "downloads.json"

    @property
    def sources_json_path(self) -> Path:
        return Path(self.data_dir) / "sources.json"

    def abs_path(self, value: str | Path) -> Path:
        """Resolve a possibly relative path against the project root."""
        p = Path(value).expanduser()
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


# Convenient constant used across the app.
settings = get_settings()

_ = os  # keep import list stable
