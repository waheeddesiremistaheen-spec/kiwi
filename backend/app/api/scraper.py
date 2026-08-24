"""Scraper dashboard API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_scraper_manager, require_admin
from app.database import get_db
from app.models import ScrapeRun
from app.schemas import ScraperStart
from app.scraper.manager import ScrapeError, ScrapeManager

router = APIRouter(prefix="/api/scraper", tags=["scraper"])


@router.post("/start")
async def start_scrape(
    payload: ScraperStart,
    manager: ScrapeManager = Depends(get_scraper_manager),
    _: None = Depends(require_admin),
):
    try:
        return manager.start(
            source_id=payload.source_id,
            url=payload.url,
            max_pages=payload.max_pages,
            delay=payload.delay_seconds,
            concurrency=payload.concurrency,
            output_path=payload.output_path,
        )
    except ScrapeError as exc:
        raise HTTPException(409, str(exc))


@router.post("/cancel")
async def cancel_scrape(
    manager: ScrapeManager = Depends(get_scraper_manager),
    _: None = Depends(require_admin),
):
    if not manager.cancel():
        raise HTTPException(409, "No scrape is running")
    return {"cancelled": True}


@router.get("/status")
def scraper_status(manager: ScrapeManager = Depends(get_scraper_manager)):
    return manager.status() or {"status": "idle", "running": False, "log": []}


@router.get("/runs")
def list_runs(limit: int = 20, db: Session = Depends(get_db)):
    rows = db.execute(
        select(ScrapeRun).order_by(ScrapeRun.started_at.desc()).limit(min(limit, 100))
    ).scalars().all()
    return {"runs": [r.as_dict() for r in rows]}
