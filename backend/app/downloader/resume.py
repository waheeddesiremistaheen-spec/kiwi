"""Resume support: .part inspection and server capability probing."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import httpx

_CONTENT_RANGE_TOTAL = re.compile(r"/(\d+)\s*$")


@dataclass
class ServerInfo:
    accept_ranges: bool = False
    total_bytes: int | None = None
    etag: str | None = None
    last_modified: str | None = None


def part_size(path: str | Path) -> int:
    """Current size of a .part file (0 when missing)."""
    p = Path(path)
    try:
        return p.stat().st_size
    except OSError:
        return 0


def parse_total_from_headers(response: httpx.Response, offset: int = 0) -> int | None:
    """Total file size from Content-Range (preferred) or Content-Length."""
    cr = response.headers.get("content-range")
    if cr:
        m = _CONTENT_RANGE_TOTAL.search(cr)
        if m:
            return int(m.group(1))
    cl = response.headers.get("content-length")
    if cl and cl.isdigit():
        # full body (200) or a suffix we requested via Range: bytes=offset-
        return int(cl) + (offset if response.status_code == 206 and not cr else 0)
    return None


async def probe_server(
    client: httpx.AsyncClient, url: str, *, head_fallback: bool = True
) -> ServerInfo:
    """Ask the server whether it honours Range requests.

    Uses ``GET`` with ``Range: bytes=0-0`` because many servers report
    ``Accept-Ranges`` in headers yet ignore it in practice.
    """
    info = ServerInfo()
    try:
        async with client.stream(
            "GET", url, headers={"Range": "bytes=0-1"}
        ) as resp:
            info.etag = resp.headers.get("etag")
            info.last_modified = resp.headers.get("last-modified")
            cr = resp.headers.get("content-range")
            if resp.status_code == 206:
                info.accept_ranges = True
                m = _CONTENT_RANGE_TOTAL.search(cr or "")
                if m:
                    info.total_bytes = int(m.group(1))
                elif resp.headers.get("content-length", "").isdigit():
                    info.total_bytes = int(resp.headers["content-length"]) - 2
            elif resp.headers.get("accept-ranges", "").lower() == "bytes":
                # header claims support even though this request wasn't partial
                info.accept_ranges = True
                info.total_bytes = parse_total_from_headers(resp)
            # a successful GET (even non-range) still tells us the size
            if info.total_bytes is None and resp.status_code == 200:
                info.total_bytes = parse_total_from_headers(resp)
    except httpx.HTTPError:
        if not head_fallback:
            raise
        h = await client.head(url)
        info.etag = h.headers.get("etag")
        info.last_modified = h.headers.get("last-modified")
        info.accept_ranges = h.headers.get("accept-ranges", "").lower() == "bytes"
        cl = h.headers.get("content-length")
        if cl and cl.isdigit():
            info.total_bytes = int(cl)
    return info


@dataclass
class ResumeDecision:
    resume: bool
    offset: int
    reason: str | None = None


def decide(
    *, part_bytes: int,
    server: ServerInfo,
    stored_etag: str | None,
    stored_total: int | None,
) -> ResumeDecision:
    """Decide whether a download can continue from ``part_bytes``."""
    if part_bytes <= 0:
        return ResumeDecision(False, 0)

    if stored_etag and server.etag and stored_etag != server.etag:
        return ResumeDecision(False, 0, "File changed on the server — restarting from zero.")

    if server.total_bytes is not None:
        if stored_total is not None and stored_total != server.total_bytes:
            return ResumeDecision(False, 0, "Remote file size changed — restarting from zero.")
        if part_bytes > server.total_bytes:
            return ResumeDecision(
                False, 0, "Local partial file is larger than the remote file — restarting."
            )
        if part_bytes == server.total_bytes:
            return ResumeDecision(True, part_bytes, "Partial file already complete — verifying.")

    if not server.accept_ranges:
        return ResumeDecision(
            False, 0,
            "Server does not support HTTP Range requests; download will restart from zero "
            "after interruptions (resume not possible on this server).",
        )
    return ResumeDecision(True, part_bytes)
