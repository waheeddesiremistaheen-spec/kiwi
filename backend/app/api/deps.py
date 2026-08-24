"""Shared API dependencies (admin auth, manager handles)."""
from __future__ import annotations

from fastapi import Header, HTTPException, Request

from app.services.logger import get_logger

log = get_logger("application")


def get_download_manager(request: Request):
    return request.app.state.download_manager


def get_scraper_manager(request: Request):
    return request.app.state.scraper_manager


async def require_admin(
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> None:
    """Protect administrative endpoints.

    When ``admin_token`` is configured (env or Settings UI) every admin call
    must carry it in the ``X-Admin-Token`` header. With an empty token the app
    runs in single-user local mode and auth is disabled.
    """
    manager = request.app.state.download_manager
    expected = manager.effective.admin_token
    if not expected:
        return
    if x_admin_token != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Admin-Token header")
