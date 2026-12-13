import os
from pathlib import Path

import httpx
from guessit import guessit
from sqlmodel import Session, select

from .hls import probe
from .models import Library, Media

VIDEO_EXT = {".mkv", ".mp4", ".avi", ".mov", ".m4v", ".webm"}
TMDB_KEY = os.getenv("TMDB_API_KEY")  # optional; free at themoviedb.org


def _first(value):
    return value[0] if isinstance(value, list) else value


def fetch_metadata(title: str, year, kind: str) -> dict:
    if not TMDB_KEY:
        return {}
    endpoint = "search/movie" if kind == "movie" else "search/tv"
    params = {"api_key": TMDB_KEY, "query": title}
    if year and kind == "movie":
        params["year"] = year
    try:
        r = httpx.get(f"https://api.themoviedb.org/3/{endpoint}", params=params, timeout=10)
        r.raise_for_status()
        results = r.json().get("results") or []
    except httpx.HTTPError:
        return {}
    if not results:
        return {}
    top = results[0]
    poster = top.get("poster_path")
    return {
        "overview": top.get("overview"),
        "poster_url": f"https://image.tmdb.org/t/p/w500{poster}" if poster else None,
    }


def scan_library(session: Session, library: Library) -> tuple[int, int]:
    """Add new files and fill in missing durations. Returns (added, updated)."""
    known = set(session.exec(select(Media.path).where(Media.library_id == library.id)))
    added = 0
    for p in sorted(Path(library.path).rglob("*")):
        if p.suffix.lower() not in VIDEO_EXT or str(p) in known:
            continue
        info = guessit(p.name)
        title = info.get("title", p.stem)
        year = _first(info.get("year"))
        meta = fetch_metadata(title, year, library.kind)
        session.add(
            Media(
                library_id=library.id,
                path=str(p),
                title=title,
                year=year,
                season=_first(info.get("season")),
                episode=_first(info.get("episode")),
                duration=probe(p)[0],
                **meta,
            )
        )
        added += 1
    updated = 0
    missing = session.exec(
        select(Media).where(Media.library_id == library.id, Media.duration.is_(None))
    ).all()
    for m in missing:
        if Path(m.path).is_file():
            duration = probe(m.path)[0]
            if duration:
                m.duration = duration
                session.add(m)
                updated += 1
    session.commit()
    return added, updated
