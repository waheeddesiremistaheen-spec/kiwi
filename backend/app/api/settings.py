"""Settings API (read for everyone, write for admins)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_download_manager, require_admin
from app.database import get_db
from app.downloader.manager import DownloadManager
from app.schemas import SettingsUpdate
from app.services import settings_service, storage as storage_svc

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings")
def get_settings(manager: DownloadManager = Depends(get_download_manager)):
    return manager.effective.as_dict()


@router.put("/settings")
async def update_settings(
    payload: SettingsUpdate,
    manager: DownloadManager = Depends(get_download_manager),
    db: Session = Depends(get_db),
    _: None = Depends(require_admin),
):
    changes = {k: v for k, v in payload.model_dump().items() if v is not None}
    if "download_dir" in changes:
        try:
            import pathlib

            new_dir = pathlib.Path(changes["download_dir"]).expanduser()
            new_dir.mkdir(parents=True, exist_ok=True)
            changes["download_dir"] = str(new_dir.resolve())
        except OSError as exc:
            raise HTTPException(400, f"Cannot use download directory: {exc}")
    try:
        settings_service.save_overrides(db, changes)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    manager.reload_settings()
    if "max_concurrent_downloads" in changes:
        manager.kick()
    return manager.effective.as_dict()


@router.get("/storage")
def get_storage(manager: DownloadManager = Depends(get_download_manager)):
    import os

    directory = manager.effective.download_dir
    usage = storage_svc.disk_usage(directory)
    downloaded_bytes = 0
    for entry in os.scandir(usage.path):
        try:
            downloaded_bytes += entry.stat().st_size
        except OSError:
            continue
    return {
        **usage.as_dict(),
        "downloaded_bytes": downloaded_bytes,
        "downloaded_human": _human(downloaded_bytes),
        "max_file_size_gb": float(manager.effective.get("max_file_size_gb") or 0),
        "free_warning": usage.free_bytes < 5 * 1024**3,
    }


def _human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"
