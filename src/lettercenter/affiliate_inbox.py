"""Affiliate inbox: read approval/decline emails, show them on the Affiliates tab, update program status.

Two ways emails come in:
- Claude (via the Gmail connector) imports them with `lc affiliates inbox-import <file.json>`.
- Letter Center reads them itself over IMAP when GMAIL_ADDRESS and GMAIL_APP_PASSWORD are set (hourly tick).
Only reading: nothing is sent, moved or deleted.
"""

from __future__ import annotations

import email
import imaplib
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

from . import affiliates, db
from .config import Publication

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS affiliate_updates (
    id INTEGER PRIMARY KEY,
    publication TEXT NOT NULL,
    message_id TEXT NOT NULL,
    program TEXT,                       -- matched program name, or NULL
    network TEXT,                       -- CJ, Affiliatly, Impact, Awin, ShareASale...
    outcome TEXT NOT NULL,              -- approved | declined | needs_reply | registered | account | other
    sender TEXT, subject TEXT, snippet TEXT, link TEXT,
    received_at TEXT NOT NULL,
    seen INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE(publication, message_id)
);
"""

NETWORKS = {"cj.com": "CJ", "affiliatly": "Affiliatly", "impact.com": "Impact", "impactradius": "Impact",
            "awin": "Awin", "shareasale": "ShareASale", "rakuten": "Rakuten", "partnerize": "Partnerize",
            "refersion": "Refersion", "goaffpro": "GoAffPro", "uppromote": "UpPromote", "amazon": "Amazon"}
SENDER_HINTS = tuple(NETWORKS) + ("jackery", "ecoflow", "anker", "bluetti", "goalzero", "affiliate", "partner")

# Order matters: a decline mentioning "approval" must not read as approved.
RULES = [
    ("declined", r"\b(declined|not been approved|not approved|unable to approve|rejected|regret to inform|unfortunately)\b"),
    ("needs_reply", r"\b(additional information|more information|please provide|action required|please verify|complete your)\b"),
    ("approved", r"\b(approved|accepted|welcome to the .{0,40}program|you're in|you are in|joined the .{0,30}program|relationship (is )?active)\b"),
    ("registered", r"\b(successfully registered|registration (received|complete)|application (received|submitted)|thanks for applying|pending review)\b"),
    ("account", r"\b(changes made to account|confirm (your )?email|password|payment info|verify your email|security)\b"),
]


def ensure(conn) -> None:
    conn.executescript(SCHEMA)


def classify(subject: str, body: str) -> str:
    text = f"{subject}\n{body}".lower()
    for outcome, pattern in RULES:
        if re.search(pattern, text):
            return outcome
    return "other"


def network_of(sender: str, body: str) -> str | None:
    low = f"{sender} {body}".lower()
    return next((name for key, name in NETWORKS.items() if key in low), None)


def match_program(conn, pub: Publication, sender: str, subject: str, body: str) -> str | None:
    text = f"{sender} {subject} {body}".lower()
    best = None
    for p in affiliates.programs(conn, pub):
        words = [p["name"]] + list(p["keywords"] or [])
        if any(w and w.lower() in text for w in words):
            best = p["name"]
            break
    return best


def record(conn, pub: Publication, msg: dict) -> dict | None:
    """Store one email (dict: id, sender, subject, body, date, link) and update the program's status. None if seen before."""
    ensure(conn)
    affiliates.ensure(conn, pub)
    if conn.execute("SELECT 1 FROM affiliate_updates WHERE publication=? AND message_id=?", (pub.slug, msg["id"])).fetchone():
        return None
    body = msg.get("body") or msg.get("snippet") or ""
    outcome = classify(msg.get("subject") or "", body)
    program = match_program(conn, pub, msg.get("sender") or "", msg.get("subject") or "", body)
    network = network_of(msg.get("sender") or "", body)
    conn.execute("""INSERT INTO affiliate_updates (publication, message_id, program, network, outcome, sender, subject, snippet,
                    link, received_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                 (pub.slug, msg["id"], program, network, outcome, (msg.get("sender") or "")[:200], (msg.get("subject") or "")[:300],
                  re.sub(r"\s+", " ", body)[:400], msg.get("link") or "", msg.get("date") or db.now(), db.now()))
    conn.commit()
    if program:
        _apply_status(conn, pub, program, outcome)
    return {"program": program, "outcome": outcome, "network": network}


def _apply_status(conn, pub: Publication, program: str, outcome: str) -> None:
    """Move a program's status forward from what the email says (never downgrade an approval on a stray notice)."""
    current = next((p for p in affiliates.programs(conn, pub) if p["name"] == program), None)
    if not current:
        return
    new = {"approved": "approved", "declined": "rejected", "registered": "applied", "needs_reply": "applied"}.get(outcome)
    if not new or current["status"] == new:
        return
    if current["status"] == "approved" and new == "applied":
        return
    affiliates.save(conn, pub, {**current, "status": new})


def updates(conn, pub: Publication, limit: int = 30) -> list[dict]:
    ensure(conn)
    return [dict(r) for r in conn.execute(
        "SELECT * FROM affiliate_updates WHERE publication=? ORDER BY received_at DESC LIMIT ?", (pub.slug, limit))]


def mark_seen(conn, pub: Publication) -> None:
    ensure(conn)
    conn.execute("UPDATE affiliate_updates SET seen=1 WHERE publication=?", (pub.slug,))
    conn.commit()


def import_messages(conn, pub: Publication, messages: list[dict]) -> list[dict]:
    """For Claude's Gmail-connector imports: a list of {id, sender, subject, body|snippet, date, link}."""
    out = []
    for m in messages:
        r = record(conn, pub, m)
        if r:
            out.append({**r, "subject": m.get("subject")})
    return out


# ---------- the cloud check's file in GitHub ----------

REPO_FILE = "inbox/affiliate_updates.jsonl"   # one JSON email per line, appended by the scheduled cloud check
# Cloud sessions push to their own claude/... branch; main is checked too in case the file is merged there.
REPO_BRANCHES = ("claude/affiliate-inbox", "main")


def parse_lines(text: str) -> list[dict]:
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if isinstance(m, dict) and m.get("id"):
            out.append(m)
    return out


def import_from_repo(conn, pub: Publication) -> list[dict]:
    """Fetch GitHub and import what the cloud check saved (reads remote branches without touching local files)."""
    if os.environ.get("LC_NO_INBOX") == "1":  # tests
        return []
    import subprocess
    import sys

    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, encoding="utf-8",  # noqa: E731
                                    errors="replace", timeout=60, creationflags=flags)
    found = []
    for branch in REPO_BRANCHES:
        if run("fetch", "-q", "origin", branch).returncode != 0:
            continue                      # the branch doesn't exist yet
        shown = run("show", f"FETCH_HEAD:{REPO_FILE}")
        if shown.returncode == 0:
            found += import_messages(conn, pub, parse_lines(shown.stdout))
    return found


# ---------- IMAP (Letter Center reads the inbox itself) ----------

def imap_configured() -> bool:
    return bool(os.environ.get("GMAIL_ADDRESS") and os.environ.get("GMAIL_APP_PASSWORD"))


def _header(value) -> str:
    try:
        return str(make_header(decode_header(value or "")))
    except Exception:
        return value or ""


def _text(msg: email.message.Message) -> str:
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.get_content_type() == "text/plain" and not part.get_filename():
            payload = part.get_payload(decode=True) or b""
            return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    for part in parts if msg.is_multipart() else [msg]:
        if part.get_content_type() == "text/html":
            html = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", errors="replace")
            return re.sub(r"<[^>]+>", " ", html)
    return ""


def check_imap(conn, pub: Publication, days: int = 30) -> list[dict]:
    """Read recent affiliate emails over IMAP (read-only: the mailbox is opened with readonly=True)."""
    if not imap_configured() or os.environ.get("LC_NO_INBOX") == "1":
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%d-%b-%Y")
    found = []
    box = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=30)
    try:
        box.login(os.environ["GMAIL_ADDRESS"].strip(), os.environ["GMAIL_APP_PASSWORD"].replace(" ", "").strip())
        box.select("INBOX", readonly=True)
        ids: set[bytes] = set()
        for hint in SENDER_HINTS:
            typ, data = box.search(None, "SINCE", since, "FROM", f'"{hint}"')
            if typ == "OK" and data and data[0]:
                ids.update(data[0].split())
        for num in sorted(ids):
            typ, data = box.fetch(num, "(BODY.PEEK[])")
            if typ != "OK" or not data or not isinstance(data[0], tuple):
                continue
            msg = email.message_from_bytes(data[0][1])
            try:
                date = parsedate_to_datetime(msg.get("Date")).astimezone(timezone.utc).isoformat(timespec="seconds")
            except (TypeError, ValueError):
                date = db.now()
            r = record(conn, pub, {"id": (msg.get("Message-ID") or num.decode()).strip(), "sender": _header(msg.get("From")),
                                    "subject": _header(msg.get("Subject")), "body": _text(msg)[:4000], "date": date})
            if r:
                found.append(r)
    finally:
        try:
            box.logout()
        except Exception:
            pass
    return found
