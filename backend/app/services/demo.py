"""Built-in demo catalog.

Generates a handful of small, locally-created sample files (with known
checksums) served by this backend at ``/demo-files/``, plus matching catalog
entries.  This makes the whole pipeline — catalog → download → pause/resume →
checksum verification — testable offline with content we generated ourselves
(no third-party rights involved).
"""
from __future__ import annotations

import hashlib
import random
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Game, SourceConfig
from app.services import json_export
from app.services.logger import get_logger

log = get_logger("application")

DEMO_SOURCE_ID = "demo-local"

# Fictional titles — artwork/colors are generated locally as SVG.
DEMO_GAMES: list[dict] = [
    {
        "id": "starlight-runner",
        "title": "Starlight Runner",
        "description": "A hyper-speed arcade racer across procedurally generated nebulae. "
                       "Dodge asteroids, chain boost gates and chase the constellation record.",
        "developer": "Kiwi Foundry",
        "publisher": "Kiwi Foundry",
        "release_date": "2026-01-15",
        "genres": ["Racing", "Arcade"],
        "platforms": ["Windows"],
        "tags": ["arcade", "space", "singleplayer"],
        "version": "1.4.2",
        "size_mb": 8,
        "emoji": "🚀",
        "colors": ("#6d28d9", "#4f46e5"),
        "popularity": 98,
    },
    {
        "id": "pixel-dungeon-deluxe",
        "title": "Pixel Dungeon Deluxe",
        "description": "Turn-based roguelike dungeon crawler with hand-pixelled monsters, "
                       "sticky-fingered goblins and a fiendish final boss.",
        "developer": "Basement Owl Studio",
        "publisher": "Basement Owl Studio",
        "release_date": "2025-11-02",
        "genres": ["RPG", "Roguelike"],
        "platforms": ["Windows", "Linux"],
        "tags": ["roguelike", "pixel-art", "turn-based"],
        "version": "2.1.0",
        "size_mb": 15,
        "emoji": "🗡️",
        "colors": ("#0f766e", "#155e75"),
        "popularity": 91,
    },
    {
        "id": "neon-serpent",
        "title": "Neon Serpent",
        "description": "The classic snake, rebuilt with synthwave palettes, speed ramps "
                       "and a leaderboard that only remembers your best run.",
        "developer": "Two Vectors",
        "publisher": "Kiwi Foundry",
        "release_date": "2026-03-08",
        "genres": ["Arcade"],
        "platforms": ["Windows"],
        "tags": ["retro", "arcade", "score-attack"],
        "version": "1.0.9",
        "size_mb": 3,
        "emoji": "🐍",
        "colors": ("#be185d", "#7c3aed"),
        "popularity": 84,
    },
    {
        "id": "orbital-tactics",
        "title": "Orbital Tactics",
        "description": "Pause-anytime grand strategy across a hand-crafted solar system. "
                       "Manage fleets, trade routes and planetary defences.",
        "developer": "Gravity Well Games",
        "publisher": "Gravity Well Games",
        "release_date": "2025-08-19",
        "genres": ["Strategy", "Simulation"],
        "platforms": ["Windows"],
        "tags": ["strategy", "sci-fi", "management"],
        "version": "3.0.1",
        "size_mb": 24,
        "emoji": "🛰️",
        "colors": ("#1d4ed8", "#0891b2"),
        "popularity": 88,
    },
    {
        "id": "cave-blaster",
        "title": "Cave Blaster",
        "description": "A tight platformer-shooter about digging too deep, lighting "
                       "too few torches and blasting everything that glows.",
        "developer": "Basement Owl Studio",
        "publisher": "Kiwi Foundry",
        "release_date": "2026-05-30",
        "genres": ["Action", "Platformer", "Indie"],
        "platforms": ["Windows"],
        "tags": ["platformer", "action", "mining"],
        "version": "0.9.7",
        "size_mb": 6,
        "emoji": "💥",
        "colors": ("#b45309", "#dc2626"),
        "popularity": 76,
    },
    {
        "id": "isometric-farmer",
        "title": "Isometric Farmer",
        "description": "Cosy isometric farming sim with crop rotation, seasons and "
                       "an alarming number of chickens.",
        "developer": "Two Vectors",
        "publisher": "Two Vectors",
        "release_date": "2026-07-04",
        "genres": ["Simulation", "Casual", "Indie"],
        "platforms": ["Windows"],
        "tags": ["cosy", "farming", "building"],
        "version": "1.2.3",
        "size_mb": 12,
        "emoji": "🌻",
        "colors": ("#15803d", "#a16207"),
        "popularity": 82,
    },
]

_SVG = """<svg xmlns='http://www.w3.org/2000/svg' width='460' height='215' viewBox='0 0 460 215'>
  <defs>
    <linearGradient id='g' x1='0' y1='0' x2='1' y2='1'>
      <stop offset='0%' stop-color='{c1}'/>
      <stop offset='100%' stop-color='{c2}'/>
    </linearGradient>
  </defs>
  <rect width='460' height='215' fill='url(#g)'/>
  <circle cx='{cx}' cy='30' r='110' fill='rgba(255,255,255,0.06)'/>
  <circle cx='420' cy='190' r='140' fill='rgba(0,0,0,0.12)'/>
  <text x='50%' y='52%' font-size='72' text-anchor='middle' dominant-baseline='middle'>{emoji}</text>
  <text x='50%' y='86%' font-family='Segoe UI, Arial, sans-serif' font-size='26' font-weight='700'
        fill='rgba(255,255,255,0.92)' text-anchor='middle'>{title}</text>
</svg>"""


def demo_dir() -> Path:
    return Path(settings.data_dir) / "demo-files"


def ensure_demo_files() -> dict[str, dict]:
    """Create demo zip-like payloads + SVG covers once; return manifest."""
    out: dict[str, dict] = {}
    root = demo_dir()
    covers = root / "covers"
    covers.mkdir(parents=True, exist_ok=True)

    for game in DEMO_GAMES:
        path = root / f"{game['id']}.zip"
        if not path.exists():
            rng = random.Random(game["id"])  # deterministic per title
            digest = hashlib.sha256()
            with path.open("wb") as f:
                written = 0
                target = game["size_mb"] * 1024 * 1024
                while written < target:
                    block = rng.randbytes(min(1024 * 512, target - written))
                    digest.update(block)
                    f.write(block)
                    written += len(block)
        else:
            digest = hashlib.sha256()
            with path.open("rb") as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    digest.update(block)

        svg = covers / f"{game['id']}.svg"
        if not svg.exists():
            svg.write_text(
                _SVG.format(
                    c1=game["colors"][0], c2=game["colors"][1],
                    emoji=game["emoji"], title=game["title"], cx=60 + (hash(game["id"]) % 320),
                ),
                encoding="utf-8",
            )

        out[game["id"]] = {
            "path": path,
            "sha256": digest.hexdigest(),
            "size_bytes": path.stat().st_size,
        }
    return out


def demo_items() -> list[dict]:
    """Catalog items in scraper item format."""
    manifest = ensure_demo_files()
    items = []
    for game in DEMO_GAMES:
        info = manifest[game["id"]]
        items.append({
            "id": game["id"],
            "title": game["title"],
            "description": game["description"],
            "developer": game["developer"],
            "publisher": game["publisher"],
            "release_date": game["release_date"],
            "genres": game["genres"],
            "platforms": game["platforms"],
            "tags": game["tags"],
            "cover_image": f"/demo-files/covers/{game['id']}.svg",
            "size_bytes": info["size_bytes"],
            "version": game["version"],
            "download_url": f"/demo-files/{game['id']}.zip",
            "filename": f"{game['id']}-{game['version']}.zip",
            "sha256": info["sha256"],
            "source": DEMO_SOURCE_ID,
            "license": "authorized",
            "popularity": game["popularity"],
        })
    return items


def register_demo_source(db: Session) -> None:
    if db.get(SourceConfig, DEMO_SOURCE_ID) is None:
        db.add(SourceConfig(
            id=DEMO_SOURCE_ID,
            name="Demo catalog (local files)",
            kind="local",
            base_url="local://demo",
            allowed_domains=["127.0.0.1", "localhost"],
            license_status="authorized",
            notes="Built-in sample content generated locally by KiwiHub. "
                  "Use it to try downloads, pause/resume and checksum verification.",
        ))
        db.commit()
        log.info("registered demo source")


def seed_demo_games(db: Session) -> tuple[int, int]:
    """Upsert demo catalog entries (called on first run)."""
    register_demo_source(db)
    manifest = ensure_demo_files()
    new = updated = 0
    for item in demo_items():
        info = manifest[item["id"]]
        row = db.get(Game, f"{DEMO_SOURCE_ID}:{item['id']}")
        payload = dict(
            title=item["title"],
            description=item["description"],
            developer=item["developer"],
            publisher=item["publisher"],
            release_date=item["release_date"],
            genres=item["genres"],
            platforms=item["platforms"],
            tags=item["tags"],
            cover_image=item["cover_image"],
            size_bytes=info["size_bytes"],
            version=item["version"],
            download_url=item["download_url"],
            filename=item["filename"],
            sha256=info["sha256"],
            source=DEMO_SOURCE_ID,
            license=item["license"],
            popularity=item["popularity"],
        )
        if row is None:
            db.add(Game(id=f"{DEMO_SOURCE_ID}:{item['id']}", **payload))
            new += 1
        else:
            for key, value in payload.items():
                setattr(row, key, value)
            updated += 1
    db.commit()
    _export_games(db)
    if new:
        log.info("seeded %d demo games", new)
    return new, updated


def _export_games(db: Session) -> None:
    from sqlalchemy import select

    rows = db.execute(select(Game)).scalars().all()
    json_export.export_games([r.as_dict() for r in rows])
