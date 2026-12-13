import os

from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

from . import models  # noqa: F401  (registers tables)

engine = create_engine(
    f"sqlite:///{os.getenv('MEDIA_DB', 'media.db')}",
    connect_args={"check_same_thread": False},
)


def ensure_columns(eng):
    """Add columns introduced after the first release to existing databases."""
    with eng.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(media)"))}
        if cols and "duration" not in cols:
            conn.execute(text("ALTER TABLE media ADD COLUMN duration FLOAT"))


def init_db():
    SQLModel.metadata.create_all(engine)
    ensure_columns(engine)


def get_session():
    with Session(engine) as session:
        yield session
