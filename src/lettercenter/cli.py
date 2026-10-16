"""Command line: `lc <command>`. Run `lc -h` for the list."""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from pathlib import Path

from . import dashboard, db, newsletter, pipeline, site
from .agents import opportunity
from .config import PUBLICATIONS_DIR, list_publications, load_env, load_network, load_publication
from .controller import portfolio
from .llm import LLM, offline_mode


def _pubs(slug: str | None):
    return [load_publication(slug)] if slug else list_publications()


def cmd_new(args, conn):
    src = PUBLICATIONS_DIR / args.template
    dst = PUBLICATIONS_DIR / args.slug
    if dst.exists():
        sys.exit(f"{dst} already exists")
    shutil.copytree(src, dst)
    cfg = dst / "publication.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(f"slug: {args.template}", f"slug: {args.slug}", 1), encoding="utf-8")
    print(f"Created {cfg}. Edit name, audience, voice, sources and monetization, then run `lc run {args.slug}`.")


def cmd_run(args, conn):
    for pub in _pubs(args.publication):
        for r in pipeline.run(conn, pub, args.n):
            print(f"[{pub.slug}] {r['status']:>12}  {r['title']}")


def cmd_review(args, conn):
    rows = conn.execute(
        "SELECT publication, slug, title, factcheck_json FROM articles WHERE status='needs_review' ORDER BY created_at"
    ).fetchall()
    if not rows:
        print("Nothing waiting for review.")
    for r in rows:
        issues = json.loads(r["factcheck_json"]).get("issues", [])
        print(f"[{r['publication']}] {r['slug']}  —  {r['title']}  ({len(issues)} open issues)")
        for i in issues:
            print(f"     - {i['claim']}: {i['problem']}")


def cmd_show(args, conn):
    row = conn.execute("SELECT * FROM articles WHERE publication=? AND slug=?", (args.publication, args.slug)).fetchone()
    if not row:
        sys.exit("Not found")
    print(f"# {row['title']}\n\n{row['body_md']}\n\n---\nDistribution drafts:\n{row['distribution_json']}")


def cmd_approve(args, conn):
    ok = pipeline.approve(conn, args.publication, args.slug)
    print("Approved." if ok else "No article in review with that slug.")


def cmd_publish(args, conn):
    for pub in _pubs(args.publication):
        n = pipeline.publish_approved(conn, pub.slug)
        out = site.build(conn, pub)
        print(f"[{pub.slug}] published {n} new article(s); site built at {out}/")


def cmd_landing(args, conn):
    for pub in _pubs(args.publication):
        if not pub.landing:
            continue
        out = site.build_landing(pub)
        connected = pub.email.get("signup_url") or load_network().get("web3forms_access_key")
        note = "" if connected else "  (no signup form connected yet)"
        print(f"[{pub.slug}] landing page at {out}/index.html{note}")


def cmd_newsletter(args, conn):
    for pub in _pubs(args.publication):
        issue = newsletter.build_issue(conn, pub)
        if not issue:
            print(f"[{pub.slug}] no new articles for an issue")
            continue
        ref = newsletter.send(conn, pub, issue)
        print(f"[{pub.slug}] issue '{issue['subject']}' -> {ref}")


def cmd_niche(args, conn):
    llm = LLM(conn, "_portfolio")
    cards = sorted((opportunity.score_niche(llm, n) for n in args.niches), key=lambda c: -c["total"])
    out = Path("research") / "niche-scores.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(cards, indent=2), encoding="utf-8")
    for c in cards:
        print(f"{c['total']:5.1f}  {c['niche']}  —  {c['summary'][:100]}")
    print(f"\nFull scorecards: {out}")


def cmd_report(args, conn):
    for r in portfolio(conn, list_publications()):
        print(f"{r['name']:<30} {r['action'].upper():<8} subs={r['subscribers']:.0f} rev=${r['revenue']:.2f} cost=${r['cost']:.2f}")
        for reason in r["reasons"]:
            print(f"    - {reason}")
    print(f"\nDashboard: {dashboard.render(conn, list_publications())}")


def cmd_track(args, conn):
    if args.kind == "revenue":
        db.record_revenue(conn, args.publication, args.stream or "affiliate", args.value, args.detail or "")
    elif args.kind == "cost":
        db.record_cost(conn, args.publication, args.stream or "other", args.value, args.detail or "")
    else:
        db.record_event(conn, args.publication, args.kind, args.value, args.source)
    print("Recorded.")


def main(argv: list[str] | None = None) -> None:
    load_env()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="lc", description="LETTER-CENTER publishing engine")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("new", help="create a publication from a template")
    s.add_argument("slug"); s.add_argument("--template", default="ai-tools-weekly"); s.set_defaults(fn=cmd_new)
    s = sub.add_parser("run", help="discover topics and produce articles")
    s.add_argument("publication", nargs="?"); s.add_argument("-n", type=int, default=1); s.set_defaults(fn=cmd_run)
    s = sub.add_parser("review", help="list articles waiting for human review"); s.set_defaults(fn=cmd_review)
    s = sub.add_parser("show", help="print an article and its distribution drafts")
    s.add_argument("publication"); s.add_argument("slug"); s.set_defaults(fn=cmd_show)
    s = sub.add_parser("approve", help="approve an article for publishing")
    s.add_argument("publication"); s.add_argument("slug"); s.set_defaults(fn=cmd_approve)
    s = sub.add_parser("publish", help="publish approved articles and rebuild the site")
    s.add_argument("publication", nargs="?"); s.set_defaults(fn=cmd_publish)
    s = sub.add_parser("landing", help="build demand-test landing pages")
    s.add_argument("publication", nargs="?"); s.set_defaults(fn=cmd_landing)
    s = sub.add_parser("newsletter", help="build and send this week's issue")
    s.add_argument("publication", nargs="?"); s.set_defaults(fn=cmd_newsletter)
    s = sub.add_parser("niche", help="research and score candidate niches")
    s.add_argument("niches", nargs="+"); s.set_defaults(fn=cmd_niche)
    s = sub.add_parser("report", help="portfolio metrics, recommendations and dashboard"); s.set_defaults(fn=cmd_report)
    s = sub.add_parser("track", help="record an event, revenue or cost manually")
    s.add_argument("publication"); s.add_argument("kind", help="pageview|signup|unsubscribe|email_delivered|email_open|email_click|revenue|cost")
    s.add_argument("value", type=float, nargs="?", default=1.0)
    s.add_argument("--source"); s.add_argument("--stream"); s.add_argument("--detail"); s.set_defaults(fn=cmd_track)

    args = p.parse_args(argv)
    if offline_mode() and args.cmd in ("run", "niche"):
        print("(offline mode: no API key set, using placeholder content)")
    args.fn(args, db.connect())


if __name__ == "__main__":
    main()
