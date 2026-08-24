"""API integration tests.

Runs the real FastAPI app (lifespan included) with TestClient, and — for the
end-to-end download flow — a real uvicorn listener so the download manager
performs genuine HTTP against this very backend (demo files).
"""
from __future__ import annotations

import asyncio
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app as fastapi_app


@pytest.fixture(scope="module")
def client():
    with TestClient(fastapi_app) as c:  # lifespan runs: seeds demo catalog
        yield c


# ------------------------------------------------------------------- catalog
def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_games_list_and_filters(client):
    r = client.get("/api/games")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 6
    assert len(body["games"]) >= 6

    r = client.get("/api/games", params={"genre": "Arcade"})
    assert r.status_code == 200
    assert all("Arcade" in g["genres"] for g in r.json()["games"])

    r = client.get("/api/games", params={"q": "starlight"})
    assert any("Starlight" in g["title"] for g in r.json()["games"])


def test_game_detail_404(client):
    assert client.get("/api/games/nope").status_code == 404


def test_game_detail(client):
    games = client.get("/api/games").json()["games"]
    gid = games[0]["id"]
    r = client.get(f"/api/games/{gid}")
    assert r.status_code == 200
    assert r.json()["id"] == gid
    assert r.json()["download_url"]


def test_search(client):
    r = client.get("/api/search", params={"q": "roguelike"})
    assert r.status_code == 200
    assert "results" in r.json()

    r = client.get("/api/search", params={"q": ""})
    assert r.status_code == 422


def test_categories(client):
    r = client.get("/api/categories")
    assert r.status_code == 200
    body = r.json()
    assert body["total_games"] >= 6
    assert any(genre == "Arcade" for genre, _ in body["genres"])


# ------------------------------------------------------------------- sources
def test_sources_list(client):
    r = client.get("/api/sources")
    assert r.status_code == 200
    ids = [s["id"] for s in r.json()["sources"]]
    assert "demo-local" in ids


def test_source_create_requires_admin_token(client):
    # no token configured -> auth disabled -> should succeed
    payload = {
        "name": "My Authorized Feed",
        "base_url": "https://files.mydomain.example",
        "allowed_domains": ["files.mydomain.example"],
        "license_status": "authorized",
    }
    r = client.post("/api/sources", json=payload)
    assert r.status_code == 201
    assert r.json()["allowed_domains"] == ["files.mydomain.example"]


def test_source_create_validates_url(client):
    r = client.post("/api/sources", json={
        "name": "Bad", "base_url": "javascript:alert(1)", "allowed_domains": ["x.example"],
    })
    assert r.status_code == 422


def test_demo_source_cannot_be_deleted(client):
    r = client.delete("/api/sources/demo-local")
    assert r.status_code == 400


# ------------------------------------------------------------------ settings
def test_settings_roundtrip(client):
    r = client.get("/api/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["max_concurrent_downloads"] >= 1

    r = client.put("/api/settings", json={"max_concurrent_downloads": 4})
    assert r.status_code == 200
    assert r.json()["max_concurrent_downloads"] == 4
    client.put("/api/settings", json={"max_concurrent_downloads": 3})


def test_settings_reject_bad_values(client):
    assert client.put("/api/settings", json={"max_concurrent_downloads": 99}).status_code == 422


def test_storage_endpoint(client):
    r = client.get("/api/storage")
    assert r.status_code == 200
    body = r.json()
    assert body["total_bytes"] > 0
    assert "download_dir" not in body
    assert body["path"]


# --------------------------------------------------------------------- logs
def test_logs_endpoints(client):
    r = client.get("/api/logs")
    assert r.status_code == 200
    names = [f["name"] for f in r.json()["files"]]
    assert "application.log" in names

    r = client.get("/api/logs/application.log", params={"lines": 5})
    assert r.status_code == 200
    assert isinstance(r.json()["lines"], list)

    # unknown log names must 404 (no path tricks)
    r = client.get("/api/logs/secrets.log")
    assert r.status_code == 404


# ------------------------------------------------------------------ scraper
def test_scraper_status_and_start(client):
    r = client.get("/api/scraper/status")
    assert r.status_code == 200

    r = client.post("/api/scraper/start", json={"source_id": "demo-local"})
    assert r.status_code == 200
    body = r.json()
    assert body["running"] is True

    # wait for the local demo scrape to finish
    deadline = time.time() + 15
    while time.time() < deadline:
        status = client.get("/api/scraper/status").json()
        if not status.get("running"):
            break
        time.sleep(0.1)
    assert status["status"] == "completed"
    assert status["new_items"] + status["updated_items"] >= 6

    r = client.get("/api/scraper/runs")
    assert r.status_code == 200
    assert len(r.json()["runs"]) >= 1


def test_scraper_rejects_unknown_source(client):
    r = client.post("/api/scraper/start", json={"source_id": "does-not-exist"})
    assert r.status_code == 409


# ---------------------------------------------------------------- downloads
def test_download_create_validation(client):
    assert client.post("/api/downloads", json={}).status_code == 422
    r = client.post("/api/downloads", json={"url": "http://evil.example/x.zip", "title": "X"})
    assert r.status_code == 400
    assert "allowlist" in r.json()["detail"]


def test_download_404(client):
    assert client.get("/api/downloads/none").status_code == 404


# --------------------------------------------- end-to-end real HTTP download
@pytest.fixture(scope="module")
def live_base():
    """A real backend process: true HTTP downloads against its own data dir."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    from tests.conftest import TMP

    base = "http://127.0.0.1:8766"
    env = {
        **os.environ,
        "KH_DATA_DIR": str(TMP / "e2e-data"),
        "KH_DOWNLOAD_DIR": str(TMP / "e2e-downloads"),
        "KH_LOG_DIR": str(TMP / "e2e-logs"),
        "KH_SERVER_BASE_URL": base,
        "KH_BACKEND_PORT": "8766",
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app",
         "--host", "127.0.0.1", "--port", "8766", "--log-level", "warning"],
        cwd=str(Path(__file__).resolve().parents[1]),
        env=env,
    )
    deadline = time.time() + 30
    ready = False
    while time.time() < deadline:
        try:
            httpx.get(f"{base}/api/health", timeout=1)
            ready = True
            break
        except httpx.HTTPError:
            time.sleep(0.25)
    assert ready, "live backend did not start"
    yield base
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:  # pragma: no cover
        proc.kill()


def test_end_to_end_demo_download_with_pause_resume(live_base):
    api = httpx.Client(base_url=live_base, timeout=30)
    games = api.get("/api/games", params={"q": "Neon Serpent"}).json()["games"]
    game = games[0]
    assert game["sha256"], "demo games must carry a checksum"

    r = api.post("/api/downloads", json={"game_id": game["id"]})
    assert r.status_code == 201
    dl_id = r.json()["download_id"]

    # pause immediately (queued or mid-flight — either is a valid pause point)
    assert api.post(f"/api/downloads/{dl_id}/pause").status_code == 200
    row = _poll_status(api, dl_id, {"paused", "completed"}, 10)
    assert row["status"] in ("paused", "completed"), row["status"]

    if row["status"] == "paused":
        time.sleep(0.3)
        assert api.get(f"/api/downloads/{dl_id}").json()["status"] == "paused"
        api.post(f"/api/downloads/{dl_id}/resume")

    final = _poll_status(api, dl_id, {"completed", "failed", "verification_failed"}, 60)
    assert final["status"] == "completed", final
    assert final["progress"] == 100.0
    assert final["message"] and "verified" in final["message"]

    from pathlib import Path

    f = Path(final["file_path"])
    assert f.exists() and f.stat().st_size == game["size_bytes"]
    assert not Path(final["part_path"]).exists()
    # the completed file must hash to the cataloged checksum
    import hashlib

    assert hashlib.sha256(f.read_bytes()).hexdigest() == game["sha256"]

    # a completed download does not block a fresh one (new row, unique filename)
    r2 = api.post("/api/downloads", json={"game_id": games[0]["id"]})
    assert r2.status_code == 201
    new_id = r2.json()["download_id"]
    assert new_id != dl_id
    api.delete(f"/api/downloads/{new_id}?remove_file=true")

    listing = api.get("/api/downloads").json()
    assert any(d["download_id"] == dl_id for d in listing["downloads"])

    api.delete(f"/api/downloads/{dl_id}?remove_file=true")
    assert api.get(f"/api/downloads/{dl_id}").status_code == 404


def test_end_to_end_survives_client_refresh(live_base):
    """Downloads continue even when the 'browser' client goes away entirely."""
    api = httpx.Client(base_url=live_base, timeout=30)
    games = api.get("/api/games", params={"q": "Starlight"}).json()["games"]
    r = api.post("/api/downloads", json={"game_id": games[0]["id"]})
    dl_id = r.json()["download_id"]

    api.close()  # the "browser tab" disappears

    poller = httpx.Client(base_url=live_base, timeout=30)  # a fresh tab
    final = _poll_status(poller, dl_id, {"completed", "failed", "verification_failed"}, 90)
    assert final["status"] == "completed", final
    poller.delete(f"/api/downloads/{dl_id}?remove_file=true")
    poller.close()


def _poll_status(api, dl_id, targets, timeout):
    deadline = time.time() + timeout
    row = None
    while time.time() < deadline:
        row = api.get(f"/api/downloads/{dl_id}").json()
        if row["status"] in targets:
            return row
        time.sleep(0.2)
    raise AssertionError(f"download stuck in {row and row['status']}: {row}")


def test_websocket_snapshot(client):
    with client.websocket_connect("/ws/downloads") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "snapshot"
        assert isinstance(msg["data"], list)
