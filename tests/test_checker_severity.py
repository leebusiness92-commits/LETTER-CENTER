import json
from dataclasses import replace
from pathlib import Path

import pytest

from lettercenter import autopilot, checker, db, writer_job
from lettercenter.config import load_publication

ROOT = Path(__file__).resolve().parents[1]
SRC = "https://www.storagereview.com/ecoflow"
BODY = (f"The DELTA 3 Plus has a 10 ms switchover ([SR]({SRC})). " * 160).strip()


@pytest.fixture
def pub():
    return replace(load_publication("power-station-weekly", ROOT / "publications"), status="active")


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    c = db.connect(":memory:")
    autopilot.ensure(c)
    c.execute("INSERT INTO articles (publication, slug, title, meta_description, body_md, sources_json, status, created_at) "
              "VALUES ('power-station-weekly','eco','EcoFlow vs Anker','d',?,?, 'needs_review', ?)",
              (BODY, json.dumps([{"title": "SR", "url": SRC}]), db.now()))
    c.commit()
    autopilot.set_setting(c, load_publication("power-station-weekly", ROOT / "publications"), "enabled", "1")
    return c


def report(**over):
    base = {"claims": [{"claim": "10 ms switchover", "source_url": SRC, "found": True}],
            "calculations": [], "safety": {"ok": True}, "fairness": {"ok": True}, "issues": []}
    base.update(over)
    return base


def test_only_blocking_problems_fail(pub):
    art, src = {"title": "t", "body_md": BODY}, [{"title": "SR", "url": SRC}]
    minor = checker.evaluate(pub, art, src, report(
        issues=[{"problem": "Says IP65 for the unit; source says the battery pack", "fix": "say pack", "severity": "minor"}],
        claims=[{"claim": "5-year warranty", "found": False, "note": "on StorageReview, not EcoFlow", "severity": "minor"},
                {"claim": "10 ms", "found": True}]))
    assert minor["passed"] and len(minor["minor"]) == 2
    blocking = checker.evaluate(pub, art, src, report(claims=[{"claim": "2 kWh each", "found": False, "note": "misread"}]))
    assert not blocking["passed"]                         # no severity given: treated as blocking
    unsafe = checker.evaluate(pub, art, src, report(safety={"ok": False, "notes": "no electrician"},
                                                    issues=[{"problem": "x", "fix": "y", "severity": "minor"}]))
    assert not unsafe["passed"]


def test_brief_has_math_rule_and_last_flags(pub):
    brief = checker.build_brief(pub, {"title": "t", "body_md": BODY}, [], ["Anker table says under 10ms"])
    assert "8,760" in brief and "not claims that need a source" in brief
    assert "Flagged last time" in brief and "under 10ms" in brief and "blocking" in brief


def test_polish_guard():
    p = load_publication("power-station-weekly", ROOT / "publications")
    assert autopilot.polish_is_safe(BODY, BODY.replace("has a", "offers a"), p) is None
    assert "added numbers" in autopilot.polish_is_safe(BODY, BODY + " It weighs 28 lb.", p)
    assert "links" in autopilot.polish_is_safe(BODY, BODY + " [x](https://new.example)", p)
    assert "length" in autopilot.polish_is_safe(BODY, BODY[: len(BODY) // 3], p)


def _passed_with_minor():
    return {"passed": True, "claims_found": 1, "claims_total": 1, "minor": ["Say battery pack, not unit"]}


def test_minor_fixes_are_polished_then_published(conn, pub, monkeypatch):
    started, published = [], []
    monkeypatch.setattr(writer_job, "start_revise", lambda c, p, slug, n, path=None: started.append(n))
    monkeypatch.setattr(autopilot, "publish", lambda c, p, slug, title: published.append(slug))
    autopilot.after_check(conn, pub, "eco", _passed_with_minor())
    assert started and started[0].startswith(autopilot.POLISH_NOTE) and published == []
    conn.execute("UPDATE articles SET body_md=?", (BODY.replace("has a", "offers a"),))   # the polish result
    autopilot.on_writer_done(conn, pub, {"kind": "revise", "note": started[0], "article_slug": "eco"}, "eco", None)
    assert published == ["eco"] and "offers a" in conn.execute("SELECT body_md FROM articles").fetchone()[0]
    assert autopilot.recent(conn, pub, 1)[0]["action"] == "polished"


def test_unsafe_polish_is_discarded_and_checked_text_published(conn, pub, monkeypatch):
    started, published = [], []
    monkeypatch.setattr(writer_job, "start_revise", lambda c, p, slug, n, path=None: started.append(n))
    monkeypatch.setattr(autopilot, "publish", lambda c, p, slug, title: published.append(slug))
    autopilot.after_check(conn, pub, "eco", _passed_with_minor())
    conn.execute("UPDATE articles SET body_md=?", (BODY + " It weighs 28 lb.",))       # polish added a number
    autopilot.on_writer_done(conn, pub, {"kind": "revise", "note": started[0], "article_slug": "eco"}, "eco", None)
    assert published == ["eco"]
    assert conn.execute("SELECT body_md FROM articles").fetchone()[0] == BODY
    assert autopilot.recent(conn, pub, 1)[0]["action"] == "polish_discarded"
