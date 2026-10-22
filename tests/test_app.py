import json
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest

from lettercenter import app, db, deploy, writer_job
from lettercenter.config import load_publication

ROOT = Path(__file__).resolve().parents[1]
SRC = "https://www.energystar.gov/fridge"


@pytest.fixture
def pub():
    return replace(load_publication("power-station-weekly", ROOT / "publications"), status="active")


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    writer_job.ensure_table(c)
    return c


def writer_output(body_extra=""):
    body = (f"A fridge averages about 56 W ([ENERGY STAR]({SRC})). " * 200) + body_extra
    return {
        "title": "Fridge Run Time Explained",
        "meta_description": "How long a power station runs a fridge.",
        "body_markdown": body,
        "newsletter_blurb": "Blurb.",
        "sources": [{"title": "ENERGY STAR", "url": SRC}],
        "facts": [{"claim": "56 W average", "source_url": SRC}],
        "factcheck": {"verdict": "pass", "issues": []},
        "faq": [{"question": "How long?", "answer": "About 16 hours on 1 kWh."}],
        "posts": [{"channel": "reddit", "community": "r/preppers", "text": "Useful post."}],
    }


def add_job(conn, pub, kind="write", topic_id=None, slug=None):
    cur = conn.execute(
        "INSERT INTO writer_jobs (publication, kind, topic_id, article_slug, title, status, folder, started_at) VALUES (?,?,?,?,?,?,?,?)",
        (pub.slug, kind, topic_id, slug, "t", "running", "", db.now()),
    )
    return dict(conn.execute("SELECT * FROM writer_jobs WHERE id=?", (cur.lastrowid,)).fetchone())


def test_writer_import_files_article_for_review(conn, pub):
    conn.execute("INSERT INTO topics (publication, title, score, created_at) VALUES (?,?,?,?)", (pub.slug, "Fridge", 90, db.now()))
    job = add_job(conn, pub, topic_id=1)
    slug = writer_job.import_article(conn, pub, job, writer_output())
    row = conn.execute("SELECT * FROM articles WHERE slug=?", (slug,)).fetchone()
    assert row["status"] == "needs_review"
    assert json.loads(row["factcheck_json"])["verdict"] == "pass"
    assert json.loads(row["distribution_json"])["posts"][0]["community"] == "r/preppers"
    assert conn.execute("SELECT status FROM topics WHERE id=1").fetchone()[0] == "used"


def test_writer_import_catches_invented_links(conn, pub):
    job = add_job(conn, pub)
    slug = writer_job.import_article(conn, pub, job, writer_output(" See [this](https://made-up.example/x)."))
    check = json.loads(conn.execute("SELECT factcheck_json FROM articles WHERE slug=?", (slug,)).fetchone()[0])
    assert check["verdict"] == "revise"
    assert any("made-up.example" in i["claim"] for i in check["issues"])


def test_writer_revise_updates_same_article(conn, pub):
    first = writer_job.import_article(conn, pub, add_job(conn, pub), writer_output())
    out = writer_output()
    out["title"] = "Fridge Run Time, Revised"
    slug = writer_job.import_article(conn, pub, add_job(conn, pub, kind="revise", slug=first), out)
    assert slug == first
    assert conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0] == 1
    assert conn.execute("SELECT title FROM articles").fetchone()[0] == "Fridge Run Time, Revised"


def test_writer_env_has_no_api_keys(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf-secret")
    env = writer_job.clean_env()
    assert "ANTHROPIC_API_KEY" not in env and "CLOUDFLARE_API_TOKEN" not in env


def test_writer_brief_and_progress(pub):
    brief = writer_job.build_brief(pub, "write", topic={"title": "Solar generators", "summary": "what they can run"})
    assert "Solar generators" in brief and "article.json" in brief and "licensed electrician" in brief
    event = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "WebSearch", "input": {"query": "solar kit"}}]}}
    assert writer_job.describe_event(event) == ("Searching: solar kit", "searches")


def test_article_html_is_made_safe():
    html = app.safe_html("Hi <script>alert(1)</script> [x](javascript:alert(1)) [ok](https://a.example)")
    assert "<script>" not in html and "javascript:" not in html and 'href="https://a.example"' in html


def test_state_groups_articles(conn, pub, monkeypatch):
    monkeypatch.setattr(app, "domain_registered", lambda d: True)
    writer_job.import_article(conn, pub, add_job(conn, pub), writer_output())
    s = app.state(conn, pub)
    assert [a["status"] for a in s["review"]] == ["needs_review"]
    assert s["launch"][0]["done"] is True


def test_publish_without_cloudflare_builds_locally(conn, pub, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    slug = writer_job.import_article(conn, pub, add_job(conn, pub), writer_output())
    res = app.publish(conn, pub, slug, ["site", "newsletter"])
    assert res["deploy"]["ok"] is False and res["deploy"]["reason"] == deploy.NOT_CONNECTED
    assert (tmp_path / "build" / pub.slug / slug / "index.html").exists()
    assert res["newsletter"]["ok"] is True
    assert conn.execute("SELECT status FROM articles WHERE slug=?", (slug,)).fetchone()[0] == "published"


def test_site_signup_posts_to_buttondown(conn, pub, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from lettercenter import site

    html = (site.build(conn, pub) / "index.html").read_text(encoding="utf-8")
    assert 'action="https://buttondown.com/api/emails/embed-subscribe/powerstationweekly"' in html
    assert 'name="embed" value="1"' in html and 'name="email"' in html
    bare = replace(pub, email={})
    assert "Signups open soon" in (site.build(conn, bare) / "index.html").read_text(encoding="utf-8")


def test_attach_domain_adds_once(monkeypatch):
    import io

    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "tok")
    calls = []

    def fake(req, timeout=0):
        calls.append(req.get_method())
        body = {"result": [{"name": "already.com"}]} if req.get_method() == "GET" else {"result": {"status": "pending"}}
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(deploy.urllib.request, "urlopen", fake)
    assert deploy.attach_domain("p", "already.com") == {"ok": True, "status": "already connected"}
    assert deploy.attach_domain("p", "powerstationweekly.com") == {"ok": True, "status": "pending"}
    assert calls == ["GET", "GET", "POST"]


def test_ensure_project_creates_only_when_missing(monkeypatch):
    import io

    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "tok")
    existing, calls = {"have"}, []

    def fake(req, timeout=0):
        calls.append((req.get_method(), req.full_url.rsplit("/projects", 1)[1]))
        name = req.full_url.rsplit("/", 1)[1]
        if req.get_method() == "GET" and name not in existing:
            raise urllib.error.HTTPError(req.full_url, 404, "not found", {}, io.BytesIO(b"{}"))
        return io.BytesIO(b'{"result": {}}')

    monkeypatch.setattr(deploy.urllib.request, "urlopen", fake)
    assert deploy.ensure_project("have") == {"ok": True}
    assert deploy.ensure_project("new") == {"ok": True, "created": True}
    assert calls == [("GET", "/have"), ("GET", "/new"), ("POST", "")]


def test_api_requires_token(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    server, url, token = app.serve(db_path=str(tmp_path / "t.db"))
    try:
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(url + "api/state")
        assert err.value.code == 403
        req = urllib.request.Request(url + "api/state", headers={"X-LC-Token": token})
        data = json.loads(urllib.request.urlopen(req).read())
        assert data["pub"]["slug"] == "power-station-weekly"
        assert token.encode() in urllib.request.urlopen(url).read()
    finally:
        server.shutdown()
