import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from lettercenter import affiliates, autopilot, checker, db, publishing, records, writer_job
from lettercenter.config import load_publication

ROOT = Path(__file__).resolve().parents[1]
SRC = "https://www.energystar.gov/fridge"
BODY = (f"Jackery says a fridge averages 56 W ([ENERGY STAR]({SRC})). " * 200).strip()


@pytest.fixture
def pub():
    return replace(load_publication("power-station-weekly", ROOT / "publications"), status="active")


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    autopilot.ensure(c)
    return c


def add_article(conn, pub, slug="fridge", status="needs_review", body=BODY):
    conn.execute(
        """INSERT INTO articles (publication, slug, title, meta_description, body_md, sources_json, status, created_at)
           VALUES (?,?,?,?,?,?,?,?)""",
        (pub.slug, slug, "Fridge run time", "d", body, json.dumps([{"title": "ES", "url": SRC}]), status, db.now()),
    )
    conn.commit()


def report(**over):
    base = {"claims": [{"claim": "56 W", "source_url": SRC, "found": True}],
            "calculations": [{"what": "run time", "expression": "1070 * 0.85 / 56", "stated": 16.2}],
            "safety": {"ok": True}, "fairness": {"ok": True}, "issues": []}
    base.update(over)
    return base


# ---------- checker ----------

def test_checker_passes_only_a_clean_report(pub):
    art = {"title": "t", "body_md": BODY}
    src = [{"title": "ES", "url": SRC}]
    assert checker.evaluate(pub, art, src, report())["passed"] is True
    unconfirmed = checker.evaluate(pub, art, src, report(claims=[{"claim": "56 W", "found": False, "note": "page says 60 W"}]))
    assert not unconfirmed["passed"] and "page says 60 W" in unconfirmed["reasons"][0]
    bad_math = checker.evaluate(pub, art, src, report(calculations=[{"what": "run time", "expression": "1070 * 0.85 / 56", "stated": 31}]))
    assert not bad_math["passed"] and bad_math["math"][0]["ok"] is False
    unsafe = checker.evaluate(pub, art, src, report(safety={"ok": False, "notes": "no electrician warning"}))
    assert not unsafe["passed"] and "electrician" in unsafe["reasons"][0]
    assert not checker.evaluate(pub, art, src, report(claims=[]))["passed"]


def test_checking_a_live_article_keeps_it_live(conn, pub, monkeypatch):
    add_article(conn, pub, status="published")
    monkeypatch.setattr(checker, "_run", lambda *a: None)
    checker.start(conn, pub, "fridge")
    assert conn.execute("SELECT status FROM articles").fetchone()[0] == "published"


def test_checker_math_reads_approximate_wording():
    # From the real check: "a little over two days" for 54 / 1 / 24 = 2.25 is right, not an error.
    assert checker.math_ok(2.25, 2, "over") and not checker.math_ok(2.25, 2, "exact")
    assert checker.math_ok(5.82, 6, "about") and checker.math_ok(5.82, 6, "under")
    assert not checker.math_ok(1.5, 2, "over") and not checker.math_ok(16.2, 31, "about")


def test_checker_math_is_arithmetic_only():
    assert checker.safe_eval("(1,070 × 0.85) ÷ 56") == pytest.approx(16.24, abs=0.01)
    for evil in ("__import__('os')", "open('x')", "2 ** 999"):
        with pytest.raises((ValueError, SyntaxError)):
            checker.safe_eval(evil)


# ---------- autopilot chain ----------

def test_writer_done_starts_check_only_when_on(conn, pub, monkeypatch):
    add_article(conn, pub)
    started = []
    monkeypatch.setattr(checker, "start", lambda c, p, slug, path, on_done=None: started.append(slug))
    autopilot.on_writer_done(conn, pub, {"title": "t"}, "fridge", None)
    assert started == []
    autopilot.set_setting(conn, pub, "enabled", "1")
    autopilot.on_writer_done(conn, pub, {"title": "t"}, "fridge", None)
    assert started == ["fridge"]


def test_passed_check_publishes_until_cap(conn, pub, monkeypatch):
    autopilot.set_setting(conn, pub, "enabled", "1")
    autopilot.set_setting(conn, pub, "weekly_cap", "1")
    published = []
    monkeypatch.setattr(autopilot, "publish", lambda c, p, slug, title: (published.append(slug), autopilot.note(c, p, "published", slug)))
    add_article(conn, pub, "a")
    add_article(conn, pub, "b")
    autopilot.after_check(conn, pub, "a", {"passed": True, "claims_found": 1, "claims_total": 1})
    autopilot.after_check(conn, pub, "b", {"passed": True, "claims_found": 1, "claims_total": 1})
    assert published == ["a"]
    assert conn.execute("SELECT status FROM articles WHERE slug='b'").fetchone()[0] == "approved"


def test_failed_check_rewrites_then_holds(conn, pub, monkeypatch):
    autopilot.set_setting(conn, pub, "enabled", "1")
    add_article(conn, pub)
    rewrites, notes = [], []
    monkeypatch.setattr(writer_job, "start_revise", lambda c, p, slug, note, path: rewrites.append(note))
    monkeypatch.setattr(autopilot, "notify", lambda t, x: notes.append(t))
    attempts = iter([1, 3])
    monkeypatch.setattr(checker, "attempts", lambda c, p, s: next(attempts))
    autopilot.after_check(conn, pub, "fridge", {"passed": False, "reasons": ["Unconfirmed: 56 W"]})
    assert len(rewrites) == 1 and "Unconfirmed: 56 W" in rewrites[0]
    autopilot.after_check(conn, pub, "fridge", {"passed": False, "reasons": ["still wrong"]})
    assert conn.execute("SELECT status FROM articles").fetchone()[0] == "held" and notes


def test_tick_newsletter_weekly_and_drafts_on_draft_days(conn, pub, monkeypatch):
    sent, drafts = [], []
    monkeypatch.setattr(publishing, "send_newsletter", lambda c, p: sent.append(1) or {"ok": True, "note": "sent"})
    monkeypatch.setattr(writer_job, "start_write", lambda c, p, t, path: drafts.append(1) or 7)
    monkeypatch.setattr(autopilot, "refill_ideas", lambda c, p: "skipped")
    thursday = datetime(2026, 10, 29, 10, 30)
    assert autopilot.tick(conn, pub, thursday) == ["autopilot is off"]
    autopilot.set_setting(conn, pub, "enabled", "1")
    autopilot.tick(conn, pub, thursday)
    autopilot.tick(conn, pub, thursday.replace(hour=11))
    assert sent == [1] and drafts == [1]          # once per week / once per draft day
    autopilot.tick(conn, pub, datetime(2026, 10, 30, 12))  # Friday: not a draft day
    assert drafts == [1]


# ---------- affiliates ----------

def test_affiliate_links_skip_existing_links_and_add_disclosure(conn, pub, tmp_path, monkeypatch):
    linked, used = affiliates.link_body("See [Jackery's chart](https://x.example). Jackery is popular.", [("Jackery", "https://aff.example/j")])
    assert used and linked == "See [Jackery's chart](https://x.example). [Jackery](https://aff.example/j) is popular."
    affiliates.save(conn, pub, {"name": "Jackery", "status": "approved", "link": "https://aff.example/j", "keywords": ["Jackery"]})
    with pytest.raises(ValueError):
        affiliates.save(conn, pub, {"name": "Bad", "link": "javascript:alert(1)"})
    add_article(conn, pub, status="published")
    monkeypatch.chdir(tmp_path)
    from lettercenter import site
    html = (site.build(conn, pub) / "fridge" / "index.html").read_text(encoding="utf-8")
    assert 'href="https://aff.example/j"' in html and "affiliate links" in html.lower()


def test_affiliate_mentions_and_earnings(conn, pub):
    add_article(conn, pub, body=BODY + " Generac standby units. Generac again.")
    m = affiliates.mentions(conn, pub)
    assert m["programs"]["Jackery"]["total"] == 200
    assert {"brand": "Generac", "count": 2} in m["unclaimed"]
    affiliates.record_commission(conn, pub, "Jackery", 75, "Explorer sale")
    with pytest.raises(ValueError):
        affiliates.record_commission(conn, pub, "Jackery", 0)
    assert affiliates.earnings(conn, pub) == {"Jackery": 75.0}


# ---------- records & unpublish ----------

def test_records_export_is_readable_and_stable(conn, pub, tmp_path):
    add_article(conn, pub)
    autopilot.note(conn, pub, "published", "fridge")
    changed = records.export(conn, tmp_path)
    md = (tmp_path / pub.slug / "articles" / "fridge.md").read_text(encoding="utf-8")
    assert md.startswith("<!-- record:") and "# Fridge run time" in md and "## Sources" in md
    assert json.loads((tmp_path / pub.slug / "autopilot_log.json").read_text(encoding="utf-8"))[0]["action"] == "published"
    assert changed and records.export(conn, tmp_path) == []


def test_unpublish_takes_article_off_the_site(conn, pub, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    add_article(conn, pub, status="published")
    publishing.unpublish(conn, pub, "fridge")
    assert conn.execute("SELECT status FROM articles").fetchone()[0] == "unpublished"
    assert not (tmp_path / "build" / pub.slug / "fridge").exists()
    with pytest.raises(LookupError):
        publishing.unpublish(conn, pub, "fridge")
