"""Generic HTML source adapter.

A best-effort adapter for authorized sources that publish standard metadata
(JSON-LD / OpenGraph) on their listing/detail pages.  It is deliberately
conservative: it only records entries that carry a download link on an
allowed domain, and it never guesses links outside ``allowed_domains``.
"""
from __future__ import annotations

from urllib.parse import urlparse

from app.scraper.base import BaseSource
from app.scraper.parser import (
    absolute_url, clean_text, extract_json_ld, make_soup, meta_content, parse_date, parse_size,
)


class GenericHtmlSource(BaseSource):
    id = "generic-html"
    name = "Generic HTML source (JSON-LD / OpenGraph)"
    base_url = ""
    allowed_domains: list[str] = []   # filled per-run from the SourceConfig row
    license_status = "authorized"

    # -- constructor-style configuration --------------------------------------
    def configure(self, *, allowed_domains: list[str], base_url: str = "") -> "GenericHtmlSource":
        self.allowed_domains = [d.lower() for d in allowed_domains]
        self.base_url = base_url
        return self

    # -- pagination -------------------------------------------------------------
    def page_urls(self, start_url: str, max_pages: int) -> list[str]:
        """Assume classic ``?page=N`` pagination plus the start URL itself."""
        urls = [start_url]
        parsed = urlparse(start_url)
        if "page=" in parsed.query:
            base_q = "&".join(
                p for p in parsed.query.split("&") if not p.startswith("page=")
            )
            template = f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{base_q}&page={{n}}"
            template = template.replace("?&", "?")
            for n in range(2, max_pages + 1):
                urls.append(template.format(n=n))
        return urls[:max(1, max_pages)]

    # -- parsing ------------------------------------------------------------------
    def parse_items(self, page_url: str, html: str) -> list[dict]:
        soup = make_soup(html)
        items: list[dict] = []

        # 1) structured data first — most reliable
        for block in extract_json_ld(soup):
            types = block.get("@type")
            types = [types] if isinstance(types, str) else (types or [])
            if any(t in ("SoftwareApplication", "VideoGame", "Product") for t in types):
                items.append(self._from_json_ld(block, page_url))

        # 2) fallback: cards with a download-ish link
        if not items:
            for a in soup.find_all("a", href=True):
                text = clean_text(a.get_text())
                if not text or len(text) < 2:
                    continue
                href = absolute_url(page_url, a["href"])
                if not href or not self._host_allowed(href):
                    continue
                lowered = href.lower()
                if any(ext in lowered for ext in (".zip", ".7z", ".rar", ".exe", ".msi", ".tar.gz", ".iso", ".apk")):
                    card = a.find_parent(["article", "li", "div", "section"]) or a
                    items.append({
                        "title": text,
                        "download_url": href,
                        "cover_image": self._card_image(card, page_url),
                        "size_bytes": self._card_size(card),
                        "description": clean_text(card.get_text(" ", strip=True))[:600] or None,
                    })
        return [i for i in items if i.get("title") and i.get("download_url")]

    def detail_url_of(self, item: dict) -> str | None:
        return item.get("_detail_url")

    def parse_detail(self, detail_url: str, html: str, item: dict) -> dict:
        soup = make_soup(html)
        merged = dict(item)
        merged.setdefault(
            "description", meta_content(soup, "og:description", "description") or
            clean_text(soup.find("meta", attrs={"name": "description"}).get("content") if soup.find("meta", attrs={"name": "description"}) else None)
        )
        cover = meta_content(soup, "og:image", "twitter:image")
        if cover:
            merged.setdefault("cover_image", absolute_url(detail_url, cover))
        merged.setdefault("version", meta_content(soup, "og:version"))
        merged.pop("_detail_url", None)
        return merged

    # -- helpers ------------------------------------------------------------
    def _host_allowed(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return any(
            host == d or (d.startswith("*.") and (host.endswith(d[1:]) or host == d[2:]))
            for d in self.allowed_domains
        )

    def _from_json_ld(self, block: dict, page_url: str) -> dict:
        def _first(*keys):
            for key in keys:
                value = block.get(key)
                if isinstance(value, (str, int)) and str(value).strip():
                    return str(value).strip()
            return None

        item = {
            "title": _first("name", "headline"),
            "description": _first("description"),
            "version": _first("softwareVersion", "version"),
            "download_url": absolute_url(page_url, block.get("downloadUrl") or block.get("contentUrl")),
            "cover_image": absolute_url(page_url, block.get("image") if isinstance(block.get("image"), str) else None),
            "release_date": parse_date(_first("datePublished", "releaseDate")),
        }
        size = _first("fileSize", "contentSize")
        if size:
            item["size_bytes"] = parse_size(size) or (int(size) if size.isdigit() else None)
        author = block.get("author")
        if isinstance(author, dict):
            item["developer"] = clean_text(author.get("name"))
        elif isinstance(author, str):
            item["developer"] = clean_text(author)
        publisher = block.get("publisher")
        if isinstance(publisher, dict):
            item["publisher"] = clean_text(publisher.get("name"))
        genre = block.get("genre")
        if isinstance(genre, str):
            item["genres"] = [clean_text(genre)]
        elif isinstance(genre, list):
            item["genres"] = [clean_text(g) for g in genre if clean_text(g)]
        return item

    def _card_image(self, card, page_url: str) -> str | None:
        img = card.find("img") if card else None
        if img and img.get("src"):
            return absolute_url(page_url, img["src"])
        return None

    def _card_size(self, card) -> int | None:
        if not card:
            return None
        text = card.get_text(" ", strip=True)
        for token in text.replace("(", " ").split():
            size = parse_size(token)
            if size and size >= 1024 * 512:
                return size
        return None
