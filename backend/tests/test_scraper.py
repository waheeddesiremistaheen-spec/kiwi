"""Scraper framework tests using the in-process mock server."""
from __future__ import annotations

import asyncio

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Game, SourceConfig
from app.scraper.manager import ScrapeError, ScrapeManager
from app.scraper.parser import parse_size, parse_date, slugify
from app.scraper.sources.generic_html import GenericHtmlSource
from tests import mock_server

LISTING = """
<html><body>
<script type="application/ld+json">
{"@type": "SoftwareApplication", "name": "Example Game",
 "description": "Example description", "softwareVersion": "1.0.0",
 "fileSize": "1.2 GB", "downloadUrl": "/files/example.zip",
 "author": {"name": "Example Studio"},
 "datePublished": "2026-01-01", "genre": ["Action", "Adventure"]}
</script>
</body></html>
"""

MALFORMED = "<html><body><div class='game-card'><h3>Broken card, no link</h3></div>"


def make_session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def seed_source(sf, domains=("testserver",), kind="scraper"):
    with sf() as db:
        db.merge(SourceConfig(
            id="authorized-test", name="Authorized test source", kind=kind,
            base_url="http://testserver/listing", allowed_domains=list(domains),
            license_status="authorized", enabled=True,
        ))
        db.commit()


async def run_scrape(sf, **kwargs):
    mgr = ScrapeManager(sf)
    mgr.set_client_factory(lambda: httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mock_server.app), base_url="http://testserver"))
    params = dict(source_id="authorized-test", url="http://testserver/listing",
                  max_pages=1, delay=0, concurrency=1)
    params.update(kwargs)
    mgr.start(**params)
    for _ in range(400):
        if not mgr.running:
            break
        await asyncio.sleep(0.05)
    return mgr


# ---------------------------------------------------------------- parser unit
def test_parse_size_units():
    assert parse_size("1.2 GB") == 1_200_000_000
    assert parse_size("500 MB") == 500_000_000
    assert parse_size("12,5 MB") == 12_500_000
    assert parse_size("n/a") is None


def test_parse_date_formats():
    assert parse_date("2026-01-01") == "2026-01-01"
    assert parse_date("January 15, 2026") == "2026-01-15"
    assert parse_date("garbage") is None


def test_slugify_stable():
    assert slugify("Example Game!") == "example-game"
    assert slugify("  Ünïcödé  Títle ") == "unicode-title"


def test_parse_valid_listing_page():
    src = GenericHtmlSource().configure(allowed_domains=["testserver"])
    items = src.parse_items("http://testserver/listing", LISTING)
    assert len(items) == 1
    item = items[0]
    assert item["title"] == "Example Game"
    assert item["download_url"].endswith("/files/example.zip")
    assert item["size_bytes"] == 1_200_000_000
    assert item["version"] == "1.0.0"
    assert set(item["genres"]) == {"Action", "Adventure"}


def test_parse_malformed_page_returns_no_items():
    src = GenericHtmlSource().configure(allowed_domains=["testserver"])
    assert src.parse_items("http://testserver/listing", MALFORMED) == []


def test_item_missing_download_link_is_skipped():
    sf = make_session_factory()
    seed_source(sf)
    mgr = ScrapeManager(sf)
    mgr._state = {"errors": 0, "new_items": 0, "updated_items": 0}
    mgr._upsert_item({"title": "No Link Game", "download_url": ""}, "authorized-test")
    with sf() as db:
        assert db.query(Game).count() == 0
    assert mgr._state["errors"] == 1


def test_item_missing_title_is_skipped():
    sf = make_session_factory()
    seed_source(sf)
    mgr = ScrapeManager(sf)
    mgr._state = {"errors": 0, "new_items": 0, "updated_items": 0}
    mgr._upsert_item({"title": "", "download_url": "http://testserver/files/x.zip"}, "authorized-test")
    with sf() as db:
        assert db.query(Game).count() == 0
    assert mgr._state["errors"] == 1


def test_pagination_urls():
    src = GenericHtmlSource().configure(allowed_domains=["example.com"])
    urls = src.page_urls("https://example.com/games?page=1", 3)
    assert len(urls) == 3
    assert "page=2" in urls[1] and "page=3" in urls[2]


# ---------------------------------------------------------------- scrape runs
async def test_full_scrape_run_creates_and_updates():
    sf = make_session_factory()
    seed_source(sf)
    mock_server.reset(files={"listing.html": LISTING.encode()})

    mgr = await run_scrape(sf, url="http://testserver/files/listing.html")
    status = mgr.status()
    assert status["status"] == "completed"
    with sf() as db:
        games = db.query(Game).all()
        assert any(g.title == "Example Game" for g in games)
        assert games[0].source == "authorized-test"

    # scrape again — same item must update, never duplicate
    mgr2 = await run_scrape(sf, url="http://testserver/files/listing.html")
    with sf() as db:
        titles = [g.title for g in db.query(Game).all()]
        assert len(titles) == len(set(titles))


async def test_duplicate_items_are_updated_not_duplicated():
    sf = make_session_factory()
    seed_source(sf)
    mock_server.reset(files={"listing.html": LISTING.encode()})
    first = await run_scrape(sf, url="http://testserver/files/listing.html")
    second = await run_scrape(sf, url="http://testserver/files/listing.html")
    assert second.status()["new_items"] == 0
    with sf() as db:
        games = db.query(Game).all()
        ids = [g.id for g in games]
        assert len(ids) == len(set(ids)), "duplicate game rows created"


async def test_network_failure_is_reported():
    sf = make_session_factory()
    seed_source(sf, domains=["testserver"])
    mock_server.reset(files={"listing": b""})  # route returns empty/404 for bad path

    class BrokenTransport(httpx.ASGITransport):
        async def handle_request(self, request):
            raise httpx.ConnectError("DNS failure")

    mgr = ScrapeManager(sf)
    mgr.set_client_factory(lambda: httpx.AsyncClient(
        transport=BrokenTransport(app=mock_server.app), base_url="http://testserver"))
    mgr.start(source_id="authorized-test", url="http://testserver/listing",
              max_pages=1, delay=0, concurrency=1)
    for _ in range(100):
        if not mgr.running:
            break
        await asyncio.sleep(0.05)
    status = mgr.status()
    assert status["status"] == "completed"  # run survives; errors counted
    assert status["errors"] >= 1


async def test_robots_disallow_blocks_pages():
    sf = make_session_factory()
    seed_source(sf)
    mock_server.reset(files={"listing.html": LISTING.encode()},
                      state={"_robots": "User-agent: *\nDisallow: /"})
    mgr = await run_scrape(sf)
    status = mgr.status()
    assert any("robots" in (line["msg"] or "").lower() for line in status["log"]) or \
           status["items_found"] == 0
    with sf() as db:
        assert db.query(Game).count() == 0


async def test_url_outside_allowed_domains_is_rejected():
    sf = make_session_factory()
    seed_source(sf, domains=["good.example"])
    mgr = ScrapeManager(sf)
    with pytest.raises(ScrapeError):
        mgr.start(source_id="authorized-test", url="http://evil.example/games",
                  max_pages=1, delay=0, concurrency=1)


async def test_missing_cover_image_is_tolerated():
    src = GenericHtmlSource().configure(allowed_domains=["testserver"])
    html = LISTING.replace('"fileSize": "1.2 GB", ', "").replace(
        '"downloadUrl": "/files/example.zip"', '"downloadUrl": "/files/x.zip"')
    html = html.replace('},\n "datePublished"', ', "image": null},\n "datePublished"')
    items = src.parse_items("http://testserver/listing", html)
    assert items and "cover_image" not in items[0] or items[0].get("cover_image") is None
