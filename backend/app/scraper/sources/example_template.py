"""EXAMPLE template for an authorized source adapter.

Copy this file, rename the class + ``id``, and implement the two parsing
methods against the HTML structure of a source you are AUTHORIZED to use
(your own site, a partner feed, an open-source project mirror, …).

Rules enforced by the framework regardless of adapter code:
* requests never leave ``allowed_domains``;
* robots.txt is honoured (when enabled);
* rate limits and per-source delays are enforced centrally;
* CAPTCHAs / logins / DRM / paywalls are never bypassed — if a page needs
  credentials you must arrange legitimate access yourself.
"""
from __future__ import annotations

from urllib.parse import urljoin

from app.scraper.base import BaseSource
from app.scraper.parser import absolute_url, clean_text, make_soup, parse_date, parse_size


class ExampleAuthorizedSource(BaseSource):
    id = "example-authorized"
    name = "Example authorized source (template)"
    base_url = "https://example-authorized-source.com"
    allowed_domains = ["example-authorized-source.com"]
    license_status = "authorized"
    notes = (
        "Template only — points at a non-existent placeholder domain. "
        "Duplicate this module to build a real adapter."
    )

    # ---------------------------------------------------------------- pagination
    def page_urls(self, start_url: str, max_pages: int) -> list[str]:
        """Listing pages. Adjust to the source's real pagination scheme."""
        return [f"{self.base_url}/games?page={n}" for n in range(1, max_pages + 1)]

    # ----------------------------------------------------------------- listings
    def parse_items(self, page_url: str, html: str) -> list[dict]:
        soup = make_soup(html)
        items: list[dict] = []
        for card in soup.select(".game-card"):          # ← adjust selector
            title_el = card.select_one(".title")        # ← adjust selector
            link_el = card.select_one("a[href]")
            if not title_el or not link_el:
                continue                                # malformed card → skip
            items.append({
                "title": clean_text(title_el.get_text()),
                "download_url": urljoin(page_url, link_el["href"]),
                "cover_image": absolute_url(
                    page_url, card.select_one("img").get("src") if card.select_one("img") else None
                ),
                "size_bytes": parse_size(clean_text(card.select_one(".size").get_text())
                                         if card.select_one(".size") else None),
                "release_date": parse_date(clean_text(card.select_one(".date").get_text())
                                           if card.select_one(".date") else None),
                "_detail_url": urljoin(page_url, card.select_one("a.title").get("href"))
                if card.select_one("a.title") else None,
            })
        return items

    # ------------------------------------------------------------------ details
    def parse_detail(self, detail_url: str, html: str, item: dict) -> dict:
        soup = make_soup(html)
        merged = dict(item)
        desc = soup.select_one(".description")
        if desc:
            merged["description"] = clean_text(desc.get_text())
        dev = soup.select_one(".developer")
        if dev:
            merged["developer"] = clean_text(dev.get_text())
        return merged
