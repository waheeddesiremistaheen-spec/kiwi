"""Catalog endpoints: list/filter/sort games, details, search, categories."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Game
from app.services import json_export

router = APIRouter(prefix="/api", tags=["games"])

_SORTS = {
    "title": Game.title.asc(),
    "newest": Game.created_at.desc(),
    "updated": Game.updated_at.desc(),
    "popularity": Game.popularity.desc(),
    "size": Game.size_bytes.desc(),
    "release_date": Game.release_date.desc(),
}


def _apply_filters(q, *, genre, platform, source, developer, year, size_min, size_max, search):
    if genre:
        q = q.where(Game.genres.contains(f'"{genre}"'))
    if platform:
        q = q.where(Game.platforms.contains(f'"{platform}"'))
    if source:
        q = q.where(Game.source == source)
    if developer:
        q = q.where(Game.developer.ilike(f"%{developer}%"))
    if year:
        q = q.where(Game.release_date.like(f"{year}%"))
    if size_min is not None:
        q = q.where(Game.size_bytes >= size_min)
    if size_max is not None:
        q = q.where(Game.size_bytes <= size_max)
    if search:
        like = f"%{search}%"
        q = q.where(
            Game.title.ilike(like)
            | Game.developer.ilike(like)
            | Game.publisher.ilike(like)
            | Game.genres.ilike(like)
            | Game.platforms.ilike(like)
            | Game.tags.ilike(like)
        )
    return q


@router.get("/games")
def list_games(
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    sort: str = Query("popularity", pattern="^(title|newest|updated|popularity|size|release_date)$"),
    genre: str | None = None,
    platform: str | None = None,
    source: str | None = None,
    developer: str | None = None,
    year: int | None = Query(None, ge=1980, le=2100),
    size_min: int | None = Query(None, ge=0),
    size_max: int | None = Query(None, ge=0),
    q: str | None = None,
):
    base = _apply_filters(select(Game), genre=genre, platform=platform, source=source,
                          developer=developer, year=year, size_min=size_min, size_max=size_max,
                          search=q)
    total = len(db.execute(_apply_filters(select(Game.id), genre=genre, platform=platform,
                                          source=source, developer=developer, year=year,
                                          size_min=size_min, size_max=size_max, search=q)
                           ).scalars().all())
    rows = db.execute(
        base.order_by(_SORTS[sort]).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return {"total": total, "page": page, "page_size": page_size, "games": [g.as_dict() for g in rows]}


@router.get("/games/{game_id}")
def get_game(game_id: str, db: Session = Depends(get_db)):
    game = db.get(Game, game_id)
    if game is None:
        raise HTTPException(404, "Game not found")
    return game.as_dict()


@router.get("/search")
def search(
    q: str = Query(..., min_length=1),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    like = f"%{q}%"
    rows = db.execute(
        select(Game)
        .where(
            Game.title.ilike(like)
            | Game.developer.ilike(like)
            | Game.publisher.ilike(like)
            | Game.genres.ilike(like)
            | Game.platforms.ilike(like)
            | Game.tags.ilike(like)
        )
        .order_by(Game.popularity.desc())
        .limit(limit)
    ).scalars().all()
    return {"query": q, "results": [g.as_dict() for g in rows]}


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    games = db.execute(select(Game)).scalars().all()
    genres: dict[str, int] = {}
    platforms: dict[str, int] = {}
    sources: dict[str, int] = {}
    for g in games:
        for x in g.genres or []:
            genres[x] = genres.get(x, 0) + 1
        for x in g.platforms or []:
            platforms[x] = platforms.get(x, 0) + 1
        sources[g.source] = sources.get(g.source, 0) + 1
    return {
        "genres": sorted(genres.items(), key=lambda kv: -kv[1]),
        "platforms": sorted(platforms.items(), key=lambda kv: -kv[1]),
        "sources": sorted(sources.items(), key=lambda kv: -kv[1]),
        "total_games": len(games),
    }


@router.post("/games/export")
def export_games_json(db: Session = Depends(get_db)):
    rows = db.execute(select(Game)).scalars().all()
    json_export.export_games([g.as_dict() for g in rows])
    return {"exported": len(rows), "path": str(json_export.settings.games_json_path)}
