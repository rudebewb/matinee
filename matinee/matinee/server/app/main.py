from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from . import hls
from .db import get_session, init_db
from .models import Library, Media, Progress
from .scanner import scan_library


WATCHED_RATIO = 0.95  # finished once this much has been played
MIN_RESUME_SECONDS = 5  # ignore accidental starts


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Matinee", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


# ---------- libraries ----------

@app.post("/libraries")
def create_library(library: Library, session: Session = Depends(get_session)):
    if not Path(library.path).is_dir():
        raise HTTPException(400, "Path is not a directory")
    library.id = None
    session.add(library)
    session.commit()
    session.refresh(library)
    return library


@app.get("/libraries")
def list_libraries(session: Session = Depends(get_session)):
    return session.exec(select(Library)).all()


@app.post("/libraries/{library_id}/scan")
def scan(library_id: int, session: Session = Depends(get_session)):
    library = session.get(Library, library_id)
    if not library:
        raise HTTPException(404, "Library not found")
    added, updated = scan_library(session, library)
    return {"added": added, "updated": updated}


# ---------- media ----------

@app.get("/media")
def list_media(
    q: str | None = None,
    library_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
    session: Session = Depends(get_session),
):
    stmt = select(Media).order_by(Media.title)
    if q:
        stmt = stmt.where(Media.title.ilike(f"%{q}%"))
    if library_id:
        stmt = stmt.where(Media.library_id == library_id)
    return session.exec(stmt.offset(offset).limit(min(limit, 200))).all()


@app.get("/media/{media_id}")
def get_media(media_id: int, session: Session = Depends(get_session)):
    media = session.get(Media, media_id)
    if not media:
        raise HTTPException(404, "Not found")
    return media


def _playable(media_id: int, session: Session) -> Media:
    media = session.get(Media, media_id)
    if not media or not Path(media.path).is_file():
        raise HTTPException(404, "File not found")
    return media


@app.get("/media/{media_id}/stream")
def stream(media_id: int, session: Session = Depends(get_session)):
    """Direct play of the original file (supports HTTP range requests)."""
    return FileResponse(_playable(media_id, session).path)


@app.get("/media/{media_id}/hls/index.m3u8")
def hls_playlist(media_id: int, session: Session = Depends(get_session)):
    """HLS playlist; starts packaging on first request."""
    media = _playable(media_id, session)
    out = hls.ensure_started(media.id, media.path)
    if not hls.wait_ready(media.id, out):
        raise HTTPException(500, "Could not prepare this video for streaming")
    return FileResponse(
        out / "index.m3u8",
        media_type="application/vnd.apple.mpegurl",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/media/{media_id}/hls/{name}")
def hls_segment(media_id: int, name: str):
    if not hls.SEGMENT_RE.match(name):
        raise HTTPException(404, "Not found")
    segment = hls.cache_dir(media_id) / name
    if not segment.is_file():
        raise HTTPException(404, "Segment not ready")
    return FileResponse(segment, media_type="video/mp2t")


# ---------- watch progress ----------

class ProgressIn(BaseModel):
    position: float = Field(ge=0)
    duration: float | None = Field(default=None, gt=0)


@app.put("/media/{media_id}/progress")
def set_progress(
    media_id: int, body: ProgressIn, session: Session = Depends(get_session)
):
    media = session.get(Media, media_id)
    if not media:
        raise HTTPException(404, "Not found")
    # The server's own duration wins: a client may only know a partial one
    # while a video is still being packaged.
    duration = media.duration or body.duration
    if not duration:
        raise HTTPException(400, "Duration unknown; include it in the request")
    progress = session.get(Progress, media_id) or Progress(media_id=media_id)
    progress.position = min(body.position, duration)
    progress.duration = duration
    progress.watched = progress.position / duration >= WATCHED_RATIO
    progress.updated_at = datetime.now(timezone.utc)
    session.add(progress)
    session.commit()
    session.refresh(progress)
    return progress


@app.get("/media/{media_id}/progress")
def get_progress(media_id: int, session: Session = Depends(get_session)):
    media = session.get(Media, media_id)
    if not media:
        raise HTTPException(404, "Not found")
    progress = session.get(Progress, media_id)
    if progress:
        return progress
    return {
        "media_id": media_id,
        "position": 0,
        "duration": media.duration or 0,
        "watched": False,
        "updated_at": None,
    }


@app.get("/continue-watching")
def continue_watching(limit: int = 20, session: Session = Depends(get_session)):
    rows = session.exec(
        select(Media, Progress)
        .join(Progress, Progress.media_id == Media.id)
        .where(Progress.watched == False, Progress.position >= MIN_RESUME_SECONDS)  # noqa: E712
        .order_by(Progress.updated_at.desc())
        .limit(min(limit, 100))
    ).all()
    return [
        {**m.model_dump(), "position": p.position, "duration": p.duration}
        for m, p in rows
    ]


# ---------- web app (must stay last: it is mounted at "/") ----------

app.mount(
    "/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="web"
)
