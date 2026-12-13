"""On-demand HLS packaging with ffmpeg.

8-bit H.264 video is copied (fast remux); anything else is transcoded to H.264.
Audio is always AAC stereo. Output is cached in MEDIA_CACHE and reused.
"""
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

CACHE = Path(os.getenv("MEDIA_CACHE", "cache/hls"))
FFMPEG = os.getenv("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
SEGMENT_SECONDS = 6
SEGMENT_RE = re.compile(r"^seg_\d{5}\.ts$")

# On Windows, keep ffmpeg from opening its own console window.
_NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}

_jobs: dict[int, subprocess.Popen] = {}
_lock = threading.Lock()


def probe(path) -> tuple[float | None, bool]:
    """Return (duration in seconds or None, video is 8-bit H.264)."""
    try:
        r = subprocess.run(
            [FFMPEG, "-hide_banner", "-i", str(path)],
            capture_output=True, text=True, timeout=30, **_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, False
    text = r.stderr
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    duration = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None
    h264 = bool(re.search(r"Video: h264[^\n]*, yuv420p(?!\w)", text))
    return duration, h264


def cache_dir(media_id: int) -> Path:
    return CACHE / str(media_id)


def is_complete(playlist: Path) -> bool:
    try:
        return "#EXT-X-ENDLIST" in playlist.read_text()
    except OSError:
        return False


def _command(src, out: Path, copy_video: bool) -> list[str]:
    if copy_video:
        video = ["-c:v", "copy"]
    else:
        video = [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT_SECONDS})",
        ]
    return [
        FFMPEG, "-v", "error", "-y", "-i", str(src),
        "-map", "0:v:0", "-map", "0:a:0?", *video,
        "-c:a", "aac", "-ac", "2", "-b:a", "160k",
        "-f", "hls", "-hls_time", str(SEGMENT_SECONDS),
        "-hls_playlist_type", "event",
        "-hls_flags", "independent_segments",
        "-hls_segment_filename", str(out / "seg_%05d.ts"),
        str(out / "index.m3u8"),
    ]


def ensure_started(media_id: int, src) -> Path:
    """Start packaging if it is not running or finished. Returns the output dir."""
    out = cache_dir(media_id)
    playlist = out / "index.m3u8"
    with _lock:
        job = _jobs.get(media_id)
        if (job is not None and job.poll() is None) or is_complete(playlist):
            return out
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        _, copy_video = probe(src)
        with open(out / "ffmpeg.log", "wb") as log:
            _jobs[media_id] = subprocess.Popen(
                _command(src, out, copy_video),
                stdout=subprocess.DEVNULL, stderr=log, **_NO_WINDOW,
            )
    return out


def wait_ready(media_id: int, out: Path, timeout: float = 60) -> bool:
    """Wait until the playlist lists at least two segments (or is finished)."""
    playlist = out / "index.m3u8"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            text = playlist.read_text()
        except OSError:
            text = ""
        if text.count("#EXTINF") >= 2 or "#EXT-X-ENDLIST" in text:
            return True
        job = _jobs.get(media_id)
        if job is not None and job.poll() not in (None, 0):
            return False  # ffmpeg failed
        time.sleep(0.2)
    return False
