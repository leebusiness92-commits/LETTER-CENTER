"""The Letter Center app: a local JSON API plus the UI files, served only to this computer.

desktop.py opens it in its own window. Every API call must carry the per-launch token, so
other pages or programs on this machine can't drive it.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import markdown

from . import affiliate_inbox, affiliates, analytics, autopilot, checker, db, deploy, newsletter, pipeline, publishing, records, studio, writer_job
from .config import list_publications, load_network
from .controller import metrics

log = logging.getLogger(__name__)

UI_FILES = {"/": ("index.html", "text/html"), "/app.css": ("app.css", "text/css"), "/app.js": ("app.js", "text/javascript"),
            "/icon.png": ("icon.png", "image/png")}
STUDIO_TYPES = {".png": "image/png", ".mp4": "video/mp4"}

_domain_cache: dict[str, bool | None] = {}


# ---------- reading ----------

def publications():
    pubs = list_publications()
    return [p for p in pubs if p.status == "active"] or pubs


def get_pub(slug: str | None):
    pubs = publications()
    for p in pubs:
        if p.slug == slug:
            return p
    if not pubs:
        raise LookupError("No publications configured.")
    return pubs[0]


def domain_registered(domain: str) -> bool | None:
    """Ask the .com registry (RDAP) once per launch whether the domain is registered."""
    if not domain or not domain.endswith(".com"):
        return None
    if domain not in _domain_cache:
        _domain_cache[domain] = None

        def check():
            try:
                urllib.request.urlopen(f"https://rdap.verisign.com/com/v1/domain/{domain}", timeout=8)
                _domain_cache[domain] = True
            except urllib.error.HTTPError as e:
                _domain_cache[domain] = False if e.code == 404 else None
            except OSError:
                _domain_cache[domain] = None

        threading.Thread(target=check, daemon=True).start()
    return _domain_cache[domain]


_subs_cache: dict[str, tuple[float, int | None]] = {}


def buttondown_subscribers(pub) -> int | None:
    """Confirmed subscribers from Buttondown (cached a minute); None if not using Buttondown."""
    if pub.email.get("provider") != "buttondown" or not os.environ.get("BUTTONDOWN_API_KEY"):
        return None
    at, count = _subs_cache.get(pub.slug, (0.0, None))
    if time.time() - at > 60:
        try:
            count = newsletter.ButtondownProvider().subscriber_count()
        except RuntimeError:
            log.warning("couldn't read the Buttondown subscriber count")
        _subs_cache[pub.slug] = (time.time(), count)
    return count


def launch_steps(pub) -> list[dict]:
    net = load_network()
    steps = []
    if pub.domain:
        steps.append({"label": f"Buy {pub.domain}", "done": domain_registered(pub.domain) is True})
    steps.append({"label": "Connect Cloudflare Pages", "done": deploy.configured()})
    steps.append({"label": "Add the signup form key", "done": bool(net.get("web3forms_access_key") or pub.email.get("signup_url"))})
    steps.append({"label": "Add affiliate links", "done": bool(pub.monetization.get("affiliates"))})
    return steps


def state(conn, pub) -> dict:
    m = metrics(conn, pub)
    subs = buttondown_subscribers(pub)
    arts = [dict(r) for r in conn.execute(
        "SELECT slug, title, status, factcheck_json, published_at, created_at FROM articles WHERE publication=? ORDER BY created_at DESC",
        (pub.slug,),
    )]
    labels = {"needs_review": "Ready for you", "approved": "Approved, not published", "draft": "Writer is revising",
              "blocked": "Blocked by fact-check", "checking": "Checker is reviewing", "held": "Failed the check twice",
              "unpublished": "Unpublished"}
    by = {r["slug"]: r["source"] for r in conn.execute(
        "SELECT json_extract(meta_json, '$.slug') AS slug, source FROM events WHERE publication=? AND kind='article_published'",
        (pub.slug,))}
    running_check = checker.running(conn)

    def item(a):
        issues = len(json.loads(a["factcheck_json"] or "{}").get("issues", []))
        label = labels.get(a["status"], a["status"])
        if a["status"] == "needs_review" and issues:
            label = f"{issues} open issue{'s' if issues > 1 else ''}"
        if a["status"] == "published":
            label = "Published by autopilot" if by.get(a["slug"]) == "autopilot" else "Published by you"
        if a["status"] == "checking" and running_check and running_check["article_slug"] == a["slug"]:
            label = running_check["step"] or label
        return {"slug": a["slug"], "title": a["title"], "status": a["status"], "label": label}

    job = writer_job.current(conn, pub.slug)
    in_progress = [item(a) for a in arts if a["status"] in ("draft", "blocked")]
    stalled_topic = None
    if job and job["status"] == "failed" and job["kind"] == "write":
        stalled_topic = job["topic_id"]
        in_progress.insert(0, {"slug": None, "title": job["title"], "status": "failed", "label": "Writer stopped",
                               "topic_id": job["topic_id"]})
    ideas = [dict(r) for r in conn.execute(
        "SELECT id, title, summary, score FROM topics WHERE publication=? AND status='new' ORDER BY score DESC", (pub.slug,)
    ) if r["id"] != stalled_topic]
    return {
        "pubs": [{"slug": p.slug, "name": p.name} for p in publications()],
        "pub": {"slug": pub.slug, "name": pub.name, "domain": pub.domain},
        "totals": {"subscribers": subs if subs is not None else m.subscribers, "spent": m.cost, "earned": m.revenue},
        "review": [item(a) for a in arts if a["status"] in ("needs_review", "approved")],
        "checking": [item(a) for a in arts if a["status"] == "checking"],
        "held": [item(a) for a in arts if a["status"] == "held"],
        "in_progress": in_progress,
        "ideas": ideas,
        "live": [item(a) for a in arts if a["status"] in ("published", "unpublished")],
        "writer": job,
        "autopilot": autopilot_state(conn, pub),
        "launch": launch_steps(pub),
        "channels": channels(pub, subs),
    }


def autopilot_state(conn, pub) -> dict:
    s = autopilot.settings(conn, pub)
    days = [d.capitalize() for d in s["draft_days"].split(",")]
    return {
        "enabled": s["enabled"] == "1",
        "draft_days": " and ".join(days),
        "newsletter": f"{s['newsletter_day'].capitalize()}, {int(s['newsletter_hour']) % 12 or 12} "
                      f"{'AM' if int(s['newsletter_hour']) < 12 else 'PM'}",
        "this_week": autopilot.published_this_week(conn, pub),
        "cap": int(s["weekly_cap"]),
        "paused_until": (lambda t: t.strftime("%a %I:%M %p").replace(" 0", " ") if t else None)(autopilot.paused(conn, pub)),
        "queued": len(autopilot.queue(conn, pub)),
        "recent": autopilot.recent(conn, pub, 6),
    }


def newsletter_label(pub, subs: int | None) -> str:
    if pub.email.get("provider") != "buttondown":
        return "Newsletter (saved as a file)"
    if not pub.email.get("send", True):
        return "Newsletter draft in Buttondown"
    if subs is None:
        return "Email the newsletter"
    return f"Email {subs} subscriber{'' if subs == 1 else 's'}"


def channels(pub, subs: int | None = None) -> list[dict]:
    out = [{"id": "site", "label": pub.domain or "Your site", "on": True},
           {"id": "newsletter", "label": newsletter_label(pub, subs), "on": True}]
    for c in pub.distribution.get("communities", []):
        out.append({"id": f"reddit:{c}", "label": f"Reddit, {c}", "on": True, "manual": True})
    names = {"youtube-shorts": "YouTube Shorts", "x": "X", "linkedin": "LinkedIn", "tiktok": "TikTok"}
    for ch in pub.distribution.get("channels", []):
        if ch not in ("reddit", "facebook-groups"):
            out.append({"id": ch, "label": names.get(ch, ch.replace("-", " ").capitalize()), "on": True, "manual": True})
    return out


def safe_html(body_md: str) -> str:
    """Render article markdown without any raw HTML, and keep only http(s) links."""
    html = markdown.markdown(body_md.replace("&", "&amp;").replace("<", "&lt;"), extensions=["tables"])
    return re.sub(r'href="(?!https?://)[^"]*"', 'href="#"', html)


def article(conn, pub, slug: str) -> dict:
    row = conn.execute("SELECT * FROM articles WHERE publication=? AND slug=?", (pub.slug, slug)).fetchone()
    if not row:
        raise LookupError("Article not found.")
    a = dict(row)
    sources = json.loads(a["sources_json"] or "[]")
    check = json.loads(a["factcheck_json"] or "{}")
    seo = json.loads(a["seo_json"] or "{}")
    posts = json.loads(a["distribution_json"] or "{}").get("posts", [])
    body = a["body_md"]
    return {
        "slug": a["slug"], "title": a["title"], "status": a["status"], "meta_description": a["meta_description"],
        "words": len(body.split()), "sources": sources, "factcheck": check, "faq": seo.get("faq", []),
        "posts": posts, "html": safe_html(body), "markdown": body, "published_at": a["published_at"],
        "affiliate_links": bool(affiliates.active_links(conn, pub)),
        "check": checker.latest(conn, pub.slug, slug),
        "check_attempts": checker.attempts(conn, pub.slug, slug),
    }


# ---------- actions ----------

publish = publishing.publish
send_newsletter = publishing.send_newsletter


class Handler(BaseHTTPRequestHandler):
    server_version = "LetterCenter"
    token = ""
    db_path: str | None = None

    def log_message(self, fmt, *args):  # keep the console quiet
        log.debug(fmt, *args)

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or ctype.endswith("json") else ""))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data).encode("utf-8"), "application/json")

    def _authorized(self) -> bool:
        return secrets.compare_digest(self.headers.get("X-LC-Token", ""), self.token)

    def _studio_file(self, url):
        """Studio images and videos for <img>/<video> tags, which can't send headers: token in the query."""
        q = parse_qs(url.query)
        if not secrets.compare_digest((q.get("t") or [""])[0], self.token):
            return self._send(403, b"Not allowed", "text/plain")
        path = studio.file_path(unquote(url.path.removeprefix("/files/studio/")))
        if not path or path.suffix.lower() not in STUDIO_TYPES:
            return self._send(404, b"Not found", "text/plain")
        data = path.read_bytes()
        ctype = STUDIO_TYPES[path.suffix.lower()]
        rng = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
        if rng and (rng.group(1) or rng.group(2)):           # video seeking
            start = int(rng.group(1)) if rng.group(1) else max(0, len(data) - int(rng.group(2)))
            end = min(int(rng.group(2)), len(data) - 1) if rng.group(1) and rng.group(2) else len(data) - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            body = data[start:end + 1]
        else:
            self.send_response(200)
            body = data
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in UI_FILES:
            name, ctype = UI_FILES[url.path]
            data = resources.files("lettercenter").joinpath("app_ui", name).read_bytes()
            if name == "index.html":
                data = data.replace(b"__LC_TOKEN__", self.token.encode())
            return self._send(200, data, ctype)
        if url.path.startswith("/files/studio/"):
            return self._studio_file(url)
        if not url.path.startswith("/api/"):
            return self._send(404, b"Not found", "text/plain")
        if not self._authorized():
            return self._json({"error": "Not allowed."}, 403)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        conn = db.connect(self.db_path)
        try:
            pub = get_pub(q.get("pub"))
            if url.path == "/api/state":
                return self._json(state(conn, pub))
            if url.path == "/api/article":
                return self._json(article(conn, pub, q.get("slug", "")))
            if url.path == "/api/affiliates":
                return self._json(affiliates_state(conn, pub))
            if url.path == "/api/studio":
                return self._json(studio_state(conn, pub, self.token))
            if url.path == "/api/hub":
                from . import hub
                return self._json(hub.status(conn))
            if url.path == "/api/visitors":
                v = dict(analytics.visitors(pub, fresh=q.get("fresh") == "1"))
                v["titles"] = {f"/{r['slug']}/": r["title"] for r in conn.execute(
                    "SELECT slug, title FROM articles WHERE publication=?", (pub.slug,))}
                return self._json(v)
            return self._json({"error": "Unknown request."}, 404)
        except LookupError as exc:
            return self._json({"error": str(exc)}, 404)
        finally:
            conn.close()

    def do_POST(self):
        url = urlparse(self.path)
        if not url.path.startswith("/api/") or not self._authorized():
            return self._json({"error": "Not allowed."}, 403)
        length = min(int(self.headers.get("Content-Length") or 0), 100_000)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json({"error": "Bad request."}, 400)
        conn = db.connect(self.db_path)
        try:
            pub = get_pub(body.get("pub"))
            action = url.path.removeprefix("/api/")
            if action == "approve":
                ok = pipeline.approve(conn, pub.slug, body.get("slug", ""))
                return self._json({"ok": ok})
            if action == "publish":
                return self._json(publish(conn, pub, body.get("slug", ""), list(body.get("targets") or [])))
            if action == "write":
                return self._json({"job": writer_job.start_write(conn, pub, body.get("topic_id"), self.db_path)})
            if action == "request-changes":
                note = str(body.get("note") or "").strip()
                if not note:
                    return self._json({"error": "Say what should change."}, 400)
                return self._json({"job": writer_job.start_revise(conn, pub, body.get("slug", ""), note[:2000], self.db_path)})
            if action == "new-idea":
                title = str(body.get("title") or "").strip()[:200]
                if not title:
                    return self._json({"error": "Give the article a topic."}, 400)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO topics (publication, title, summary, score, created_at) VALUES (?,?,?,?,?)",
                    (pub.slug, title, str(body.get("angle") or "")[:500], 100, db.now()),
                )
                conn.commit()
                topic = conn.execute("SELECT id FROM topics WHERE publication=? AND title=?", (pub.slug, title)).fetchone()
                job = writer_job.start_write(conn, pub, topic["id"], self.db_path) if body.get("write") else None
                return self._json({"topic_id": topic["id"], "created": cur.rowcount > 0, "job": job})
            if action == "unpublish":
                return self._json(publishing.unpublish(conn, pub, body.get("slug", "")))
            if action == "check":
                slug = body.get("slug", "")
                return self._json({"check": checker.start(conn, pub, slug, self.db_path,
                                                          on_done=autopilot.after_check if autopilot.enabled(conn, pub) else None)})
            if action == "autopilot":
                autopilot.set_setting(conn, pub, "enabled", "1" if body.get("enabled") else "0")
                autopilot.note(conn, pub, "switched_on" if body.get("enabled") else "switched_off")
                records.sync_async(conn, "autopilot " + ("on" if body.get("enabled") else "off"))
                return self._json(autopilot_state(conn, pub))
            if action == "studio/make":
                return self._json({"run": studio.start(conn, pub, body.get("slug", ""), self.db_path)})
            if action == "studio/posted":
                studio.mark_posted(conn, pub, int(body.get("id") or 0), bool(body.get("posted", True)))
                records.sync_async(conn, "studio post marked")
                return self._json(studio_state(conn, pub, self.token))
            if action == "studio/reveal":
                item = next((i for i in studio.items(conn, pub) if i["id"] == int(body.get("id") or 0)), None)
                path = studio.file_path(item["path"]) if item else None
                if not path:
                    return self._json({"error": "File not found."}, 404)
                if sys.platform == "win32":
                    subprocess.Popen(["explorer", "/select,", str(path)])
                return self._json({"ok": True})
            if action == "affiliates/save":
                saved = affiliates.save(conn, pub, body.get("program") or {})
                records.sync_async(conn, f"affiliate {saved['name']}")
                return self._json(saved)
            if action == "affiliates/check-inbox":
                autopilot.check_affiliate_inbox(conn, pub)
                return self._json(affiliates_state(conn, pub))
            if action == "affiliates/seen":
                affiliate_inbox.mark_seen(conn, pub)
                return self._json(affiliates_state(conn, pub))
            if action == "affiliates/commission":
                affiliates.record_commission(conn, pub, str(body.get("program") or "Other"),
                                             float(body.get("amount") or 0), str(body.get("note") or ""))
                records.sync_async(conn, "commission")
                return self._json(affiliates_state(conn, pub))
            if action == "hub/pair-code":
                from . import hub
                return self._json({**hub.status(conn), "code": hub.new_code(conn), "minutes": hub.CODE_MINUTES})
            if action == "hub/unpair":
                from . import hub
                hub.unpair(conn, int(body.get("id") or 0))
                return self._json(hub.status(conn))
            if action == "open":
                link = str(body.get("url") or "")
                if link.startswith(("https://", "http://")):
                    webbrowser.open(link)
                    return self._json({"ok": True})
                if link == "site":
                    index = Path("build") / pub.slug / "index.html"
                    if index.exists():
                        os.startfile(index.resolve()) if hasattr(os, "startfile") else webbrowser.open(index.resolve().as_uri())
                        return self._json({"ok": True})
                    return self._json({"error": "Publish an article first to build the site."}, 404)
                return self._json({"error": "Only web links can be opened."}, 400)
            return self._json({"error": "Unknown request."}, 404)
        except (LookupError, RuntimeError, ValueError) as exc:
            return self._json({"error": str(exc)}, 409)
        finally:
            conn.close()


def studio_state(conn, pub, token: str) -> dict:
    by_slug: dict[str, list] = {}
    for it in studio.items(conn, pub):
        extra = json.loads(it.pop("extra_json") or "{}")
        it.update(extra)
        it["url"] = f"/files/studio/{quote(it['path'])}?t={token}"
        by_slug.setdefault(it["slug"], []).append(it)
    live = [dict(r) for r in conn.execute(
        "SELECT slug, title, published_at FROM articles WHERE publication=? AND status='published' ORDER BY published_at DESC",
        (pub.slug,))]
    for a in live:
        a["items"] = by_slug.get(a["slug"], [])
        a["run"] = studio.latest_run(conn, pub, a["slug"])
    return {"articles": live, "busy": studio.running(conn), "pinterest": pub.social.get("pinterest", ""),
            "youtube": pub.social.get("youtube", "")}


def affiliates_state(conn, pub) -> dict:
    progs = affiliates.programs(conn, pub)
    men = affiliates.mentions(conn, pub)
    earned = affiliates.earnings(conn, pub)
    for p in progs:
        p["mentions"] = men["programs"].get(p["name"], {"total": 0, "articles": []})
        p["earned"] = earned.get(p["name"], 0.0)
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    month_total = conn.execute(
        "SELECT COALESCE(SUM(amount_usd),0) FROM revenue WHERE publication=? AND stream='affiliate' AND substr(occurred_at,1,7)=?",
        (pub.slug, month)).fetchone()[0]
    return {
        "programs": progs,
        "unclaimed": men["unclaimed"],
        "earned_month": month_total,
        "approved": sum(1 for p in progs if p["status"] == "approved"),
        "site": pub.domain,
        "contact": pub.email.get("contact", ""),
        "inbox": affiliate_inbox.updates(conn, pub),
        "inbox_unseen": sum(1 for u in affiliate_inbox.updates(conn, pub) if not u["seen"] and u["outcome"] != "account"),
    }


def serve(port: int = 0, db_path: str | None = None) -> tuple[ThreadingHTTPServer, str, str]:
    """Start the server on 127.0.0.1 in a background thread. Returns (server, url, token)."""
    token = secrets.token_urlsafe(24)
    handler = type("LCHandler", (Handler,), {"token": token, "db_path": db_path})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True, name="lc-server").start()
    startup(db_path)
    return server, f"http://127.0.0.1:{server.server_address[1]}/", token


def startup(db_path: str | None = None) -> None:
    """Shared by the desktop app and the phone hub."""
    conn = db.connect(db_path)
    writer_job.recover(conn, {p.slug: p for p in list_publications()})
    autopilot.register()  # app-started writer jobs flow into the checker when autopilot is on
    conn.close()
