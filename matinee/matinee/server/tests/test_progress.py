import time


def _put(client, mid, position, duration=None):
    body = {"position": position}
    if duration is not None:
        body["duration"] = duration
    return client.put(f"/media/{mid}/progress", json=body)


def test_default_progress_is_zero(client, media):
    r = client.get(f"/media/{media['Old Movie']['id']}/progress").json()
    assert r["position"] == 0 and r["watched"] is False
    assert abs(r["duration"] - 14) < 1


def test_save_and_read_back(client, media):
    mid = media["Big Buck"]["id"]
    r = _put(client, mid, 7.5)
    assert r.status_code == 200
    got = client.get(f"/media/{mid}/progress").json()
    assert got["position"] == 7.5 and got["watched"] is False


def test_server_duration_wins_over_client(client, media):
    mid = media["Big Buck"]["id"]
    r = _put(client, mid, 8, duration=1).json()  # a partial duration from a client
    assert abs(r["duration"] - 14) < 1
    assert r["watched"] is False


def test_continue_watching_lists_started_unfinished(client, media):
    a, b = media["Big Buck"]["id"], media["Old Movie"]["id"]
    _put(client, a, 7.5)
    time.sleep(0.01)
    _put(client, b, 3)  # below the threshold: not listed
    ids = [m["id"] for m in client.get("/continue-watching").json() if m["id"] in (a, b)]
    assert ids == [a]
    time.sleep(0.01)
    _put(client, b, 5)  # exactly at the threshold: listed, newest first
    items = [m for m in client.get("/continue-watching").json() if m["id"] in (a, b)]
    assert [m["id"] for m in items] == [b, a]
    assert items[1]["position"] == 7.5 and abs(items[1]["duration"] - 14) < 1
    assert items[0]["title"] == "Old Movie"


def test_finishing_marks_watched_and_hides(client, media):
    a = media["Big Buck"]["id"]
    r = _put(client, a, 13.5).json()  # 96%
    assert r["watched"] is True
    assert a not in [m["id"] for m in client.get("/continue-watching").json()]
    r = _put(client, a, 4).json()  # watching again from the start-ish
    assert r["watched"] is False


def test_position_is_clamped_to_duration(client, media):
    r = _put(client, media["Old Movie"]["id"], 500).json()
    assert r["position"] == r["duration"] and r["watched"] is True


def test_validation(client, media):
    assert _put(client, media["Big Buck"]["id"], -1).status_code == 422
    assert client.put("/media/9999/progress", json={"position": 1}).status_code == 404
    assert client.get("/media/9999/progress").status_code == 404
    assert client.put(f"/media/{media['Big Buck']['id']}/progress", json={}).status_code == 422


def test_client_duration_used_only_when_server_has_none(client, media, tmp_path):
    from sqlmodel import Session
    from app.db import engine
    from app.models import Media

    mid = media["Big Buck"]["id"]
    with Session(engine) as s:
        m = s.get(Media, mid)
        saved, m.duration = m.duration, None
        s.add(m); s.commit()
    try:
        assert _put(client, mid, 2).status_code == 400  # nothing to go on
        r = _put(client, mid, 2, duration=14).json()
        assert r["duration"] == 14
    finally:
        with Session(engine) as s:
            m = s.get(Media, mid)
            m.duration = saved
            s.add(m); s.commit()


def test_scan_backfills_missing_duration(client, media):
    from sqlmodel import Session
    from app.db import engine
    from app.models import Media

    mid = media["Old Movie"]["id"]
    with Session(engine) as s:
        m = s.get(Media, mid)
        m.duration = None
        s.add(m); s.commit()
    r = client.post(f"/libraries/{media['Old Movie']['library_id']}/scan").json()
    assert r == {"added": 0, "updated": 1}
    assert abs(client.get(f"/media/{mid}").json()["duration"] - 14) < 1
