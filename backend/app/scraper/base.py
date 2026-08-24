"""Source adapter contract.

Every scraper source lives in ``app/scraper/sources/`` and subclasses
:class:`BaseSource`.  A source must declare its *allowed domains* — the scraper
refuses to follow or record anything outside them, and the download engine
refuses URLs whose host is not allowlisted through a registered source.

Only add sources whose content you own, are licensed to redistribute, or that
are otherwise legally redistributable (public domain, open source, freeware
with redistribution granted by the rights holder).
"""
from __future__ import annotations

import abc


class BaseSource(abc.ABC):
    # identity ---------------------------------------------------------------
    id: str = "source"
    name: str = "Unnamed source"
    base_url: str = ""
    allowed_domains: list[str] = []
    license_status: str = "authorized"   # e.g. authorized | owned | public-domain | open-source
    requires_js: bool = False            # set True to enable the Playwright fetcher
    notes: str | None = None

    # contract ----------------------------------------------------------------
    @abc.abstractmethod
    def page_urls(self, start_url: str, max_pages: int) -> list[str]:
        """Enumerate listing pages to scan (at most *max_pages*)."""

    @abc.abstractmethod
    def parse_items(self, page_url: str, html: str) -> list[dict]:
        """Extract raw item dicts from one listing page.

        Recognized keys: title, description, developer, publisher,
        release_date, genres, platforms, cover_image, size_bytes, version,
        download_url, filename, sha256, tags.
        """

    def detail_url_of(self, item: dict) -> str | None:
        """Optional per-item detail page that should be fetched & parsed too."""
        return None

    def parse_detail(self, detail_url: str, html: str, item: dict) -> dict:
        """Merge extra metadata from a detail page into *item*."""
        return item


class LocalSource(BaseSource):
    """A source whose catalog is produced locally (no HTTP scraping)."""

    def page_urls(self, start_url: str, max_pages: int) -> list[str]:  # pragma: no cover
        return [self.base_url or "local://catalog"]

    def parse_items(self, page_url: str, html: str) -> list[dict]:  # pragma: no cover
        return []

    def collect(self) -> list[dict]:
        """Return the catalog items directly."""
        return []
