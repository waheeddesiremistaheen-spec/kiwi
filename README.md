# 🥝 KiwiHub — Local Game & Software Catalog with a Resilient Download Manager

A production-quality **local web application** for Windows (also runs on Linux/macOS): a
modern game-library UI on top of a **FastAPI** backend with an asyncio download engine that
behaves like a messenger-app download manager — streaming, resumable, self-healing,
checksum-verified, and completely independent of the browser.

```text
Authorized Game/Software Sources
             ↓
        Web Scraper  (robots.txt-aware, rate-limited)
             ↓
        Data Parser  (JSON-LD / OpenGraph / custom adapters)
             ↓
        games.json   (SQLite is the primary DB, JSON is the export)
             ↓
       Web Application  (React + TS + Vite + Tailwind, dark UI)
             ↓
        Download API  (REST + WebSocket progress)
             ↓
     Resumable Downloader  (Range requests, retries, backoff)
             ↓
      Local PC Storage  (verified files, never fake-complete)
```

> **Legal by design.** KiwiHub ships with **no** built-in third-party game sources. It comes
> with a configurable *source adapter* system, a generic metadata scraper, and a **demo
> catalog generated locally by the app itself** (so everything works out of the box without
> touching anyone's rights). You point it at sources **you own or are authorized to use**.
> The scraper honours robots.txt, request delays, Retry-After headers, and never bypasses
> logins, CAPTCHAs, DRM or access controls.

---

## Quick start (Windows 10/11)

```powershell
# 1. install (checks Python + Node, creates venv, installs deps)
.\scripts\install.ps1

# 2. run (backend :8000 + frontend :3000, opens your browser)
.\scripts\start.ps1
```

or simply **double-click `start.bat`** — it performs the checks, installs anything missing
on first run, starts both servers and opens <http://localhost:3000>.

| What            | URL                              |
|-----------------|----------------------------------|
| Frontend        | http://localhost:3000            |
| Backend API     | http://localhost:8000            |
| API docs (Swagger) | http://localhost:8000/docs    |

Stop everything: `.\scripts\stop.ps1`

Production-ish single-process mode (builds the frontend, serves it from the backend):

```powershell
.\scripts\start.ps1 -Build     # app on http://localhost:8000
```

### Requirements
* Python 3.10+ (`python` or `py` on PATH)
* Node.js 18+ (for the frontend toolchain)
* No GPU/admin rights needed; everything stays in the project folder

### Docker (optional)

```bash
docker compose up --build
# frontend  http://localhost:3000
# backend   http://localhost:8000
```

`data/`, `downloads/` and `logs/` are bind-mounted, so your catalog, download history and
files survive container rebuilds.

### Linux / macOS

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --port 8000 &      # backend
cd ../frontend && npm install && npm run dev -- --port 3000  # frontend
```

---

## First five minutes

1. **Home** shows the built-in demo catalog (6 fictional titles with locally generated
   files + SVG covers). Everything you see is real: try a download, pause it, watch the
   speed/ETA, kill the backend and restart — it comes back and finishes.
2. **Scraper** → pick the demo source → *Start scrape* to see the live dashboard (pages,
   items, new/updated/errors, streaming log).
3. **Sources** → register your own authorized source (name + base URL + allowed domains),
   then scrape it with the same dashboard.
4. **Settings** → set your real download directory (e.g. `C:\Games\Downloads`), concurrency,
   size limits, and security options.

---

## The download engine

Nothing here is a browser download. The browser only *observes* — all transfers are run by
the backend's asyncio download manager.

**State machine**

```text
QUEUED → CONNECTING → DOWNLOADING → VERIFYING → COMPLETED
            ↓            ↑   ↓
          PAUSED ←———————┘   (user pause/resume)
DOWNLOADING → WAITING_NETWORK → DOWNLOADING     (connection lost; waits, then resumes)
DOWNLOADING → RETRYING → DOWNLOADING            (HTTP 408/429/5xx; exponential backoff)
RETRYING  → FAILED                              (attempts exhausted / permanent 4xx)
VERIFYING → VERIFICATION_FAILED                 (size or SHA-256 mismatch)
any       → CANCELLED                           (user)
```

**Resilience**

* **Streaming** — files are written in 64 KB chunks to `<name>.part`; never buffered in RAM.
* **Resume** — `Range`/`Content-Range`/`Accept-Ranges` handled properly; the next attempt
  continues from the `.part` size. If the server changed the file (ETag/size mismatch) or
  doesn't support ranges, KiwiHub restarts from zero and *tells you why*.
* **Backoff** — 2 s → 4 s → 8 s → … capped at 60 s (configurable), `Retry-After` honoured
  on 429/503, jittered so it never hammers anyone.
* **Network loss** — status flips to *Waiting for network*; it keeps trying (capped at 30
  minutes by default) rather than corrupting the file, then fails cleanly with a *Retry*.
* **Verification** — size check + streamed SHA-256. A file is **never** renamed from
  `.part` to its final name until verification passes, so an incomplete/corrupt file can
  never masquerade as complete. Failures surface as *Verification failed* with one-click
  re-download.
* **Survives refresh & restart** — downloads live in the backend process and all state is
  persisted in SQLite (`data/kiwihub.db`) plus `data/downloads.json`. On startup the app
  scans incomplete rows, inspects `.part` files, and resumes them automatically.
* **Concurrency** — 1–5 simultaneous downloads (default 3), queue with priorities and
  reordering, per-download speed/ETA via WebSocket (`/ws/downloads`) with polling fallback.
* **Storage safety** — before starting, KiwiHub checks that the expected size (+ 512 MB
  margin) fits on the drive and refuses with a clear message otherwise; it also watches
  free space during the transfer.

---

## Adding authorized sources

**Option A — no code (generic adapter).** *Sources → Add source*: name, base URL, allowed
domains, license status. The generic adapter extracts JSON-LD (`SoftwareApplication`,
`VideoGame`, `Product`) and OpenGraph metadata, plus `.zip/.7z/.exe/...` links from listing
pages. Pagination follows classic `?page=N` schemes. Items without a download link are
skipped; links outside the allowed domains are refused.

**Option B — a Python adapter (full control).** Copy
`backend/app/scraper/sources/example_template.py`, rename the class + `id`, implement
`page_urls()` / `parse_items()` (selectors of your choice via BeautifulSoup), and register
it in `backend/app/scraper/sources/__init__.py`:

```python
class MyStudioSource(BaseSource):
    id = "my-studio"
    name = "My Studio official mirror"
    base_url = "https://files.mystudio.example"
    allowed_domains = ["files.mystudio.example", "cdn.mystudio.example"]
    license_status = "owned"          # or authorized / open-source / public-domain

    def page_urls(self, start_url, max_pages): ...
    def parse_items(self, page_url, html): ...
```

Hard rules enforced regardless of adapter code: requests never leave `allowed_domains`;
robots.txt is checked (disable with `KH_SCRAPER_RESPECT_ROBOTS=false`); delays/concurrency
are enforced globally; CAPTCHA/login/DRM pages fail loudly and are never bypassed.
JavaScript-rendered sources can be supported by installing Playwright
(`pip install playwright && playwright install chromium`) and setting `requires_js = True`
on the adapter — set it only for sources whose terms permit automated access.

**Demo source.** `demo-local` regenerates the built-in catalog from files KiwiHub creates
itself — handy as a template and for testing downloads offline.

### JSON export

* `data/games.json` — the catalog (stable IDs: `<source>:<slug>`, upserts never duplicate)
* `data/downloads.json` — download history/state
* `data/sources.json` — registered sources

SQLite (`data/kiwihub.db`) is the primary store; these files are kept in sync and are
re-emitted after every scrape / download-state change.

---

## Configuration

Defaults come from environment variables / `backend/.env` (copy `backend/.env.example`);
anything editable in the **Settings** page is persisted in the DB and overrides the env.

| Variable | Default | Meaning |
|---|---|---|
| `KH_BACKEND_PORT` | `8000` | backend port |
| `KH_CORS_ORIGINS` | `http://localhost:3000,...` | allowed browser origins |
| `KH_SERVER_BASE_URL` | `http://127.0.0.1:8000` | how the app addresses itself |
| `KH_DOWNLOAD_DIR` | `./downloads` | where completed files land |
| `KH_DATA_DIR` / `KH_LOG_DIR` | `./data` / `./logs` | database/JSON and logs |
| `KH_MAX_CONCURRENT_DOWNLOADS` | `3` | simultaneous downloads (1–5) |
| `KH_MAX_FILE_SIZE_GB` | `0` (off) | refuse larger downloads |
| `KH_RETRY_BASE_DELAY_SECONDS` / `KH_MAX_RETRY_DELAY_SECONDS` | `2` / `60` | backoff bounds |
| `KH_MAX_HTTP_ATTEMPTS` | `8` | attempts per HTTP failure class |
| `KH_NETWORK_MAX_WAIT_SECONDS` | `1800` | how long to wait for the network |
| `KH_READ_TIMEOUT_SECONDS` | `30` | per-read HTTP timeout |
| `KH_VERIFY_CHECKSUMS` | `true` | verify SHA-256 when known |
| `KH_ADMIN_TOKEN` | *(empty)* | protects admin endpoints; empty = local no-auth mode |
| `KH_ALLOW_LOCAL_HOSTS` | `true` | allow localhost/LAN sources (needed for demo) |
| `KH_EXTRA_ALLOWED_HOSTS` | — | extra download hosts beyond source domains |
| `KH_SCRAPER_*` | see file | robots, delay, concurrency, user agent, page cap |

### Security model

* **URL allowlist** — downloads only from registered/enabled source domains, the configured
  extras, and this backend. Redirects are re-validated against the same allowlist.
* **SSRF protection** — hosts resolving to private/loop-back/link-local ranges are rejected
  unless `KH_ALLOW_LOCAL_HOSTS=true`.
* **Path safety** — filenames sanitized (Windows-reserved names too); `..` traversal
  rejected; files always land inside the download directory.
* **Admin auth** — with `KH_ADMIN_TOKEN` set, scraper/settings/source/delete endpoints
  require `X-Admin-Token` (the Settings page stores it for your browser).
* **Input validation** — Pydantic schemas everywhere, strict size/limit bounds.
* **Bounded work** — request timeouts, connection limits, max file size, max concurrency,
  max retry delay.

---

## API overview

```text
GET    /api/games            list/filter/sort (genre, platform, source, developer,
                            release year, size range, q, page, sort)
GET    /api/games/{id}       details
GET    /api/search?q=        cross-field search
GET    /api/categories       genre/platform/source facets
POST   /api/downloads        {game_id} or {url, title, sha256?, size_bytes?}
GET    /api/downloads        full history (+ active count, max concurrency)
GET    /api/downloads/{id}   details incl. catalog entry
POST   /api/downloads/{id}/pause | resume | cancel | retry
POST   /api/downloads/retry-failed | pause-all | reorder
DELETE /api/downloads/{id}?remove_file=true
GET    /api/storage          disk usage + warnings
GET/PUT /api/settings        effective settings (PUT = admin)
POST   /api/scraper/start | cancel · GET /api/scraper/status | runs
GET/POST/PUT/DELETE /api/sources…
GET    /api/logs · /api/logs/{file}?lines=N
GET    /api/health
WS     /ws/downloads         snapshot on connect, then live progress events
```

WebSocket progress payload:

```json
{"type": "update", "data": {
  "download_id": "123", "status": "downloading",
  "downloaded_bytes": 7340032000, "total_bytes": 10000000000, "progress": 73.4,
  "speed_bytes_per_second": 52428800, "eta_seconds": 51
}}
```

---

## Tests

```bash
cd backend
.venv/bin/pip install -r requirements-dev.txt   # (Windows: .venv\Scripts\pip)
.venv/bin/python -m pytest                      # 70+ tests
```

Coverage highlights (all against an in-process mock HTTP server — no network):

* **Downloader** — normal + resumed downloads (asserts the actual `Range` header),
  interruption & crash-restart recovery, checksum success/failure/retry, pause/resume,
  cancel, HTTP 500/503/429 (with Retry-After), permanent 404, giving up after max
  attempts, read-timeout recovery, server without Range support, insufficient storage
  (pre-flight and mid-download), file-size limit, concurrency cap, `.part` lifecycle.
* **Scraper** — valid/malformed pages, missing download link, missing cover, pagination,
  duplicate upserts, network failure reporting, robots.txt enforcement, out-of-domain URLs.
* **API** — every endpoint, plus a **real end-to-end run**: live uvicorn process, demo
  download with pause/resume, on-disk checksum verification, and download survival across
  a client "refresh" (new HTTP client, same running backend).

---

## Project structure

```text
kiwi/
├── backend/
│   ├── app/
│   │   ├── main.py               FastAPI app, lifespan, WebSocket, static demo files
│   │   ├── config.py             env settings (KH_*)
│   │   ├── database.py           SQLAlchemy engine (SQLite/WAL)
│   │   ├── api/                  games, downloads, settings, storage, scraper, sources, logs
│   │   ├── models/               Game, Download, SourceConfig, ScrapeRun, AppSetting
│   │   ├── schemas/              Pydantic request models
│   │   ├── services/             security, storage, settings, allowlist, JSON export,
│   │   │                         logging, demo catalog
│   │   ├── downloader/           manager (queue/scheduler/recovery/events),
│   │   │                         worker (state machine), retry, resume, verifier
│   │   └── scraper/              manager (robots/rate limits), parser, sources/
│   ├── tests/                    pytest suite + mock range-server
│   ├── requirements.txt · requirements-dev.txt · .env.example · Dockerfile
├── frontend/                     React 18 + TS + Vite + Tailwind (pages, components,
│                                 hooks incl. WebSocket DownloadsProvider, services)
├── data/                         games.json · downloads.json · sources.json · demo-files/
├── downloads/                    completed, verified files
├── logs/                         application · downloader · scraper · errors (JSON lines)
├── scripts/                      install.ps1 · start.ps1 · stop.ps1
├── start.bat                     double-click launcher
├── docker-compose.yml
└── README.md
```

## Troubleshooting

* **“Server does not support HTTP Range requests”** — that server genuinely can't resume;
  KiwiHub restarts such downloads from zero after any interruption and says so in the
  download row. Nothing is corrupted — the `.part` file is simply discarded.
* **Download refuses to start (storage)** — the drive lacks space for the expected size +
  512 MB margin. Free space or change the download directory in Settings.
* **Port already in use** — stop previous instances (`.\scripts\stop.ps1`) or change
  `KH_BACKEND_PORT` / the frontend port in `scripts\start.ps1`.
* **401 on scraper/settings** — `KH_ADMIN_TOKEN` is set; paste the token in Settings →
  “Admin token”.
* **Where are my files?** — Settings/Storage shows the directory (default `downloads/`);
  the download's detail page shows the exact final path.
* **Reset everything** — stop the app, delete `data/kiwihub.db*` (catalog + history) and/or
  `data/demo-files/`.

---

*Use KiwiHub only with content you own, are licensed to redistribute, or that is legally
redistributable. Respect the terms of every source you connect.*
