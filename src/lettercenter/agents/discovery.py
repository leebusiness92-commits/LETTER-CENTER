"""Topic Discovery: gather candidate topics from feeds + seed keywords, then rank them."""

from __future__ import annotations

import logging

from .. import db
from ..config import Publication
from ..llm import FAST_MODEL, LLM
from . import NUM, STR, arr, obj, pub_context

log = logging.getLogger(__name__)

SCHEMA = obj({"topics": arr(obj({"title": STR, "angle": STR, "score": NUM, "reason": STR}))})


def fetch_feed_items(urls: list[str], limit_per_feed: int = 15) -> list[dict]:
    items: list[dict] = []
    try:
        import feedparser
    except ImportError:
        return items
    for url in urls:
        try:
            feed = feedparser.parse(url)
        except Exception as exc:  # network or parse failure shouldn't stop the run
            log.warning("feed %s failed: %s", url, exc)
            continue
        for entry in feed.entries[:limit_per_feed]:
            items.append({"title": entry.get("title", ""), "url": entry.get("link", "")})
    return [i for i in items if i["title"]]


def discover(conn, llm: LLM, pub: Publication, max_topics: int = 10) -> list[dict]:
    raw = fetch_feed_items(pub.sources.get("rss", [])) if not llm.offline else []
    candidates = [{"title": kw, "url": ""} for kw in pub.seed_keywords] + raw
    existing = {r["title"] for r in conn.execute("SELECT title FROM topics WHERE publication=?", (pub.slug,))}
    candidates = [c for c in candidates if c["title"] not in existing]
    if not candidates:
        return []

    listing = "\n".join(f"- {c['title']} {c['url']}".strip() for c in candidates[:80])
    result = llm.json(
        task="discovery",
        model=FAST_MODEL,
        effort="low",
        system=pub_context(pub),
        prompt=(
            "Pick the candidate topics most likely to (1) be searched or shared by this audience, "
            "(2) let us publish something genuinely more useful than what exists, and (3) lead "
            f"to a buying decision. Return up to {max_topics}, each with a concrete article angle "
            "and a 0-100 score. Skip anything off-niche.\n\nCandidates:\n" + listing
        ),
        schema=SCHEMA,
        offline=lambda: {
            "topics": [
                {"title": c["title"], "angle": f"A practical guide: {c['title']}", "score": 60 - i, "reason": "offline"}
                for i, c in enumerate(candidates[:max_topics])
            ]
        },
    )
    url_by_title = {c["title"]: c["url"] for c in candidates}
    saved = []
    for t in result["topics"][:max_topics]:
        cur = conn.execute(
            "INSERT OR IGNORE INTO topics (publication, title, url, summary, score, created_at) VALUES (?,?,?,?,?,?)",
            (pub.slug, t["title"], url_by_title.get(t["title"], ""), t["angle"], t["score"], db.now()),
        )
        if cur.rowcount:
            saved.append(t)
    conn.commit()
    return saved
