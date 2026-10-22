"""Weekly newsletter: assemble an issue from new articles and send it through a provider."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Protocol

from . import db
from .config import Publication


class EmailProvider(Protocol):
    def send_issue(self, pub: Publication, subject: str, html: str) -> str:
        """Send (or schedule) an issue to the whole list. Returns a provider reference."""


class FileProvider:
    """Writes issues to outbox/ for review. Default until a real provider is configured."""

    def __init__(self, root: Path = Path("outbox")):
        self.root = root

    def send_issue(self, pub: Publication, subject: str, html: str) -> str:
        folder = self.root / pub.slug
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{datetime.now(timezone.utc):%Y-%m-%d}.html"
        path.write_text(f"<!-- Subject: {escape(subject)} -->\n{html}", encoding="utf-8")
        return str(path)


class ButtondownProvider:
    """Sends issues through Buttondown (API key in BUTTONDOWN_API_KEY).

    Each issue is created as a draft and confirmed to be one. It is only sent, by moving the
    draft to about_to_send, when the publication's `email.send` is true (the default);
    otherwise it waits in Buttondown for the owner to send by hand.
    """

    API = "https://api.buttondown.com/v1"

    def __init__(self, key: str | None = None):
        self.key = key if key is not None else os.environ.get("BUTTONDOWN_API_KEY", "")

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        if not self.key:
            raise RuntimeError("Add BUTTONDOWN_API_KEY to .env to send through Buttondown.")
        req = urllib.request.Request(
            self.API + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Token {self.key}", "Content-Type": "application/json"},
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Buttondown said {exc.code}: {exc.read().decode(errors='replace')[:200]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Couldn't reach Buttondown: {exc.reason}") from exc
        return json.loads(raw) if raw else {}

    def subscriber_count(self) -> int:
        return int(self._call("GET", "/subscribers?type=regular").get("count") or 0)

    def send_issue(self, pub: Publication, subject: str, html: str) -> str:
        email = self._call("POST", "/emails", {
            "subject": subject,
            "body": "<!-- buttondown-editor-mode: fancy -->\n" + html,
            "status": "draft",
        })
        if email.get("status") != "draft":
            raise RuntimeError(f"Buttondown created the issue as '{email.get('status')}', not a draft; check it in Buttondown.")
        if not pub.email.get("send", True):
            return f"buttondown:{email['id']} (draft, send it from Buttondown)"
        self._call("PATCH", f"/emails/{email['id']}", {"status": "about_to_send"})
        return f"buttondown:{email['id']} (sending)"


PROVIDERS = {"file": FileProvider, "buttondown": ButtondownProvider}


def get_provider(pub: Publication) -> EmailProvider:
    name = pub.email.get("provider", "file")
    if name not in PROVIDERS:
        raise NotImplementedError(f"Email provider '{name}' has no adapter yet; use 'file'.")
    return PROVIDERS[name]()


def build_issue(conn, pub: Publication) -> dict | None:
    sent_ids: set[int] = set()
    for row in conn.execute("SELECT article_ids FROM issues WHERE publication=?", (pub.slug,)):
        sent_ids.update(json.loads(row["article_ids"]))
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM articles WHERE publication=? AND status='published' ORDER BY published_at DESC",
            (pub.slug,),
        )
        if r["id"] not in sent_ids
    ]
    if not rows:
        return None

    base = f"https://{pub.domain}" if pub.domain else ""
    color = pub.brand.get("primary_color", "#2f5bea")
    blocks = []
    for a in rows:
        blurb = json.loads(a["seo_json"] or "{}").get("newsletter_blurb") or a["meta_description"] or ""
        # utm tags let the dashboard attribute clicks to the newsletter
        link = f"{base}/{a['slug']}/?utm_source=newsletter&utm_medium=email"
        blocks.append(
            f'<h2 style="font-size:20px;margin:24px 0 6px"><a href="{link}" style="color:{color}">{escape(a["title"])}</a></h2>'
            f'<p style="margin:0">{escape(blurb)}</p>'
        )
    subject = f"{pub.name}: {rows[0]['title']}" + (f" (+{len(rows) - 1} more)" if len(rows) > 1 else "")
    html = (
        f'<div style="max-width:600px;margin:0 auto;font:16px/1.6 sans-serif;color:#1d1f24">'
        f'<p style="font-weight:800;font-size:18px;color:{color}">{escape(pub.name)}</p>'
        + "".join(blocks)
        + f'<hr style="margin-top:32px"><p style="font-size:12px;color:#666">{escape(pub.monetization.get("disclosure", ""))}</p>'
        "</div>"
    )
    cur = conn.execute(
        "INSERT INTO issues (publication, subject, body_html, article_ids, created_at) VALUES (?,?,?,?,?)",
        (pub.slug, subject, html, json.dumps([a["id"] for a in rows]), db.now()),
    )
    conn.commit()
    return {"id": cur.lastrowid, "subject": subject, "html": html, "articles": len(rows)}


def send(conn, pub: Publication, issue: dict, provider: EmailProvider | None = None) -> str:
    ref = (provider or get_provider(pub)).send_issue(pub, issue["subject"], issue["html"])
    conn.execute("UPDATE issues SET status='sent', sent_at=? WHERE id=?", (db.now(), issue["id"]))
    conn.commit()
    db.record_event(conn, pub.slug, "issue_sent", meta_ref=ref)
    return ref
