"""Sources management API."""
from __future__ import annotations

from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.database import get_db
from app.models import SourceConfig
from app.schemas import SourceCreate, SourceUpdate
from app.scraper.parser import slugify
from app.scraper.sources import ALL_SOURCES
from app.services import json_export

router = APIRouter(prefix="/api/sources", tags=["sources"])


@router.get("")
def list_sources(db: Session = Depends(get_db)):
    rows = db.execute(select(SourceConfig)).scalars().all()
    out = []
    for row in rows:
        data = row.as_dict()
        data["adapter_available"] = row.id in ALL_SOURCES or row.id == "generic-html"
        data["adapter_kind"] = (
            ALL_SOURCES[row.id].id if row.id in ALL_SOURCES else
            ("generic-html" if row.kind == "scraper" else None)
        )
        out.append(data)
    return {"sources": out, "adapters": sorted(ALL_SOURCES.keys())}


@router.post("", status_code=201)
def create_source(
    payload: SourceCreate,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
):
    source_id = payload.id or slugify(payload.name)
    if db.get(SourceConfig, source_id):
        raise HTTPException(409, f"Source '{source_id}' already exists")
    host = urlparse(payload.base_url).hostname or ""
    domains = [d.strip().lower() for d in payload.allowed_domains if d.strip()] or [host]
    row = SourceConfig(
        id=source_id,
        name=payload.name,
        kind=payload.kind,
        base_url=payload.base_url,
        allowed_domains=domains,
        license_status=payload.license_status,
        notes=payload.notes,
        enabled=True,
    )
    db.add(row)
    db.commit()
    _export(db)
    return row.as_dict()


@router.put("/{source_id}")
def update_source(
    source_id: str,
    payload: SourceUpdate,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
):
    row = db.get(SourceConfig, source_id)
    if row is None:
        raise HTTPException(404, "Source not found")
    if payload.enabled is not None:
        row.enabled = payload.enabled
    if payload.name:
        row.name = payload.name
    if payload.allowed_domains is not None and payload.allowed_domains:
        row.allowed_domains = [d.strip().lower() for d in payload.allowed_domains if d.strip()]
    if payload.notes is not None:
        row.notes = payload.notes
    db.commit()
    _export(db)
    return row.as_dict()


@router.delete("/{source_id}")
def delete_source(
    source_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
):
    row = db.get(SourceConfig, source_id)
    if row is None:
        raise HTTPException(404, "Source not found")
    if source_id == "demo-local":
        raise HTTPException(400, "The built-in demo source cannot be deleted")
    db.delete(row)
    db.commit()
    _export(db)
    return {"deleted": source_id}


def _export(db: Session) -> None:
    rows = db.execute(select(SourceConfig)).scalars().all()
    json_export.export_sources([r.as_dict() for r in rows])
