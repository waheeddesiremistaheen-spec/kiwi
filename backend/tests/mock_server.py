"""An in-process ASGI file server used by the test-suite.

Features:
* standard + Range (``bytes=``) requests — powers resume testing;
* streaming in small chunks with delays (realistic timing, lets tests pause
  a download while it is in flight);
* failure injection through the global ``STATE`` dict (5xx, 429+Retry-After,
  timeouts, mid-stream connection resets);
* per-path request counters so tests can assert exactly which ranges were
  requested.
"""
from __future__ import annotations

import asyncio

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import Route

CHUNK = 8 * 1024

# name -> bytes
FILES: dict[str, bytes] = {}
# name -> list of Range headers received (None when absent)
REQUESTS: dict[str, list[str | None]] = {}
# failure scenarios: name -> dict
#   {"fail_status": 503, "remaining": 2}              first N requests fail with status
#   {"fail_status": 429, "remaining": 1, "retry_after": 1}
#   {"timeout_after": 1024, "hang": True}             read timeout mid-stream
#   {"reset_after": 65536}                            connection reset mid-stream
#   {"no_range": True}                                ignore Range headers
STATE: dict[str, dict] = {}


def reset(files: dict[str, bytes] | None = None, state: dict[str, dict] | None = None) -> None:
    FILES.clear()
    FILES.update(files or {})
    REQUESTS.clear()
    STATE.clear()
    STATE.update(state or {})


def _parse_range(header: str | None) -> tuple[int, int | None] | None:
    if not header or not header.startswith("bytes="):
        return None
    spec = header[len("bytes="):]
    if "," in spec:
        return None
    start_s, _, end_s = spec.partition("-")
    try:
        start = int(start_s)
    except ValueError:
        return None
    end = int(end_s) if end_s else None
    return start, end


async def serve(request: Request) -> Response:
    name = request.path_params["name"].lstrip("/")
    data = FILES.get(name)
    REQUESTS.setdefault(name, []).append(request.headers.get("range"))
    if data is None:
        return Response(status_code=404, content=b"not found")
    scenario = STATE.get(name, {})

    remaining = scenario.get("remaining", 0)
    if remaining and scenario.get("fail_status"):
        scenario["remaining"] = remaining - 1
        headers = {}
        if "retry_after" in scenario:
            headers["retry-after"] = str(scenario["retry_after"])
        return Response(status_code=int(scenario["fail_status"]), headers=headers,
                        content=b"temporary failure")

    range_header = request.headers.get("range")
    if scenario.get("no_range"):
        range_header = None
    rng = _parse_range(range_header)

    total = len(data)
    if rng is None:
        start, end = 0, total - 1
    else:
        start, end = rng
        if start >= total:
            return Response(
                status_code=416,
                headers={"content-range": f"bytes */{total}"},
                content=b"range not satisfiable",
            )
        end = min(end if end is not None else total - 1, total - 1)

    headers = {
        "accept-ranges": "bytes",
        "etag": '"mock-etag-v1"',
        "content-length": str(end - start + 1),
    }
    if rng is not None:
        headers["content-range"] = f"bytes {start}-{end}/{total}"

    delay = scenario.get("delay", 0.002)
    reset_after = scenario.get("reset_after")
    timeout_after = scenario.get("timeout_after")

    async def gen():
        pos = start
        while pos <= end:
            chunk = data[pos:pos + CHUNK]
            if reset_after is not None and pos - start + len(chunk) > reset_after:
                scenario.pop("reset_after", None)  # one-shot: next attempt succeeds
                raise ConnectionError("simulated connection reset")
            if timeout_after is not None and pos - start + len(chunk) > timeout_after:
                scenario.pop("timeout_after", None)  # one-shot
                await asyncio.sleep(30)  # forces a client read timeout
            yield chunk
            pos += len(chunk)
            if delay:
                await asyncio.sleep(delay)

    return StreamingResponse(gen(), status_code=206 if rng is not None else 200,
                             headers=headers)


async def serve_bytes(request: Request) -> Response:
    """Small helper endpoint returning arbitrary text (robots.txt etc.)."""
    return Response(content=FILES.get("_text_" + request.path_params["name"], b""),
                    media_type="text/plain")


async def robots(request: Request) -> Response:
    return Response(content=STATE.get("_robots", b"").decode() if isinstance(STATE.get("_robots"), bytes) else str(STATE.get("_robots", "")),
                    media_type="text/plain")


async def hang(request: Request) -> Response:
    await asyncio.sleep(30)
    return Response(content=b"late")


app = Starlette(routes=[
    Route("/files/{name:path}", serve, methods=["GET"]),
    Route("/robots.txt", robots, methods=["GET"]),
    Route("/hang", hang, methods=["GET"]),
    Route("/text/{name}", serve_bytes, methods=["GET"]),
])
