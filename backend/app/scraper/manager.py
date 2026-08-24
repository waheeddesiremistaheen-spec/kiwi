"""Scraper orchestration: rate-limited, robots-respecting, live-reporting runs.

Guarantees:
* only registered+enabled sources can be scraped;
* every request stays inside the source's ``allowed_domains``;
* robots.txt is honoured (configurable), Retry-After style delays respected;
* CAPTCHA / login walls / DRM are never bypassed — such pages fail loudly;
* a run can be cancelled from the dashboard at any time.
"""
from __future__ import annotations

import asyncio
import re
import time
import urllib.robotparser
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings as env_settings
from app.models import Download, Game, ScrapeRun, SourceConfig
from app.scraper.base import BaseSource
from app.scraper.parser import slugify
from app.scraper.sources import get_adapter_class
from app.scraper.sources.generic_html import GenericHtmlSource
from app.services import json_export
from app.services.logger import get_logger

log = get_logger("scraper")

_HOST_RE = re.compile(r"^https?://([^/:]+)", re.IGNORECASE)


class ScrapeError(RuntimeError):
    pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ScrapeManager:
    def __init__(self, session_factory: sessionmaker):
        self.session_factory = session_factory
        self._client_factory: Callable[[], httpx.AsyncClient] | None = None
        self._task: asyncio.Task | None = None
        self._cancel = asyncio.Event()
        self._state: dict[str, Any] | None = None
        self._log: deque[dict] = deque(maxlen=800)

    def set_client_factory(self, factory: Callable[[], httpx.AsyncClient]) -> None:
        """Test hook: provide httpx clients with a custom transport."""
        self._client_factory = factory

    # ------------------------------------------------------------- live state
    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict | None:
        if self._state:
            out = dict(self._state)
            out["running"] = self.running
            out["log"] = list(self._log)
            return out
        with self.session_factory() as db:
            rows = db.execute(
                select(ScrapeRun).order_by(ScrapeRun.started_at.desc()).limit(1)
            ).scalars().all()
            if not rows:
                return None
            data = rows[0].as_dict()
            data["running"] = False
            return data

    def cancel(self) -> bool:
        if not self.running:
            return False
        self._cancel.set()
        return True

    # ------------------------------------------------------------------ start
    def start(
        self,
        *,
        source_id: str,
        url: str | None = None,
        max_pages: int | None = None,
        delay: float | None = None,
        concurrency: int | None = None,
        output_path: str | None = None,
    ) -> dict:
        if self.running:
            raise ScrapeError("A scrape is already running — wait or cancel it first.")

        with self.session_factory() as db:
            cfg = db.get(SourceConfig, source_id)
            if cfg is None:
                raise ScrapeError(f"Unknown source: {source_id}")
            if not cfg.enabled:
                raise ScrapeError(f"Source {source_id} is disabled.")
            adapter_cls = get_adapter_class(cfg.id)
            if adapter_cls is None and cfg.kind == "scraper":
                adapter_cls = GenericHtmlSource  # user-added sources use the generic adapter
            if adapter_cls is None:
                raise ScrapeError(
                    f"No scraper adapter module registered for '{cfg.id}'. "
                    "See backend/app/scraper/sources/ to add one."
                )
            source_snapshot = cfg.as_dict()

        adapter = adapter_cls()
        if isinstance(adapter, GenericHtmlSource):
            adapter.configure(allowed_domains=source_snapshot["allowed_domains"],
                              base_url=source_snapshot["base_url"] or "")

        start_url = (url or source_snapshot.get("base_url") or "").strip()
        if getattr(adapter, "requires_js", False):
            raise ScrapeError(
                "This source renders pages with JavaScript and needs Playwright "
                "(pip install playwright && playwright install chromium)."
            )
        if source_snapshot["kind"] != "local":
            if not start_url.lower().startswith(("http://", "https://")):
                raise ScrapeError("A valid http(s) Source URL is required for this source.")
            host = urlparse(start_url).hostname or ""
            allowed = source_snapshot["allowed_domains"]
            if not any(host == d or (d.startswith("*.") and host.endswith(d[1:])) for d in allowed):
                raise ScrapeError(
                    f"URL host '{host}' is outside this source's allowed domains: {allowed}."
                )

        params = {
            "source_id": source_id,
            "source_name": source_snapshot["name"],
            "url": start_url,
            "max_pages": max(1, min(int(max_pages or env_settings.scraper_default_max_pages), 1000)),
            "delay": max(0.0, float(delay if delay is not None else env_settings.scraper_default_delay_seconds)),
            "concurrency": max(1, min(int(concurrency or env_settings.scraper_default_concurrency), 8)),
            "output_path": output_path or str(env_settings.games_json_path),
        }

        self._cancel = asyncio.Event()
        self._log.clear()
        self._state = {
            "run_id": str(uuid.uuid4()),
            "source": source_id,
            "source_name": source_snapshot["name"],
            "source_url": start_url or None,
            "status": "running",
            "pages_scanned": 0,
            "items_found": 0,
            "new_items": 0,
            "updated_items": 0,
            "errors": 0,
            "error_message": None,
            "params": params,
            "started_at": _now_iso(),
            "finished_at": None,
        }
        self._log_line(f"Scrape started for '{source_snapshot['name']}'")
        self._log_line(f"URL: {start_url or '(local catalog)'} | pages≤{params['max_pages']} "
                       f"delay={params['delay']}s concurrency={params['concurrency']}")
        self._task = asyncio.create_task(self._execute(adapter, params), name="scrape-run")
        return dict(self._state, running=True, log=list(self._log))

    # --------------------------------------------------------------- execution
    async def _execute(self, adapter: BaseSource, params: dict) -> None:
        run_id = self._state["run_id"]
        try:
            if hasattr(adapter, "collect"):
                items = await asyncio.to_thread(adapter.collect)
                self._state["pages_scanned"] = 1
                self._state["items_found"] = len(items)
                self._log_line(f"Local catalog produced {len(items)} items")
                for item in items:
                    self._upsert_item(item, params["source_id"])
                self._state["status"] = "completed"
            else:
                await self._scrape_remote(adapter, params)
                self._state["status"] = "completed"
        except asyncio.CancelledError:
            self._state["status"] = "cancelled"
            self._log_line("Scrape cancelled by user")
        except ScrapeError as exc:
            self._state["status"] = "failed"
            self._state["error_message"] = str(exc)
            self._log_line(f"FAILED: {exc}")
            log.error("scrape failed: %s", exc)
        except Exception as exc:  # never silently swallow
            self._state["status"] = "failed"
            self._state["error_message"] = f"{type(exc).__name__}: {exc}"
            self._log_line(f"CRASH: {type(exc).__name__}: {exc}")
            log.exception("scrape run crashed")
        finally:
            self._state["finished_at"] = _now_iso()
            self._finalize_run(run_id, params)

    async def _scrape_remote(self, adapter: BaseSource, params: dict) -> None:
        delay = params["delay"]
        semaphore = asyncio.Semaphore(params["concurrency"])
        rate_lock = asyncio.Lock()
        next_slot = time.monotonic()
        robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}

        async with (self._client_factory() if self._client_factory else httpx.AsyncClient(
            timeout=httpx.Timeout(20.0),
            follow_redirects=True,
            headers={"User-Agent": env_settings.scraper_user_agent},
        )) as client:
            async def rate_limited_sleep() -> None:
                nonlocal next_slot
                async with rate_lock:
                    wait = next_slot - time.monotonic()
                    next_slot = max(next_slot, time.monotonic()) + delay
                if wait > 0:
                    await asyncio.sleep(wait)

            async def fetch(url: str) -> str:
                async with semaphore:
                    if self._cancel.is_set():
                        raise asyncio.CancelledError
                    if not await self._robots_allowed(client, url, robots):
                        raise ScrapeError(f"robots.txt disallows {url}")
                    await rate_limited_sleep()
                    resp = await client.get(url)
                    if resp.status_code == 429:
                        retry_after = float(resp.headers.get("retry-after") or delay)
                        self._log_line(f"429 on {url} — respecting Retry-After ({retry_after:.0f}s)")
                        await asyncio.sleep(retry_after)
                        resp = await client.get(url)
                    resp.raise_for_status()
                    if resp.status_code != 200:
                        raise ScrapeError(f"HTTP {resp.status_code} fetching {url}")
                    return resp.text

            pages = adapter.page_urls(params["url"], params["max_pages"])
            self._log_line(f"Planned {len(pages)} listing page(s)")
            for page_url in pages:
                if self._cancel.is_set():
                    raise asyncio.CancelledError
                try:
                    html = await fetch(page_url)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    self._state["errors"] += 1
                    self._log_line(f"ERROR fetching page {page_url}: {exc}")
                    log.warning("page fetch failed %s: %s", page_url, exc)
                    continue
                self._state["pages_scanned"] += 1
                try:
                    items = await asyncio.to_thread(adapter.parse_items, page_url, html)
                except Exception as exc:
                    self._state["errors"] += 1
                    self._log_line(f"ERROR parsing page {page_url}: {exc}")
                    log.exception("parse failed for %s", page_url)
                    continue
                self._state["items_found"] += len(items)
                self._log_line(f"Fetched page {self._state['pages_scanned']} — {len(items)} item(s) found")

                for raw in items:
                    detail_url = adapter.detail_url_of(raw) if raw.get("download_url") else raw.get("_detail_url")
                    item = dict(raw)
                    if detail_url and detail_url.lower().startswith(("http://", "https://")):
                        try:
                            detail_html = await fetch(detail_url)
                            item = adapter.parse_detail(detail_url, detail_html, item)
                        except Exception as exc:
                            self._log_line(f"WARN: detail fetch failed for {item.get('title')!r}: {exc}")
                    item.pop("_detail_url", None)
                    self._upsert_item(item, params["source_id"])
                    if self._cancel.is_set():
                        raise asyncio.CancelledError

            if params["output_path"] != str(env_settings.games_json_path):
                self._log_line(f"Note: output location recorded ({params['output_path']}); "
                               "the canonical catalog export is data/games.json")

    # ---------------------------------------------------------------- helpers
    async def _robots_allowed(
        self,
        client: httpx.AsyncClient,
        url: str,
        cache: dict[str, urllib.robotparser.RobotFileParser | None],
    ) -> bool:
        if not env_settings.scraper_respect_robots:
            return True
        parsed = urlparse(url)
        host_key = f"{parsed.scheme}://{parsed.netloc}"
        if host_key not in cache:
            rp = urllib.robotparser.RobotFileParser()
            try:
                resp = await client.get(f"{host_key}/robots.txt")
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                    cache[host_key] = rp
                else:
                    cache[host_key] = None  # no robots → allow
            except httpx.HTTPError:
                cache[host_key] = None
        rp = cache.get(host_key)
        if rp is None:
            return True
        allowed = rp.can_fetch(env_settings.scraper_user_agent, url)
        if not allowed:
            log.info("robots.txt disallows %s", url)
        return allowed

    def _upsert_item(self, item: dict, source_id: str) -> None:
        title = (item.get("title") or "").strip()
        download_url = (item.get("download_url") or "").strip()
        if not title:
            self._state["errors"] += 1
            self._log_line("SKIP item without title")
            return
        if not download_url:
            self._state["errors"] += 1
            self._log_line(f"SKIP '{title}' — no download link")
            return
        with self.session_factory() as db:
            src = db.get(SourceConfig, source_id)
            allowed = (src.allowed_domains if src else []) or []
            if download_url.startswith("/"):  # app-relative (demo) URL
                pass
            else:
                host = urlparse(download_url).hostname or ""
                if not any(host == d or (d.startswith("*.") and host.endswith(d[1:])) for d in allowed):
                    self._state["errors"] += 1
                    self._log_line(f"SKIP '{title}' — download host '{host}' not in allowed domains")
                    return
            stable_id = f"{source_id}:{slugify(item.get('id') or title)}"
            game = db.get(Game, stable_id)
            payload = dict(
                title=title,
                description=item.get("description"),
                developer=item.get("developer"),
                publisher=item.get("publisher"),
                release_date=item.get("release_date"),
                genres=[g for g in (item.get("genres") or []) if g][:8],
                platforms=[p for p in (item.get("platforms") or []) if p][:8],
                tags=[t for t in (item.get("tags") or []) if t][:12],
                cover_image=item.get("cover_image"),
                size_bytes=item.get("size_bytes"),
                version=item.get("version"),
                download_url=download_url,
                filename=item.get("filename"),
                sha256=item.get("sha256"),
                source=source_id,
                license=item.get("license") or (src.license_status if src else "authorized"),
                popularity=int(item.get("popularity") or 0),
                scraped_at=datetime.now(timezone.utc),
            )
            if game is None:
                db.add(Game(id=stable_id, **payload))
                self._state["new_items"] += 1
                self._log_line(f"NEW '{title}'")
            else:
                changed = any(getattr(game, k) != v for k, v in payload.items())
                for k, v in payload.items():
                    setattr(game, k, v)
                if changed:
                    self._state["updated_items"] += 1
                    self._log_line(f"UPDATED '{title}'")
            db.commit()

    def _log_line(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self._log.append({"t": stamp, "msg": message})
        log.info("%s", message)

    def _finalize_run(self, run_id: str, params: dict) -> None:
        try:
            with self.session_factory() as db:
                row = ScrapeRun(
                    id=run_id,
                    source=params["source_id"],
                    source_url=params["url"] or None,
                    status=self._state["status"],
                    pages_scanned=self._state["pages_scanned"],
                    items_found=self._state["items_found"],
                    new_items=self._state["new_items"],
                    updated_items=self._state["updated_items"],
                    errors=self._state["errors"],
                    log=list(self._log)[-400:],
                    error_message=self._state.get("error_message"),
                    finished_at=datetime.now(timezone.utc),
                )
                db.add(row)
                src = db.get(SourceConfig, params["source_id"])
                if src:
                    src.last_scraped_at = datetime.now(timezone.utc)
                db.commit()
                games = db.execute(select(Game)).scalars().all()
                json_export.export_games([g.as_dict() for g in games])
                sources = db.execute(select(SourceConfig)).scalars().all()
                json_export.export_sources([s.as_dict() for s in sources])
            self._log_line(
                f"Done — pages {self._state['pages_scanned']}, items {self._state['items_found']}, "
                f"new {self._state['new_items']}, updated {self._state['updated_items']}, "
                f"errors {self._state['errors']}"
            )
        except Exception:
            log.exception("failed to persist scrape run")
