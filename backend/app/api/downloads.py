"""Download API: create, list, inspect, control, reorder, delete."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_download_manager, require_admin
from app.database import get_db
from app.downloader.manager import DownloadManager
from app.models import Game
from app.schemas import DownloadCreate, ReorderRequest
from app.services.security import SecurityError
from app.services.storage import StorageError

router = APIRouter(prefix="/api", tags=["downloads"])


def _serialize(manager: DownloadManager, db: Session):
    items = manager.repo.list()
    by_id = {d["download_id"]: d for d in items}
    game_ids = {d["game_id"] for d in items if d["game_id"]}
    covers: dict[str, str | None] = {}
    for gid in game_ids:
        game = db.get(Game, gid)
        covers[gid] = game.cover_image if game else None
    for d in items:
        d["cover_image"] = covers.get(d["game_id"])
        d["active"] = d["download_id"] in manager._workers
    return items


@router.post("/downloads", status_code=201)
async def create_download(
    payload: DownloadCreate,
    manager: DownloadManager = Depends(get_download_manager),
    db: Session = Depends(get_db),
):
    if payload.game_id:
        game = db.get(Game, payload.game_id)
        if game is None:
            raise HTTPException(404, "Game not found")
        if not game.download_url:
            raise HTTPException(400, "This catalog entry has no download URL")
        try:
            row, created = manager.create_download(
                url=game.download_url,
                title=game.title,
                filename=game.filename,
                game_id=game.id,
                sha256=game.sha256,
                size_bytes=game.size_bytes,
            )
        except SecurityError as exc:
            raise HTTPException(400, str(exc))
        except (StorageError, ValueError) as exc:
            raise HTTPException(400, str(exc))
        await manager.export_state()
        await manager.broadcast_update(row)
        return {**row, "already_existed": not created}

    if not payload.url or not payload.title:
        raise HTTPException(422, "Provide game_id, or url + title")

    try:
        row, created = manager.create_download(
            url=payload.url,
            title=payload.title,
            filename=payload.filename,
            sha256=payload.sha256,
            size_bytes=payload.size_bytes,
        )
    except SecurityError as exc:
        raise HTTPException(400, str(exc))
    except (StorageError, ValueError) as exc:
        raise HTTPException(400, str(exc))
    await manager.export_state()
    await manager.broadcast_update(row)
    return {**row, "already_existed": not created}


@router.get("/downloads")
def list_downloads(
    status: str | None = None,
    manager: DownloadManager = Depends(get_download_manager),
    db: Session = Depends(get_db),
):
    items = _serialize(manager, db)
    if status:
        items = [d for d in items if d["status"] == status]
    return {
        "downloads": items,
        "max_concurrent": manager.effective.max_concurrent_downloads,
        "active": manager.active_count,
    }


@router.get("/downloads/{download_id}")
def get_download(
    download_id: str,
    manager: DownloadManager = Depends(get_download_manager),
    db: Session = Depends(get_db),
):
    row = manager.repo.get(download_id)
    if row is None:
        raise HTTPException(404, "Download not found")
    row["active"] = download_id in manager._workers
    if row["game_id"]:
        game = db.get(Game, row["game_id"])
        if game:
            row["game"] = game.as_dict()
            row["cover_image"] = game.cover_image
    return row


def _control(manager: DownloadManager, download_id: str, fn, label: str) -> dict:
    result = fn(download_id)
    if result is None:
        raise HTTPException(404, "Download not found")
    return result


@router.post("/downloads/{download_id}/pause")
async def pause_download(
    download_id: str,
    manager: DownloadManager = Depends(get_download_manager),
):
    row = _control(manager, download_id, manager.request_pause, "pause")
    await manager.export_state()
    return row


@router.post("/downloads/{download_id}/resume")
async def resume_download(
    download_id: str,
    manager: DownloadManager = Depends(get_download_manager),
):
    row = _control(manager, download_id, manager.request_resume, "resume")
    await manager.export_state()
    await manager.broadcast_update(row)
    return row


@router.post("/downloads/{download_id}/cancel")
async def cancel_download(
    download_id: str,
    manager: DownloadManager = Depends(get_download_manager),
):
    row = _control(manager, download_id, manager.request_cancel, "cancel")
    await manager.export_state()
    return row


@router.post("/downloads/{download_id}/retry")
async def retry_download(
    download_id: str,
    manager: DownloadManager = Depends(get_download_manager),
):
    row = _control(manager, download_id, manager.request_retry, "retry")
    await manager.export_state()
    return row


@router.post("/downloads/retry-failed")
async def retry_all_failed(manager: DownloadManager = Depends(get_download_manager)):
    rows = [d for d in manager.repo.list()
            if d["status"] in ("failed", "verification_failed", "cancelled")]
    for d in rows:
        manager.request_retry(d["download_id"])
    return {"retried": len(rows)}


@router.post("/downloads/reorder")
async def reorder_downloads(
    payload: ReorderRequest,
    manager: DownloadManager = Depends(get_download_manager),
):
    await manager.reorder(payload.ids)
    return {"downloads": manager.repo.list()}


@router.delete("/downloads/{download_id}")
async def delete_download(
    download_id: str,
    remove_file: bool = Query(False),
    manager: DownloadManager = Depends(get_download_manager),
    _: None = Depends(require_admin),
):
    row = await manager.delete(download_id, remove_file=remove_file)
    if row is None:
        raise HTTPException(404, "Download not found")
    return {"deleted": download_id, "removed_file": remove_file}


@router.post("/downloads/pause-all")
async def pause_all(manager: DownloadManager = Depends(get_download_manager)):
    await manager.pause_all()
    return {"paused": True}
