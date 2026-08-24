"""HTML parsing utilities shared by source adapters."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime

from bs4 import BeautifulSoup

_SIZE_RE = re.compile(r"^\s*([\d.,]+)\s*([KMGT]?I?B)\b", re.IGNORECASE)
_SIZE_MULT = {
    "B": 1, "KB": 10**3, "MB": 10**6, "GB": 10**9, "TB": 10**12,
    "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4,
}


def make_soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "item"


def parse_size(text: str | None) -> int | None:
    """'1.4 GB' -> 1400000000 (SI units, like browsers show)."""
    if not text:
        return None
    m = _SIZE_RE.match(str(text))
    if not m:
        return None
    raw = m.group(1)
    if "." not in raw and "," in raw:
        raw = raw.replace(",", ".")   # European decimal comma
    else:
        raw = raw.replace(",", "")    # thousands separators
    try:
        value = float(raw)
    except ValueError:
        return None
    unit = m.group(2).upper()
    unit = unit if unit in _SIZE_MULT else unit.replace("IB", "B")
    return int(value * _SIZE_MULT.get(unit, 1))


_DATE_FORMATS = (
    "%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y", "%B %d, %Y", "%b %d, %Y",
    "%d %B %Y", "%d %b %Y", "%Y/%m/%d",
)


def parse_date(text: str | None) -> str | None:
    """Best-effort date normalization to ISO yyyy-mm-dd."""
    if not text:
        return None
    text = str(text).strip()
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def extract_json_ld(soup: BeautifulSoup) -> list[dict]:
    """All JSON-LD blocks on the page (schema.org structured data)."""
    out = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or tag.get_text() or "null")
        except (json.JSONDecodeError, TypeError):
            continue
        if data is None:
            continue
        items = data if isinstance(data, list) else [data]
        out.extend(i for i in items if isinstance(i, dict))
    return out


def meta_content(soup: BeautifulSoup, *names: str) -> str | None:
    """First non-empty <meta> content for any of the given names/properties."""
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return tag["content"].strip()
    return None


def absolute_url(base: str, url: str | None) -> str | None:
    if not url:
        return None
    from urllib.parse import urljoin

    return urljoin(base, str(url).strip())


def clean_text(text: str | None) -> str | None:
    if text is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(text)).strip()
    return cleaned or None
