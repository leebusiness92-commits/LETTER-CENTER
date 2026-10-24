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
    pub = replace(pub, email={"provider": "file"})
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


class FakeButtondown:
    """Stands in for api.buttondown.com: records calls, returns canned replies."""

    def __init__(self, create_status="draft", fail_on=None):
        self.calls, self.create_status, self.fail_on = [], create_status, fail_on

    def __call__(self, req, timeout=0):
        import io

        method, path = req.get_method(), req.full_url.split("/v1", 1)[1]
        self.calls.append((method, path, json.loads(req.data) if req.data else None))
        if self.fail_on == method:
            raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, io.BytesIO(b'{"detail":"nope"}'))
        if method == "GET":
            return io.BytesIO(b'{"count": 3}')
        if method == "POST":
            return io.BytesIO(json.dumps({"id": "em_1", "status": self.create_status}).encode())
        return io.BytesIO(b'{"id": "em_1", "status": "about_to_send"}')


def test_buttondown_creates_draft_then_sends(pub, monkeypatch):
    from lettercenter import newsletter

    fake = FakeButtondown()
    monkeypatch.setattr(newsletter.urllib.request, "urlopen", fake)
    ref = newsletter.ButtondownProvider("key").send_issue(pub, "Subject", "<p>Hi</p>")
    assert ref == "buttondown:em_1 (sending)"
    assert [(m, p) for m, p, _ in fake.calls] == [("POST", "/emails"), ("PATCH", "/emails/em_1")]
    assert fake.calls[0][2]["status"] == "draft" and fake.calls[1][2] == {"status": "about_to_send"}


def test_buttondown_draft_only_and_safety(pub, monkeypatch):
    from lettercenter import newsletter

    fake = FakeButtondown()
    monkeypatch.setattr(newsletter.urllib.request, "urlopen", fake)
    drafts = replace(pub, email={**pub.email, "send": False})
    assert newsletter.ButtondownProvider("key").send_issue(drafts, "S", "<p>x</p>").endswith("(draft, send it from Buttondown)")
    assert [m for m, _, _ in fake.calls] == ["POST"]
    monkeypatch.setattr(newsletter.urllib.request, "urlopen", FakeButtondown(create_status="sent"))
    with pytest.raises(RuntimeError, match="not a draft"):
        newsletter.ButtondownProvider("key").send_issue(pub, "S", "<p>x</p>")
    with pytest.raises(RuntimeError, match="BUTTONDOWN_API_KEY"):
        newsletter.ButtondownProvider("").send_issue(pub, "S", "<p>x</p>")


def test_failed_send_keeps_articles_for_next_issue(conn, pub, monkeypatch):
    from lettercenter import newsletter, pipeline

    monkeypatch.setenv("BUTTONDOWN_API_KEY", "key")
    monkeypatch.setattr(newsletter.urllib.request, "urlopen", FakeButtondown(fail_on="POST"))
    slug = writer_job.import_article(conn, pub, add_job(conn, pub), writer_output())
    pipeline.publish_one(conn, pub.slug, slug)
    res = app.send_newsletter(conn, pub)
    assert res["ok"] is False and "wasn't sent" in res["reason"]
    assert conn.execute("SELECT COUNT(*) FROM issues").fetchone()[0] == 0
    assert newsletter.build_issue(conn, pub) is not None


def test_newsletter_checkbox_says_who_gets_it(pub):
    assert app.newsletter_label(pub, 3) == "Email 3 subscribers"
    assert app.newsletter_label(pub, 1) == "Email 1 subscriber"
    assert app.newsletter_label(replace(pub, email={**pub.email, "send": False}), 3) == "Newsletter draft in Buttondown"
    assert app.newsletter_label(replace(pub, email={"provider": "file"}), 0) == "Newsletter (saved as a file)"


def test_site_pages_and_analytics(conn, pub, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from lettercenter import site

    pub = replace(pub, email={k: v for k, v in pub.email.items() if k != "contact"}, analytics={})
    out = site.build(conn, pub)
    for slug in ("about", "contact", "privacy"):
        assert (out / slug / "index.html").exists()
        assert f"/{slug}/</loc>" in (out / "sitemap.xml").read_text(encoding="utf-8")
    missing = (out / "404.html").read_text(encoding="utf-8")
    assert "Page not found" in missing and 'content="noindex"' in missing and "canonical" not in missing
    privacy = (out / "privacy" / "index.html").read_text(encoding="utf-8")
    assert "Buttondown" in privacy and "don't run visitor analytics" in privacy
    assert "cloudflareinsights" not in (out / "index.html").read_text(encoding="utf-8")
    assert "Reply to any issue" not in privacy and "reply to any issue" in (out / "contact" / "index.html").read_text(encoding="utf-8")

    tracked = replace(pub, analytics={"cloudflare_token": "abc123"}, email={**pub.email, "contact": "hello@example.com"})
    out = site.build(conn, tracked)
    assert 'data-cf-beacon=\'{"token": "abc123"}\'' in (out / "index.html").read_text(encoding="utf-8")
    assert "Cloudflare Web Analytics" in (out / "privacy" / "index.html").read_text(encoding="utf-8")
    assert "mailto:hello@example.com" in (out / "contact" / "index.html").read_text(encoding="utf-8")

    auto = site.build(conn, replace(pub, analytics={"cloudflare_auto": True}))
    assert "Cloudflare Web Analytics" in (auto / "privacy" / "index.html").read_text(encoding="utf-8")
    assert "cloudflareinsights" not in (auto / "index.html").read_text(encoding="utf-8")  # Cloudflare injects it


def test_social_links_in_footer_and_structured_data(conn, pub, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from lettercenter import site

    home = (site.build(conn, pub) / "index.html").read_text(encoding="utf-8")
    assert 'href="https://www.pinterest.com/powerstationweekly/" rel="me noopener"' in home and ">YouTube</a>" in home
    data = json.loads(home.split('<script type="application/ld+json">')[1].split("</script>")[0])
    assert data["@type"] == "Organization" and "https://www.youtube.com/@powerstationweekly" in data["sameAs"]
    bare = (site.build(conn, replace(pub, social={})) / "index.html").read_text(encoding="utf-8")
    assert "Follow us" not in bare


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
