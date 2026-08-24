"""The built-in demo catalog source (local files, no scraping)."""
from __future__ import annotations

from app.scraper.base import LocalSource
from app.services.demo import DEMO_SOURCE_ID, demo_items


class DemoLocalSource(LocalSource):
    id = DEMO_SOURCE_ID
    name = "Demo catalog (local files)"
    base_url = "local://demo"
    allowed_domains = ["127.0.0.1", "localhost"]
    license_status = "authorized"
    notes = "Sample content generated locally — safe to download and useful for testing."

    def collect(self) -> list[dict]:
        return demo_items()
