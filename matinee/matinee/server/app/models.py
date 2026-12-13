from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class Library(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    path: str
    kind: str = "movie"  # "movie" or "show"


class Media(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    library_id: int = Field(foreign_key="library.id", index=True)
    path: str = Field(unique=True)
    title: str = Field(index=True)
    year: Optional[int] = None
    season: Optional[int] = None
    episode: Optional[int] = None
    overview: Optional[str] = None
    poster_url: Optional[str] = None
    duration: Optional[float] = None  # seconds


class Progress(SQLModel, table=True):
    media_id: int = Field(foreign_key="media.id", primary_key=True)
    position: float = 0
    duration: float = 0
    watched: bool = False
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
