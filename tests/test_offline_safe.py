"""The PC can be off for hours: live articles must stay up, and missed or interrupted work must resume."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from dataclasses import replace

from lettercenter import autopilot, checker, db, publishing, writer_job
from lettercenter.config import load_publication

ROOT = Path(__file__).resolve().parents[1]
SRC = "https://www.energystar.gov/fridge"
OLD = (f"Old live text ([ES]({SRC})). " * 300).strip()
NEW = (f"Fixed text ([ES]({SRC})). " * 300).strip()


@pytest.fixture
def pub():
    return replace(load_publication("power-station-weekly", ROOT / "publications"), status="active")


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    autopilot.ensure(c)
    c.execute("""INSERT INTO articles (publication, slug, title, meta_description, body_md, sources_json, status,
                 created_at, published_at) VALUES ('power-station-weekly','live','Live','d',?,?, 'published', ?, ?)""",
              (OLD, json.dumps([{"title": "ES", "url": SRC}]), db.now(), db.now()))
    c.commit()
    return c


def revision():
    return {"title": "Live", "meta_description": "d", "body_markdown": NEW, "newsletter_blurb": "b",
            "sources": [{"title": "ES", "url": SRC}], "facts": [], "factcheck": {"verdict": "pass", "issues": []}}


def revise_job(conn, pub):
    cur = conn.execute("INSERT INTO writer_jobs (publication, kind, article_slug, title, note, status, folder, started_at) "
                       "VALUES (?,?,?,?,?,?,?,?)", (pub.slug, "revise", "live", "Live", "fix it", "running", "", db.now()))
    return dict(conn.execute("SELECT * FROM writer_jobs WHERE id=?", (cur.lastrowid,)).fetchone())


def body(conn):
    return conn.execute("SELECT status, body_md FROM articles WHERE slug='live'").fetchone()


def test_rewrite_of_live_article_waits_until_checked(conn, pub, monkeypatch):
    monkeypatch.setattr(writer_job, "_launch", lambda *a: None)
    writer_job.start_revise(conn, pub, "live", "fix it")
    assert body(conn)["status"] == "published"                      # still live while rewriting
    writer_job.import_article(conn, pub, revise_job(conn, pub), revision())
    assert body(conn)["body_md"] == OLD                              # unchecked rewrite is held aside
    assert writer_job.pending(conn, pub.slug, "live")["body_md"] == NEW

    deployed = []
    monkeypatch.setattr(publishing, "rebuild_and_deploy", lambda c, p, urls=None: deployed.append(urls) or {"deploy": {"ok": True, "url": "u"}})
    monkeypatch.setattr(autopilot, "notify", lambda *a: None)
    autopilot.after_check(conn, pub, "live", {"passed": True, "claims_found": 3, "claims_total": 3})
    assert body(conn)["body_md"] == NEW and body(conn)["status"] == "published" and deployed
    assert writer_job.pending(conn, pub.slug, "live") is None


def test_rejected_rewrite_leaves_live_version(conn, pub, monkeypatch):
    writer_job.import_article(conn, pub, revise_job(conn, pub), revision())
    monkeypatch.setattr(checker, "attempts", lambda *a: 3)
    monkeypatch.setattr(autopilot, "notify", lambda *a: None)
    autopilot.after_check(conn, pub, "live", {"passed": False, "reasons": ["Unconfirmed"]})
    assert body(conn)["body_md"] == OLD and body(conn)["status"] == "published"
    assert writer_job.pending(conn, pub.slug, "live") is None


def test_older_mid_revision_state_stays_on_site(conn, pub, tmp_path, monkeypatch):
    conn.execute("UPDATE articles SET status='draft'")    # what the previous version left behind
    monkeypatch.chdir(tmp_path)
    from lettercenter import site
    assert (site.build(conn, pub) / "live" / "index.html").exists()


def test_interrupted_rewrite_is_retried_once_back_on(conn, pub, monkeypatch):
    autopilot.set_setting(conn, pub, "enabled", "1")
    old = (datetime.now(timezone.utc) - timedelta(hours=16)).isoformat(timespec="seconds")
    conn.execute("INSERT INTO writer_jobs (publication, kind, article_slug, title, note, status, folder, started_at) "
                 "VALUES (?,?,?,?,?,?,?,?)", (pub.slug, "revise", "live", "Live", "fix the EIA stat", "running", str(Path.cwd()), old))
    conn.commit()
    retried = []
    monkeypatch.setattr(writer_job, "start_revise", lambda c, p, slug, n, path=None: retried.append((slug, n)))
    monkeypatch.setattr(autopilot, "notify", lambda *a: None)
    monkeypatch.setattr(publishing, "send_newsletter", lambda c, p: {"ok": True, "note": "sent"})
    monkeypatch.setattr(autopilot, "refill_ideas", lambda c, p: "skipped")
    monkeypatch.setattr(writer_job, "start_write", lambda *a: 1)
    autopilot.tick(conn, pub, datetime(2026, 10, 23, 8))
    assert retried == [("live", "fix the EIA stat")]
    assert conn.execute("SELECT status FROM writer_jobs").fetchone()[0] == "failed"
    assert body(conn)["status"] == "published"


def test_missed_newsletter_and_draft_catch_up(conn, pub, monkeypatch):
    autopilot.set_setting(conn, pub, "enabled", "1")
    sent, drafts = [], []
    monkeypatch.setattr(publishing, "send_newsletter", lambda c, p: sent.append(1) or {"ok": True, "note": "sent"})
    monkeypatch.setattr(writer_job, "start_write", lambda c, p, t, path: drafts.append(1) or 9)
    monkeypatch.setattr(autopilot, "refill_ideas", lambda c, p: "skipped")
    friday_morning = datetime(2026, 10, 23, 7)       # PC was off all Thursday
    autopilot.tick(conn, pub, friday_morning)
    assert sent == [1] and drafts == [1]
    autopilot.tick(conn, pub, friday_morning + timedelta(hours=1))
    assert sent == [1] and drafts == [1]               # no repeats
    autopilot.tick(conn, pub, datetime(2026, 10, 26, 8))  # Monday before 9 AM: nothing new due
    assert drafts == [1]
