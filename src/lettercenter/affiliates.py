"""Affiliate programs: status, links, keywords to auto-link, mentions and earnings."""

from __future__ import annotations

import json
import re

from . import db
from .config import Publication

SCHEMA = """
CREATE TABLE IF NOT EXISTS affiliate_programs (
    id INTEGER PRIMARY KEY,
    publication TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_applied',   -- not_applied | applied | approved | rejected
    commission TEXT DEFAULT '',
    link TEXT DEFAULT '',
    keywords TEXT DEFAULT '[]',                   -- JSON list of words linked in articles
    program_url TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    UNIQUE(publication, name)
);
"""
STATUSES = ("not_applied", "applied", "approved", "rejected")

# Programs a power-station publication starts with. Commission is left blank until the
# program's own terms are confirmed; program_url only where it was verified.
STARTERS = {
    "power-station-weekly": [
        ("Jackery", ["Jackery"], ""),
        ("Anker SOLIX", ["Anker SOLIX", "Anker"], "https://ankersolix.com/become-an-affiliate"),
        ("EcoFlow", ["EcoFlow"], ""),
        ("Amazon Associates", [], "https://affiliate-program.amazon.com/"),
    ]
}
# Brands worth a program if articles keep mentioning them.
WATCH_BRANDS = [("Jackery", "Jackery"), ("Anker", "Anker"), ("EcoFlow", "EcoFlow"), ("Bluetti", "Bluetti"),
                ("Goal Zero", "Goal Zero"), ("Generac", "Generac"), ("Honda", "Honda"), ("Champion", "Champion"),
                ("Westinghouse", "Westinghouse"), ("Tesla Powerwall", "Powerwall"), ("Enphase", "Enphase"),
                ("Renogy", "Renogy"), ("DJI Power", "DJI Power")]  # (label, word counted)

_LINK = re.compile(r"\[[^\]]*\]\([^)]*\)")


def ensure(conn, pub: Publication) -> None:
    conn.executescript(SCHEMA)
    for name, keywords, url in STARTERS.get(pub.slug, []):
        conn.execute(
            "INSERT OR IGNORE INTO affiliate_programs (publication, name, keywords, program_url, updated_at) VALUES (?,?,?,?,?)",
            (pub.slug, name, json.dumps(keywords), url, db.now()),
        )
    conn.commit()


def programs(conn, pub: Publication) -> list[dict]:
    ensure(conn, pub)
    rows = [dict(r) for r in conn.execute("SELECT * FROM affiliate_programs WHERE publication=? ORDER BY id", (pub.slug,))]
    for r in rows:
        r["keywords"] = json.loads(r["keywords"] or "[]")
    return rows


def save(conn, pub: Publication, data: dict) -> dict:
    ensure(conn, pub)
    name = str(data.get("name") or "").strip()[:80]
    if not name:
        raise ValueError("Give the program a name.")
    status = data.get("status") or "not_applied"
    if status not in STATUSES:
        raise ValueError("Unknown status.")
    link = str(data.get("link") or "").strip()
    if link and not link.startswith("https://"):
        raise ValueError("Affiliate links must start with https://")
    keywords = [k.strip()[:60] for k in data.get("keywords") or [] if str(k).strip()][:12]
    conn.execute(
        """INSERT INTO affiliate_programs (publication, name, status, commission, link, keywords, program_url, notes, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(publication, name) DO UPDATE SET status=excluded.status, commission=excluded.commission,
             link=excluded.link, keywords=excluded.keywords, program_url=excluded.program_url,
             notes=excluded.notes, updated_at=excluded.updated_at""",
        (pub.slug, name, status, str(data.get("commission") or "")[:80], link, json.dumps(keywords),
         str(data.get("program_url") or "")[:300], str(data.get("notes") or "")[:1000], db.now()),
    )
    conn.commit()
    return next(p for p in programs(conn, pub) if p["name"] == name)


def active_links(conn, pub: Publication) -> list[tuple[str, str]]:
    """(keyword, url) pairs to link: approved programs with a link, plus any in the publication config."""
    out = [(a["name"], a["url"]) for a in pub.monetization.get("affiliates", [])]
    if conn is not None:
        for p in programs(conn, pub):
            if p["status"] == "approved" and p["link"]:
                out += [(k, p["link"]) for k in (p["keywords"] or [p["name"]])]
    return out


def link_body(body_md: str, links: list[tuple[str, str]]) -> tuple[str, bool]:
    """Link the first mention of each keyword, never inside an existing markdown link."""
    used = False
    for word, url in links:
        pattern = re.compile(rf"(?<![\w]){re.escape(word)}(?![\w])")
        pos = 0
        while (m := pattern.search(body_md, pos)):
            if any(l.start() <= m.start() < l.end() for l in _LINK.finditer(body_md)):
                pos = m.end()
                continue
            body_md = body_md[: m.start()] + f"[{m.group(0)}]({url})" + body_md[m.end():]
            used = True
            break
    return body_md, used


def mentions(conn, pub: Publication) -> dict:
    """How often each program's keywords and each watched brand appear in live and pending articles."""
    arts = [dict(r) for r in conn.execute(
        "SELECT slug, title, body_md FROM articles WHERE publication=? AND status NOT IN ('unpublished','blocked')", (pub.slug,)
    )]

    def count(word: str, text: str) -> int:
        return len(re.findall(rf"(?<![\w]){re.escape(word)}(?![\w])", text, re.I))

    by_program = {}
    for p in programs(conn, pub):
        words = p["keywords"] or [p["name"]]
        hits = [{"slug": a["slug"], "title": a["title"], "count": max(count(w, a["body_md"]) for w in words)} for a in arts]
        hits = [h for h in hits if h["count"]]
        by_program[p["name"]] = {"total": sum(h["count"] for h in hits), "articles": hits}
    covered = " ".join(" ".join(p["keywords"] or [p["name"]]) for p in programs(conn, pub)).lower()
    watch = []
    for label, word in WATCH_BRANDS:
        if word.lower() in covered:
            continue
        n = sum(count(word, a["body_md"]) for a in arts)
        if n:
            watch.append({"brand": label, "count": n})
    return {"programs": by_program, "unclaimed": sorted(watch, key=lambda w: -w["count"])}


def record_commission(conn, pub: Publication, program: str, amount: float, note: str = "") -> None:
    if amount <= 0:
        raise ValueError("Enter an amount above $0.")
    db.record_revenue(conn, pub.slug, "affiliate", round(amount, 2), f"{program}: {note}".strip(": ")[:300])


def earnings(conn, pub: Publication) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in conn.execute("SELECT detail, amount_usd FROM revenue WHERE publication=? AND stream='affiliate'", (pub.slug,)):
        name = (r["detail"] or "Other").split(":")[0].strip() or "Other"
        out[name] = round(out.get(name, 0) + r["amount_usd"], 2)
    return out
