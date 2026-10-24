"""Static site builder: per-publication branding, search index, RSS, sitemap."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import markdown
from jinja2 import Environment, PackageLoader, select_autoescape

from . import affiliates
from .config import Publication, load_network

env = Environment(loader=PackageLoader("lettercenter", "templates"), autoescape=select_autoescape(["html"]))


def _pretty_date(iso: str | None) -> str:
    if not iso:
        return ""
    d = datetime.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _read_minutes(body_md: str) -> int:
    return max(1, round(len(body_md.split()) / 230))


PAGES = (
    ("about", "About", "Who {name} is for, how each guide is researched and checked, and how the site makes money."),
    ("contact", "Contact", "How to reach the editors of {name}."),
    ("privacy", "Privacy policy", "What {name} collects, why, and how to get it removed."),
)
PRIVACY_UPDATED = "October 22, 2026"  # change when the privacy page's substance changes

env.filters["pretty_date"] = _pretty_date
env.filters["read_minutes"] = _read_minutes
env.globals["today"] = lambda: _pretty_date(datetime.now(timezone.utc).isoformat())


def insert_affiliate_links(pub: Publication, body_md: str, conn=None) -> tuple[str, bool]:
    """Link the first mention of each affiliate keyword. Returns (body, used_affiliates)."""
    return affiliates.link_body(body_md, affiliates.active_links(conn, pub))


def published_articles(conn, pub: Publication) -> list[dict]:
    # An article that has been published stays on the site while it's being revised or re-checked;
    # only Unpublish (or a fact-check block) takes it down.
    rows = conn.execute(
        """SELECT * FROM articles WHERE publication=? AND (status='published' OR (published_at IS NOT NULL
           AND status IN ('draft','checking','needs_review','approved','held'))) ORDER BY published_at DESC""",
        (pub.slug,),
    ).fetchall()
    return [dict(r) for r in rows]


def build(conn, pub: Publication, out_root: Path = Path("build")) -> Path:
    out = out_root / pub.slug
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    articles = published_articles(conn, pub)
    base_url = f"https://{pub.domain}" if pub.domain else ""
    ctx = {"pub": pub, "base_url": base_url}

    for a in articles:
        seo_data = json.loads(a["seo_json"] or "{}")
        body_md, has_aff = insert_affiliate_links(pub, a["body_md"], conn)
        links = seo_data.get("internal_links", [])
        if links:
            body_md += "\n\n## Related\n\n" + "\n".join(f"- [{l['anchor_text']}](/{l['slug']}/)" for l in links)
        faq_ld = None
        if seo_data.get("faq"):
            faq_ld = {
                "@context": "https://schema.org",
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": f["question"], "acceptedAnswer": {"@type": "Answer", "text": f["answer"]}}
                    for f in seo_data["faq"]
                ],
            }
        page = out / a["slug"]
        page.mkdir()
        (page / "index.html").write_text(
            env.get_template("article.html").render(
                **ctx,
                article=a,
                seo=seo_data,
                body_html=markdown.markdown(body_md, extensions=["tables"]),
                show_disclosure=has_aff,
                faq_ld=faq_ld,
                more=[o for o in articles if o["slug"] != a["slug"]][:5],
            ),
            encoding="utf-8",
        )

    (out / "index.html").write_text(env.get_template("index.html").render(**ctx, articles=articles), encoding="utf-8")
    for slug, title, description in PAGES:
        (out / slug).mkdir()
        (out / slug / "index.html").write_text(
            env.get_template(f"page_{slug}.html").render(
                **ctx, page_slug=slug, page_title=title, page_description=description.format(name=pub.name),
                privacy_updated=PRIVACY_UPDATED,
            ),
            encoding="utf-8",
        )
    # Cloudflare Pages serves the home page for any missing path unless a 404.html exists,
    # which hides broken links and makes a missing sitemap look like HTML to Google.
    (out / "404.html").write_text(
        env.get_template("404.html").render(
            **ctx, page_slug="", page_title="Page not found",
            page_description=f"This page isn't on {pub.name}.",
        ),
        encoding="utf-8",
    )
    (out / "search.json").write_text(
        json.dumps([{"t": a["title"], "d": a["meta_description"], "u": f"/{a['slug']}/"} for a in articles]),
        encoding="utf-8",
    )
    _write_feeds(out, pub, base_url, articles)
    if pub.seo.get("indexnow_key"):
        (out / f"{pub.seo['indexnow_key']}.txt").write_text(pub.seo["indexnow_key"], encoding="utf-8")
    return out


def build_landing(pub: Publication, out_root: Path = Path("build"), network: dict | None = None) -> Path:
    """Single-page landing site for the demand test (before any articles exist).

    Signups go to the publication's own form (email.signup_url) if set, otherwise
    to the shared Web3Forms key in network.yaml, tagged with the publication slug.
    """
    if not pub.landing.get("headline"):
        raise ValueError(f"{pub.slug}: add a `landing:` section with at least a headline")
    network = load_network() if network is None else network
    out = out_root / f"{pub.slug}-landing"
    out.mkdir(parents=True, exist_ok=True)
    html = env.get_template("landing.html").render(
        pub=pub,
        landing=pub.landing,
        signup_url=pub.email.get("signup_url", ""),
        web3forms_key=network.get("web3forms_access_key", ""),
    )
    (out / "index.html").write_text(html, encoding="utf-8")
    return out


def _write_feeds(out: Path, pub: Publication, base_url: str, articles: list[dict]) -> None:
    items = "".join(
        f"<item><title>{escape(a['title'])}</title><link>{base_url}/{a['slug']}/</link>"
        f"<description>{escape(a['meta_description'] or '')}</description><pubDate>{a['published_at']}</pubDate></item>"
        for a in articles
    )
    (out / "rss.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{escape(pub.name)}</title>'
        f"<link>{base_url}/</link><description>{escape(pub.tagline)}</description>{items}</channel></rss>",
        encoding="utf-8",
    )
    urls = "".join(f"<url><loc>{base_url}/{a['slug']}/</loc></url>" for a in articles)
    urls += "".join(f"<url><loc>{base_url}/{slug}/</loc></url>" for slug, _, _ in PAGES)
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{base_url}/</loc></url>{urls}</urlset>",
        encoding="utf-8",
    )
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base_url}/sitemap.xml\n", encoding="utf-8")
