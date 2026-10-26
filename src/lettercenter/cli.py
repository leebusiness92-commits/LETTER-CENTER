"""Command line: `lc <command>`. Run `lc -h` for the list."""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from pathlib import Path

from . import dashboard, db, deploy, pipeline, site, writer_job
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
    from .app import send_newsletter

    for pub in _pubs(args.publication):
        r = send_newsletter(conn, pub)
        print(f"[{pub.slug}] " + (f"'{r['subject']}': {r['note']} ({r['ref']})" if r["ok"] else r["reason"]))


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


def cmd_app(args, conn):
    from . import desktop

    conn.close()
    desktop.main(["--browser"] if args.browser else [])


def cmd_write(args, conn):
    import time

    pub = load_publication(args.publication)
    job_id = writer_job.start_write(conn, pub, args.topic)
    print(f"[{pub.slug}] writer job {job_id} started (Claude Code, on your subscription).")
    last = None
    while True:
        row = conn.execute("SELECT status, step, error, article_slug FROM writer_jobs WHERE id=?", (job_id,)).fetchone()
        if row["step"] != last:
            print(f"  {row['step']}")
            last = row["step"]
        if row["status"] != "running":
            break
        time.sleep(3)
    print(f"Done: {row['article_slug']} is waiting for review." if row["status"] == "done" else f"Stopped: {row['error']}")


def cmd_deploy(args, conn):
    for pub in _pubs(args.publication):
        result = deploy.deploy(pub, site.build(conn, pub))
        print(f"[{pub.slug}] " + (f"live at {result['url']}" if result["ok"] else result["reason"]))
        if result.get("log"):
            print(result["log"])


def cmd_autopilot(args, conn):
    from . import autopilot

    for pub in _pubs(args.publication):
        if args.action in ("on", "off"):
            autopilot.set_setting(conn, pub, "enabled", "1" if args.action == "on" else "0")
            autopilot.note(conn, pub, f"switched_{args.action}")
            print(f"[{pub.slug}] autopilot {args.action}")
        elif args.action == "status":
            s = autopilot.settings(conn, pub)
            print(f"[{pub.slug}] {'ON' if s['enabled'] == '1' else 'OFF'} · drafts {s['draft_days']} {s['draft_hour']}:00 · "
                  f"newsletter {s['newsletter_day']} {s['newsletter_hour']}:00 · this week "
                  f"{autopilot.published_this_week(conn, pub)}/{s['weekly_cap']}")
            for r in autopilot.recent(conn, pub):
                print(f"    {r['at'][:16]}  {r['action']:<14} {r['slug'] or ''}  {r['detail'] or ''}"[:160])
        else:  # tick
            autopilot.log_to_file()
            for line in autopilot.tick(conn, pub, wait=True):
                print(f"[{pub.slug}] {line}")


def cmd_check(args, conn):
    from . import autopilot, checker

    pub = load_publication(args.publication)
    done = {}
    checker.start(conn, pub, args.slug, wait=True,
                  on_done=lambda c, p, s, v: done.update(v) or (autopilot.after_check(c, p, s, v) if args.act else None))
    print("PASSED" if done.get("passed") else "FAILED")
    for reason in done.get("reasons", []):
        print(f"  - {reason}")


def cmd_affiliate_inbox(args, conn):
    from . import affiliate_inbox, autopilot

    pub = load_publication(args.publication)
    if args.action == "import":
        text = Path(args.file).read_text(encoding="utf-8")
        found = affiliate_inbox.import_messages(conn, pub, affiliate_inbox.parse_lines(text) if args.file.endswith(".jsonl")
                                                else json.loads(text))
    else:
        found = []
        for line in autopilot.check_affiliate_inbox(conn, pub):
            print(line)
    for f in found:
        print(f"  {f['outcome']:<12} {f['program'] or f['network'] or '?':<14} {f.get('subject') or ''}"[:120])
    print(f"{len(found)} new" if args.action == "import" else "checked")


def cmd_hub(args, conn):
    from . import autopilot, hub

    if args.action == "serve":
        conn.close()
        autopilot.log_to_file()
        hub.serve(args.port)
        print(f"Letter Center Hub on http://127.0.0.1:{args.port}/ (phone: {hub.address() or 'set up Tailscale'})")
        import threading

        threading.Event().wait()            # serve until the task or window is closed
    elif args.action == "pair":
        code = hub.new_code(conn)
        print(f"Pairing code: {code} (good for {hub.CODE_MINUTES} minutes, one phone)")
        print(f"On the phone open {hub.address() or 'https://<this-pc>.ts.net:8443'} and enter it.")
    elif args.action == "unpair":
        print("Unpaired." if hub.unpair(conn, int(args.id or 0)) else "No paired phone with that number.")
    else:
        s = hub.status(conn)
        print(f"Address: {s['address'] or 'Tailscale not set up'} · hub {'running' if s['running'] else 'not running'}")
        for d in s["devices"]:
            print(f"  {d['id']:>3}  {d['name']:<20} paired {d['created_at'][:10]}  last used {(d['last_seen'] or 'never')[:16]}")


def cmd_records(args, conn):
    from . import records

    print(records.sync(conn, args.message or "manual backup"))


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
    s = sub.add_parser("app", help="open the Letter Center desktop app")
    s.add_argument("--browser", action="store_true", help="open in the default browser instead"); s.set_defaults(fn=cmd_app)
    s = sub.add_parser("write", help="write the next idea with Claude Code (your subscription)")
    s.add_argument("publication"); s.add_argument("--topic", type=int); s.set_defaults(fn=cmd_write)
    s = sub.add_parser("deploy", help="build the site and upload it to Cloudflare Pages")
    s.add_argument("publication", nargs="?"); s.set_defaults(fn=cmd_deploy)
    s = sub.add_parser("autopilot", help="run due autopilot work (tick), or turn it on/off, or show status")
    s.add_argument("action", choices=["tick", "on", "off", "status"]); s.add_argument("publication", nargs="?")
    s.set_defaults(fn=cmd_autopilot)
    s = sub.add_parser("check", help="run the independent checker on an article")
    s.add_argument("publication"); s.add_argument("slug")
    s.add_argument("--act", action="store_true", help="publish/rewrite/hold based on the verdict, as the autopilot would")
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("affiliate-inbox", help="import or check affiliate approval/decline emails")
    s.add_argument("action", choices=["import", "check"]); s.add_argument("publication"); s.add_argument("file", nargs="?")
    s.set_defaults(fn=cmd_affiliate_inbox)
    s = sub.add_parser("hub", help="the phone hub: serve it, pair a phone, list or unpair phones")
    s.add_argument("action", choices=["serve", "pair", "status", "unpair"]); s.add_argument("id", nargs="?")
    s.add_argument("--port", type=int, default=8765); s.set_defaults(fn=cmd_hub)
    s = sub.add_parser("records", help="back up all records to records/ and push to GitHub")
    s.add_argument("-m", "--message"); s.set_defaults(fn=cmd_records)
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
