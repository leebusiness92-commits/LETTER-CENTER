import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest

from lettercenter import app, db, hub


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    hub.ensure(c)
    return c


@pytest.fixture(autouse=True)
def no_tailscale(monkeypatch):
    monkeypatch.setattr(hub, "address", lambda: "https://pc.example.ts.net:8443")


def test_pairing_code_gives_one_device_key(conn):
    code = hub.new_code(conn)
    assert len(code) == 6 and code.isdigit()
    token = hub.pair(conn, code, "iPhone")
    assert token and hub.device_for(conn, token)["name"] == "iPhone"
    assert hub.pair(conn, code, "Second phone") is None             # a code works once
    assert conn.execute("SELECT token_hash FROM hub_devices").fetchone()[0] != token   # only the hash is stored


def test_wrong_codes_lock_the_code(conn):
    code = hub.new_code(conn)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    for _ in range(hub.CODE_TRIES):
        assert hub.pair(conn, wrong, "x") is None
    assert hub.pair(conn, code, "x") is None                        # too many tries: the right code no longer works


def test_expired_code_and_unpair(conn):
    code = hub.new_code(conn)
    conn.execute("UPDATE hub_codes SET expires_at=?", ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),))
    assert hub.pair(conn, code, "x") is None
    token = hub.pair(conn, hub.new_code(conn), "iPhone")
    dev = hub.device_for(conn, token)
    assert hub.unpair(conn, dev["id"]) and hub.device_for(conn, token) is None
    assert hub.devices(conn) == []


def call(base, path, body=None, key=""):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-LC-Token": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_hub_server_only_answers_paired_phones(tmp_path):
    db_path = str(tmp_path / "t.db")
    server = hub.serve(0, db_path)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        status, page = call(base, "/")
        assert status == 200 and b"/hub.js" in page and b"lc-token" not in page
        assert call(base, "/manifest.webmanifest")[0] == 200
        assert call(base, "/api/state")[0] == 403
        assert call(base, "/hub/pair", {"code": "123456"})[0] == 403

        c = db.connect(db_path)
        code = hub.new_code(c)
        c.close()
        status, body = call(base, "/hub/pair", {"code": code, "name": "iPhone"})
        key = json.loads(body)["token"]
        assert status == 200 and key

        assert json.loads(call(base, "/api/hub/me", key=key)[1])["name"] == "iPhone"
        assert call(base, "/api/state", key=key)[0] == 200
        studio = json.loads(call(base, "/api/studio", key=key)[1])
        assert isinstance(studio["articles"], list)
        for pc_only in ("open", "studio/reveal", "hub/pair-code", "hub/unpair"):
            assert call(base, f"/api/{pc_only}", {}, key=key)[0] == 403
        assert call(base, "/files/studio/x.png?t=wrong")[0] == 403
        assert call(base, "/files/studio/x.png?t=" + key)[0] == 404     # signed in, the file just doesn't exist
        assert call(base, "/hub/ping")[0] == 200

        assert call(base, "/api/hub/forget", {}, key=key)[0] == 200
        assert call(base, "/api/state", key=key)[0] == 403              # unpaired phones are locked out
    finally:
        server.shutdown()


def test_desktop_app_makes_codes_and_unpairs(tmp_path, monkeypatch):
    monkeypatch.setattr(hub, "running", lambda port=hub.PORT: False)
    server, url, token = app.serve(db_path=str(tmp_path / "t.db"))
    try:
        status, body = call(url.rstrip("/"), "/api/hub/pair-code", {}, key=token)
        data = json.loads(body)
        assert status == 200 and len(data["code"]) == 6 and data["address"].endswith(":8443")
        c = db.connect(str(tmp_path / "t.db"))
        hub.pair(c, data["code"], "iPhone")
        dev_id = hub.devices(c)[0]["id"]
        c.close()
        data = json.loads(call(url.rstrip("/"), "/api/hub/unpair", {"id": dev_id}, key=token)[1])
        assert data["devices"] == []
        assert call(url.rstrip("/"), "/api/hub/pair-code", {})[0] == 403                # needs the desktop token
    finally:
        server.shutdown()
