import json
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from lettercenter import app, db, publishing, studio
from lettercenter.config import load_publication

ROOT = Path(__file__).resolve().parents[1]
ARTICLE = "# Fridge\n\nA typical fridge gets roughly 16 hours from a ~1 kWh station and 31 hours from 2,000 Wh."


@pytest.fixture
def pub():
    return replace(load_publication("power-station-weekly", ROOT / "publications"), status="active")


@pytest.fixture
def studio_root(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "ROOT", tmp_path / "studio")
    return tmp_path / "studio"


def plan():
    return {
        "pins": [
            {"kicker": "Run-time math", "headline": "How long will a station run your fridge?", "stat": "16 hours",
             "stat_label": "on a ~1 kWh station", "title": "Fridge run time", "description": "16 hours on 1 kWh."},
            {"kicker": "Made up", "headline": "Runs a fridge for 99 hours", "stat": "99 hours", "stat_label": "x",
             "title": "t", "description": "d"},
        ],
        "short": {"hook": "How long will it run your fridge?",
                  "beats": [{"text": "On a ~1 kWh station", "number": "16 hours"}, {"text": "Lasts 45 hours", "number": ""},
                            {"text": "On 2,000 Wh", "number": "31 hours"}],
                  "open_question": "What's the number for YOUR fridge?", "title": "Fridge run time #Shorts",
                  "description": "Quick math.", "tags": ["power station"]},
    }


def test_invented_numbers_are_dropped():
    cleaned = studio.clean_plan(plan(), ARTICLE)
    assert [p["stat"] for p in cleaned["pins"]] == ["16 hours"]
    assert [b["text"] for b in cleaned["short"]["beats"]] == ["On a ~1 kWh station", "On 2,000 Wh"]
    assert studio.numbers_ok("2000 Wh", ARTICLE) and not studio.numbers_ok("17 hours", ARTICLE)


def test_pin_and_short_render(pub, studio_root):
    pin = studio.render_pin(pub, plan()["pins"][0], studio_root / "p.png")
    assert Image.open(pin).size == (1000, 1500)
    short = studio.render_short(pub, studio.clean_plan(plan(), ARTICLE)["short"], studio_root / "s.mp4", size=(216, 384), fps=6)
    assert short.stat().st_size > 5000 and not (studio_root / "s.music.wav").exists()


def test_saved_posts_and_safe_file_paths(pub, studio_root, monkeypatch):
    def fake_short(p, s, out, **k):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"mp4")
        return out

    monkeypatch.setattr(studio, "render_short", fake_short)
    conn = db.connect(":memory:")
    folder = studio_root / pub.slug / "fridge"
    studio.save_plan(conn, pub, "fridge", studio.clean_plan(plan(), ARTICLE), folder.resolve())
    got = studio.items(conn, pub, "fridge")
    assert [i["kind"] for i in got] == ["pin", "short"]
    assert "utm_source=pinterest" in json.loads(got[0]["extra_json"])["link"]
    assert "Full guide: https://powerstationweekly.com/fridge/" in got[1]["description"]
    assert studio.file_path(got[0]["path"]) is not None
    assert studio.file_path("../../etc/passwd") is None and studio.file_path("..\\x.png") is None
    studio.mark_posted(conn, pub, got[0]["id"])
    assert studio.items(conn, pub, "fridge")[0]["status"] == "posted"


def test_studio_files_need_the_token_and_support_seeking(pub, studio_root, tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    (studio_root / "a").mkdir(parents=True)
    (studio_root / "a" / "v.mp4").write_bytes(b"0123456789")
    server, url, token = app.serve(db_path=str(tmp_path / "t.db"))
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(url + "files/studio/a/v.mp4?t=wrong")
        assert e.value.code == 403
        req = urllib.request.Request(url + f"files/studio/a/v.mp4?t={token}", headers={"Range": "bytes=2-5"})
        r = urllib.request.urlopen(req)
        assert r.status == 206 and r.read() == b"2345"
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(url + f"files/studio/../t.db?t={token}")
        assert e.value.code == 404
    finally:
        server.shutdown()


def test_publishing_never_starts_agents_in_tests(pub):
    assert publishing.auto_studio(db.connect(":memory:"), pub, "x") == "skipped"
