"""KiwiHub — local game/software catalog with a resilient download manager.

Run:  uvicorn app.main:app --host 127.0.0.1 --port 8000  (from backend/)
"""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import database
from app.api import downloads as downloads_api
from app.api import games as games_api
from app.api import logs as logs_api
from app.api import scraper as scraper_api
from app.api import settings as settings_api
from app.api import sources as sources_api
from app.config import settings
from app.downloader.manager import DownloadManager
from app.scraper.manager import ScrapeManager
from app.services.demo import seed_demo_games
from app.services.logger import get_logger, setup_logging

setup_logging()
log = get_logger("application")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---- startup ---------------------------------------------------------
    database.create_all()
    with database.SessionLocal() as db:
        seed_demo_games(db)  # first run only creates; later runs refresh checksums
    app.state.download_manager = DownloadManager()
    app.state.scraper_manager = ScrapeManager(database.SessionLocal)
    await app.state.download_manager.start()
    log.info("KiwiHub backend ready on port %s", settings.backend_port)

    yield

    # ---- shutdown --------------------------------------------------------
    await app.state.download_manager.shutdown()
    log.info("KiwiHub backend stopped")


app = FastAPI(
    title="KiwiHub",
    description="Local game/software catalog & download manager",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(games_api.router)
app.include_router(downloads_api.router)
app.include_router(settings_api.router)
app.include_router(scraper_api.router)
app.include_router(sources_api.router)
app.include_router(logs_api.router)


# ---------------------------------------------------------------- demo files
_DEMO_DIR = Path(settings.data_dir) / "demo-files"
_DEMO_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/demo-files", StaticFiles(directory=str(_DEMO_DIR)), name="demo-files")


# ---------------------------------------------------------------- websocket
@app.websocket("/ws/downloads")
async def downloads_ws(ws: WebSocket):
    """Live download progress stream. Sends a snapshot first, then updates."""
    await ws.accept()
    manager: DownloadManager = ws.app.state.download_manager
    queue = manager.subscribe()
    try:
        snapshot = await manager.snapshot()
        await ws.send_text(json.dumps({"type": "snapshot", "data": snapshot}))
        while True:
            payload = await queue.get()
            await ws.send_text(json.dumps(payload, default=str))
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # pragma: no cover
        log.debug("websocket error: %s", exc)
    finally:
        manager.unsubscribe(queue)


# ------------------------------------------------------------------- health
@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "app": "KiwiHub",
        "version": "1.0.0",
        "active_downloads": (
            app.state.download_manager.active_count
            if hasattr(app.state, "download_manager")
            else 0
        ),
    }


# ------------------------------------------------- optional frontend build
# When frontend/dist exists (npm run build) the backend serves the whole SPA
# on its own port, giving a single-process production mode.
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=str(_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Not found")
        target = (_DIST / full_path).resolve()
        if str(target).startswith(str(_DIST)) and target.is_file():
            return FileResponse(target)
        return FileResponse(_DIST / "index.html")
