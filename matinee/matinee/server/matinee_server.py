"""Matinee: entry point for the packaged app (also works from source).

    Matinee.exe               start the server and open the web app
    Matinee.exe --no-browser  start without opening the browser (used at sign-in)
    Matinee.exe --selftest    check that everything works, then exit
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

DEFAULT_PORT = 8000


def bundle_dir() -> Path:
    """Where bundled files live (PyInstaller's folder when packaged)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    folder = base / "Matinee"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def load_config(data: Path) -> dict:
    defaults = {"port": DEFAULT_PORT, "tmdb_api_key": ""}
    path = data / "config.json"
    if not path.exists():
        path.write_text(json.dumps(defaults, indent=2), encoding="utf-8")
        return defaults
    try:
        return {**defaults, **json.loads(path.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        print(f"Could not read {path}; using default settings.")
        return defaults


def configure(data: Path, config: dict) -> None:
    """Point the server at the right folders. Must run before importing the app."""
    os.environ.setdefault("MEDIA_DB", (data / "media.db").as_posix())
    os.environ.setdefault("MEDIA_CACHE", (data / "cache" / "hls").as_posix())
    bundled = bundle_dir() / "ffmpeg" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if bundled.is_file():
        os.environ.setdefault("FFMPEG", str(bundled))
    if config.get("tmdb_api_key"):
        os.environ.setdefault("TMDB_API_KEY", str(config["tmdb_api_key"]))


def lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent
            return s.getsockname()[0]
    except OSError:
        return None


def port_is_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def pick_port(preferred: int) -> int:
    for port in range(preferred, preferred + 20):
        if port_is_free(port):
            return port
    raise RuntimeError(f"No free port found between {preferred} and {preferred + 19}.")


def make_server(port: int):
    import uvicorn
    from app.main import app

    return uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="warning", log_config=None))


def open_when_ready(server, port: int) -> None:
    deadline = time.time() + 30
    while not server.started and time.time() < deadline:
        time.sleep(0.2)
    if server.started:
        webbrowser.open(f"http://localhost:{port}")


def pause() -> None:
    if sys.stdin is not None and sys.stdin.isatty():
        try:
            input("\nPress Enter to close this window...")
        except EOFError:
            pass


def selftest() -> int:
    """Start the real server on a spare port and exercise it end to end."""
    import urllib.error
    import urllib.request

    tmp = Path(tempfile.mkdtemp(prefix="matinee-selftest-"))
    os.environ["MEDIA_DB"] = (tmp / "test.db").as_posix()
    os.environ["MEDIA_CACHE"] = (tmp / "cache").as_posix()
    configure(tmp, {})
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> bool:
        print(("PASS  " if ok else "FAIL  ") + name + (f"  ({detail})" if detail and not ok else ""))
        if not ok:
            failures.append(name)
        return ok

    from app.hls import FFMPEG
    from guessit import guessit

    r = subprocess.run([FFMPEG, "-version"], capture_output=True, text=True, timeout=30)
    check("ffmpeg runs", r.returncode == 0, FFMPEG)
    check("filename parsing", guessit("The.Matrix.1999.1080p.mkv").get("title") == "The Matrix")

    library = tmp / "movies"
    library.mkdir()
    clip = library / "Self.Test.2020.mp4"
    r = subprocess.run(
        [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=160x120:rate=10",
         "-pix_fmt", "yuv420p", "-c:v", "libx264", str(clip)], capture_output=True, text=True, timeout=60)
    if not check("test video created", r.returncode == 0 and clip.exists(), r.stderr[-200:]):
        return 1

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = make_server(port)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started and time.time() < deadline:
        time.sleep(0.1)
    if not check("server starts", server.started):
        return 1

    def call(method, path, body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        h = dict(headers or {})
        if data:
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    try:
        status, body = call("GET", "/")
        check("web app is served", status == 200 and b"Matinee" in body)
        status, body = call("GET", "/hls.min.js")
        check("bundled player script is served", status == 200 and len(body) > 100_000)
        status, body = call("POST", "/libraries", {"name": "Movies", "path": str(library), "kind": "movie"})
        lib_id = json.loads(body)["id"] if status == 200 else None
        check("library created", lib_id is not None)
        status, body = call("POST", f"/libraries/{lib_id}/scan")
        check("scan finds the video", status == 200 and json.loads(body)["added"] == 1, body.decode()[:100])
        status, body = call("GET", "/media?q=self")
        items = json.loads(body) if status == 200 else []
        ok = len(items) == 1 and items[0]["title"] == "Self Test" and items[0]["year"] == 2020 \
            and abs((items[0]["duration"] or 0) - 3) < 1
        check("title, year and duration read", ok, body.decode()[:200])
        media_id = items[0]["id"] if items else 0
        status, body = call("GET", f"/media/{media_id}/hls/index.m3u8")
        check("HLS playlist", status == 200 and body.startswith(b"#EXTM3U"), body[:80].decode(errors="replace"))
        status, body = call("GET", f"/media/{media_id}/hls/seg_00000.ts")
        check("HLS segment", status == 200 and body[:1] == b"\x47")
        status, body = call("GET", f"/media/{media_id}/stream", headers={"Range": "bytes=0-99"})
        check("direct stream with seeking", status == 206 and len(body) == 100)
        status, body = call("PUT", f"/media/{media_id}/progress", {"position": 2})
        check("progress saved", status == 200 and json.loads(body)["position"] == 2)
    except Exception as e:  # report instead of crashing the check
        check("self-test ran without errors", False, repr(e))
    finally:
        server.should_exit = True
        thread.join(timeout=10)

    print("SELFTEST OK" if not failures else f"SELFTEST FAILED: {', '.join(failures)}")
    return 0 if not failures else 1


def main() -> None:
    data = data_dir()
    for stream in (sys.stdout, sys.stderr):  # show messages immediately, even when redirected
        try:
            stream.reconfigure(line_buffering=True)
        except (AttributeError, ValueError):
            pass
    if sys.stdout is None or sys.stderr is None:  # windowed builds have no console
        sys.stdout = sys.stderr = open(data / "matinee.log", "a", encoding="utf-8", buffering=1)
    if "--selftest" in sys.argv:
        sys.exit(selftest())

    config = load_config(data)
    configure(data, config)
    preferred = int(config["port"])
    port = pick_port(preferred)
    server = make_server(port)

    print("Matinee is running.\n")
    print(f"  On this computer:  http://localhost:{port}")
    ip = lan_ip()
    if ip:
        print(f"  On your phone:     http://{ip}:{port}")
    if port != preferred:
        print(f"\n  (Port {preferred} was busy, so Matinee is using {port}.)")
    print(f"\nYour library data and settings are in:\n  {data}")
    print("\nClose this window to stop the server.\n")

    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, args=(server, port), daemon=True).start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback

        traceback.print_exc()
        pause()
        sys.exit(1)
