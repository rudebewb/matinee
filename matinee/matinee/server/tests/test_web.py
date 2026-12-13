import os
import shutil
import socket
import subprocess
import threading
import time

import pytest

from .conftest import LIB, ROOT


def test_static_files_and_api_routes(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Matinee" in r.text
    js = client.get("/hls.min.js")
    assert js.status_code == 200 and len(js.content) > 100_000
    assert client.get("/libraries").headers["content-type"].startswith("application/json")
    assert client.get("/continue-watching").status_code == 200
    assert client.get("/nope.txt").status_code == 404


# ---------- browser tests (need `pip install playwright && playwright install chromium`) ----------

@pytest.fixture(scope="module")
def live_server(client):
    import uvicorn
    from app.main import app

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # browser not installed
            pytest.skip(f"Chromium unavailable: {e}")
        yield b
        b.close()


@pytest.fixture(scope="module")
def web_media(client, media):
    """A WebM clip that headless Chromium can actually decode."""
    from app.hls import FFMPEG

    d = ROOT / "weblib"
    d.mkdir(exist_ok=True)
    subprocess.run(
        [FFMPEG, "-v", "error", "-y",
         "-f", "lavfi", "-i", "testsrc=duration=20:size=320x240:rate=25",
         "-f", "lavfi", "-i", "sine=duration=20",
         "-c:v", "libvpx", "-b:v", "300k", "-c:a", "libvorbis", "-shortest",
         str(d / "Free.Film.2012.webm")], check=True)
    lib = client.post("/libraries", json={"name": "Web", "path": str(d), "kind": "movie"}).json()
    assert client.post(f"/libraries/{lib['id']}/scan").json()["added"] == 1
    return client.get("/media", params={"library_id": lib["id"]}).json()[0]


def _shot(page, name):
    out = os.environ.get("SHOTS_DIR")
    if out:
        os.makedirs(out, exist_ok=True)
        page.screenshot(path=f"{out}/{name}.png")


def test_browse_search_play_and_resume(live_server, browser, web_media, client):
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append((r.method, r.url)))
    page.goto(live_server)

    page.wait_for_selector(".grid .card")
    assert page.locator(".grid .card").count() == 3
    assert page.locator("#continue").is_hidden()
    _shot(page, "desktop-grid")

    # search
    page.fill("#q", "free")
    page.wait_for_function("document.querySelectorAll('.grid .card').length === 1")
    page.fill("#q", "zzzz")
    page.wait_for_selector(".empty")
    assert "No titles match" in page.inner_text(".empty")
    page.fill("#q", "")
    page.wait_for_function("document.querySelectorAll('.grid .card').length === 3")

    # library filter
    page.get_by_role("button", name="Web", exact=True).click()
    page.wait_for_function("document.querySelectorAll('.grid .card').length === 1")
    assert page.get_by_role("button", name="Web", exact=True).get_attribute("aria-pressed") == "true"

    # details, then play
    page.locator(".grid .card").first.click()
    page.wait_for_selector("#detail[open]")
    assert "Free Film" in page.inner_text("#detail")
    _shot(page, "desktop-detail")
    page.get_by_role("button", name="Play", exact=True).click()
    page.wait_for_selector("#player[open]")
    page.wait_for_function("document.querySelector('#video').currentTime > 6", timeout=45000)
    urls = [u for _, u in requests]
    assert any("/hls/index.m3u8" in u for u in urls)
    assert any("/hls/seg_" in u for u in urls)  # played through HLS, not the fallback
    _shot(page, "desktop-player")

    # closing saves progress and fills the continue row
    page.click("#player-close")
    page.wait_for_selector("#continue:not([hidden]) .card")
    assert "left" in page.inner_text("#continue")
    assert any(m == "PUT" and u.endswith(f"/media/{web_media['id']}/progress") for m, u in requests)
    saved = client.get(f"/media/{web_media['id']}/progress").json()
    assert saved["position"] > 5 and saved["watched"] is False
    _shot(page, "desktop-continue")

    # resume from the continue row
    page.locator("#continue .card").first.click()
    page.wait_for_selector("#detail[open]")
    resume = page.get_by_role("button", name="Resume from")
    assert resume.count() == 1
    resume.click()
    page.wait_for_selector("#player[open]")
    page.wait_for_function(f"document.querySelector('#video').currentTime >= {saved['position'] - 1}", timeout=45000)
    page.keyboard.press("Escape")  # Esc closes the player too
    page.wait_for_function("!document.querySelector('#player').open")
    assert errors == []
    page.close()


def test_playback_falls_back_to_original_file_when_hls_fails(live_server, browser, web_media, client):
    assert client.put(f"/media/{web_media['id']}/progress", json={"position": 0}).status_code == 200
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    urls = []
    page.on("request", lambda r: urls.append(r.url))
    page.route("**/hls/index.m3u8", lambda route: route.fulfill(status=500, body="broken"))
    page.goto(live_server)
    page.locator(".grid .card", has_text="Free Film").click()
    page.wait_for_selector("#detail[open]")
    assert page.locator("#detail .btn.primary").inner_text() == "Play"
    page.locator("#detail .btn.primary").click()
    page.wait_for_function(
        "document.querySelector('#video').currentTime > 1 && !document.querySelector('#video').paused",
        timeout=45000)
    assert any(u.endswith(f"/media/{web_media['id']}/stream") for u in urls)
    page.close()


def test_add_library_flow(live_server, browser, client):
    d = ROOT / "addlib"
    d.mkdir(exist_ok=True)
    shutil.copy(LIB / "Big.Buck.2008.mp4", d / "Extra.Film.2020.mp4")
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.goto(live_server)
    page.wait_for_selector(".grid .card")
    page.click("#add-btn")
    page.fill("input[name=name]", "Extras")
    page.fill("input[name=path]", str(ROOT / "does-not-exist"))
    page.click("#add-submit")
    page.wait_for_function("document.querySelector('#add-err').textContent.length > 0")
    assert "doesn't exist" in page.inner_text("#add-err")
    page.fill("input[name=path]", str(d))
    page.click("#add-submit")
    page.wait_for_function("!document.querySelector('#add').open", timeout=30000)
    page.wait_for_function("document.querySelector('#toast').textContent.startsWith('Added 1 title')")
    page.wait_for_selector(".grid .card .t >> text=Extra Film")
    assert page.get_by_role("button", name="Extras", exact=True).get_attribute("aria-pressed") == "true"
    page.close()


@pytest.mark.parametrize("width,height,name", [(390, 844, "phone"), (820, 1180, "tablet"), (1440, 900, "wide")])
def test_layout_has_no_horizontal_scroll(live_server, browser, web_media, width, height, name):
    page = browser.new_page(viewport={"width": width, "height": height})
    page.goto(live_server)
    page.wait_for_selector(".grid .card")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    cols = page.evaluate("getComputedStyle(document.querySelector('.grid')).gridTemplateColumns.split(' ').length")
    assert cols >= 2
    _shot(page, f"layout-{name}")
    page.close()
