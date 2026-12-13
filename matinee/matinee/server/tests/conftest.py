import os
import subprocess
import tempfile
from pathlib import Path

# Isolated state for every test run; must be set before the app is imported.
ROOT = Path(tempfile.mkdtemp(prefix="mediatest-"))
os.environ["MEDIA_DB"] = str(ROOT / "test.db")
os.environ["MEDIA_CACHE"] = str(ROOT / "cache")
LIB = ROOT / "library"
LIB.mkdir()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def _make_clips():
    from app.hls import FFMPEG

    def run(*args):
        subprocess.run([FFMPEG, "-v", "error", "-y", *args], check=True)

    src = ["-f", "lavfi", "-i", "testsrc=duration=14:size=320x240:rate=25",
           "-f", "lavfi", "-i", "sine=duration=14"]
    # 8-bit H.264 + AAC: should be remuxed without re-encoding
    run(*src, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "25",
        "-c:a", "aac", "-shortest", str(LIB / "Big.Buck.2008.mp4"))
    # MPEG-4 part 2 in MKV: must be transcoded
    run(*src, "-c:v", "mpeg4", "-c:a", "aac", "-shortest",
        str(LIB / "Old.Movie.1999.mkv"))


@pytest.fixture(scope="session")
def client():
    from app.main import app

    _make_clips()
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def media(client):
    lib = client.post("/libraries", json={"name": "Movies", "path": str(LIB), "kind": "movie"}).json()
    assert client.post(f"/libraries/{lib['id']}/scan").json()["added"] == 2
    items = {m["title"]: m for m in client.get("/media").json()}
    return items
