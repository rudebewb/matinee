import math
import time

from app import hls
from .conftest import LIB


def test_scan_is_idempotent_and_reads_durations(client, media):
    assert set(media) == {"Big Buck", "Old Movie"}
    assert media["Big Buck"]["year"] == 2008
    for m in media.values():
        assert abs(m["duration"] - 14) < 1
    again = client.post(f"/libraries/{media['Big Buck']['library_id']}/scan").json()
    assert again == {"added": 0, "updated": 0}


def test_probe_detects_codec_path():
    duration, copy = hls.probe(LIB / "Big.Buck.2008.mp4")
    assert abs(duration - 14) < 1 and copy is True
    duration, copy = hls.probe(LIB / "Old.Movie.1999.mkv")
    assert abs(duration - 14) < 1 and copy is False


def test_direct_stream_supports_ranges(client, media):
    r = client.get(f"/media/{media['Big Buck']['id']}/stream", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100


def _check_hls(client, media_id):
    r = client.get(f"/media/{media_id}/hls/index.m3u8")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.apple.mpegurl")
    assert r.text.startswith("#EXTM3U") and "seg_00000.ts" in r.text
    seg = client.get(f"/media/{media_id}/hls/seg_00000.ts")
    assert seg.status_code == 200 and seg.headers["content-type"] == "video/mp2t"
    assert seg.content[0] == 0x47  # MPEG-TS sync byte
    # wait for packaging to finish, then check the full playlist
    deadline = time.time() + 60
    while time.time() < deadline:
        text = client.get(f"/media/{media_id}/hls/index.m3u8").text
        if "#EXT-X-ENDLIST" in text:
            break
        time.sleep(0.3)
    else:
        raise AssertionError("packaging never finished")
    segments = [l for l in text.splitlines() if l.endswith(".ts")]
    assert len(segments) >= math.floor(14 / 6)
    total = sum(float(l.split(":")[1].rstrip(",")) for l in text.splitlines() if l.startswith("#EXTINF"))
    assert abs(total - 14) < 1.5
    for name in segments:
        assert client.get(f"/media/{media_id}/hls/{name}").status_code == 200
    return text


def test_hls_copy_path(client, media):
    _check_hls(client, media["Big Buck"]["id"])


def test_hls_transcode_path(client, media):
    _check_hls(client, media["Old Movie"]["id"])


def test_hls_cache_is_reused(client, media):
    mid = media["Big Buck"]["id"]
    playlist = hls.cache_dir(mid) / "index.m3u8"
    before = playlist.stat().st_mtime_ns
    assert client.get(f"/media/{mid}/hls/index.m3u8").status_code == 200
    assert playlist.stat().st_mtime_ns == before


def test_hls_rejects_bad_names_and_missing_media(client, media):
    mid = media["Big Buck"]["id"]
    for bad in ["evil.txt", "index.m3u8.tmp", "seg_1.ts", "ffmpeg.log", "seg_99999.ts"]:
        assert client.get(f"/media/{mid}/hls/{bad}").status_code == 404
    assert client.get("/media/9999/hls/index.m3u8").status_code == 404
    assert client.get("/media/9999/stream").status_code == 404


def test_migration_adds_duration_column(tmp_path):
    from sqlalchemy import create_engine, text
    from app.db import ensure_columns

    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE media (id INTEGER PRIMARY KEY, title TEXT)"))
    ensure_columns(eng)
    ensure_columns(eng)  # safe to run twice
    with eng.begin() as c:
        cols = {r[1] for r in c.execute(text("PRAGMA table_info(media)"))}
    assert "duration" in cols


def test_hls_output_codecs(client, media):
    import json
    import subprocess

    for title in ("Big Buck", "Old Movie"):
        mid = media[title]["id"]
        client.get(f"/media/{mid}/hls/index.m3u8")
        seg = hls.cache_dir(mid) / "seg_00000.ts"
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,pix_fmt",
             "-of", "json", str(seg)], capture_output=True, text=True, check=True)
        codecs = {s["codec_name"] for s in json.loads(out.stdout)["streams"]}
        assert codecs == {"h264", "aac"}, (title, codecs)
