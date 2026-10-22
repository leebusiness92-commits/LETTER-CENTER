"""The content pipeline: discover -> research -> write -> fact-check -> SEO -> distribute."""

from __future__ import annotations

import json
import logging

from . import db
from .agents import distribution, factcheck, research, seo, writer
from .agents.discovery import discover
from .config import Publication
from .llm import LLM

log = logging.getLogger(__name__)

MAX_REVISIONS = 2


def next_topics(conn, pub: Publication, n: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM topics WHERE publication=? AND status='new' ORDER BY score DESC LIMIT ?",
        (pub.slug, n),
    ).fetchall()
    return [dict(r) for r in rows]


def published_catalog(conn, pub: Publication) -> list[dict]:
    rows = conn.execute(
        "SELECT slug, title FROM articles WHERE publication=? AND status IN ('approved','published')",
        (pub.slug,),
    ).fetchall()
    return [dict(r) for r in rows]


def produce_article(conn, llm: LLM, pub: Publication, topic: dict) -> dict:
    """Run one topic through the full pipeline and save the result. Returns a summary."""
    pack = research.research(llm, pub, topic)
    article = writer.write(llm, pub, topic, pack)

    check = factcheck.factcheck(llm, pub, article, pack)
    revisions = 0
    while check["verdict"] == "revise" and revisions < MAX_REVISIONS:
        article = writer.revise(llm, pub, article, pack, check["issues"])
        check = factcheck.factcheck(llm, pub, article, pack)
        revisions += 1

    if check["verdict"] == "pass":
        status = "needs_review" if pub.requires_approval else "approved"
    elif check["verdict"] == "block":
        status = "blocked"
    else:
        status = "needs_review"  # unresolved issues: a human decides

    seo_data = seo.optimize(llm, pub, article, published_catalog(conn, pub)) if status != "blocked" else {}
    url = f"https://{pub.domain}/{article['slug']}/" if pub.domain else f"/{article['slug']}/"
    posts = distribution.draft_posts(llm, pub, article, url) if status != "blocked" else {}

    slug = article["slug"]
    if conn.execute("SELECT 1 FROM articles WHERE publication=? AND slug=?", (pub.slug, slug)).fetchone():
        slug = f"{slug}-{topic['id']}"
    conn.execute(
        """INSERT INTO articles (publication, topic_id, slug, title, meta_description, body_md,
           sources_json, factcheck_json, seo_json, distribution_json, status, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            pub.slug, topic["id"], slug, article["title"],
            seo_data.get("meta_description") or article["meta_description"],
            article["body_markdown"], json.dumps(pack.get("sources", [])), json.dumps(check),
            json.dumps({**seo_data, "newsletter_blurb": article["newsletter_blurb"]}),
            json.dumps(posts), status, db.now(),
        ),
    )
    conn.execute("UPDATE topics SET status='used' WHERE id=?", (topic["id"],))
    conn.commit()
    return {"slug": slug, "title": article["title"], "status": status, "revisions": revisions, "issues": len(check["issues"])}


def run(conn, pub: Publication, n_articles: int = 1) -> list[dict]:
    if pub.status != "active":
        log.info("%s is %s; skipping", pub.slug, pub.status)
        return []
    llm = LLM(conn, pub.slug)
    topics = next_topics(conn, pub, n_articles)
    if len(topics) < n_articles:
        discover(conn, llm, pub)
        topics = next_topics(conn, pub, n_articles)
    results = []
    for topic in topics:
        try:
            results.append(produce_article(conn, llm, pub, topic))
        except Exception as exc:  # one bad topic shouldn't stop the batch
            log.exception("topic %s failed", topic["title"])
            results.append({"title": topic["title"], "status": "error", "error": str(exc)})
    return results


def approve(conn, pub_slug: str, article_slug: str) -> bool:
    cur = conn.execute(
        "UPDATE articles SET status='approved' WHERE publication=? AND slug=? AND status IN ('needs_review','draft','held')",
        (pub_slug, article_slug),
    )
    conn.commit()
    return cur.rowcount > 0


def publish_one(conn, pub_slug: str, article_slug: str) -> bool:
    cur = conn.execute(
        "UPDATE articles SET status='published', published_at=? WHERE publication=? AND slug=? AND status IN ('needs_review','approved','held')",
        (db.now(), pub_slug, article_slug),
    )
    conn.commit()
    return cur.rowcount > 0


def publish_approved(conn, pub_slug: str) -> int:
    cur = conn.execute(
        "UPDATE articles SET status='published', published_at=? WHERE publication=? AND status='approved'",
        (db.now(), pub_slug),
    )
    conn.commit()
    return cur.rowcount
