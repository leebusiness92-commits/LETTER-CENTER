"""Publishing steps shared by the app's buttons and the autopilot."""

from __future__ import annotations

from . import db, deploy, newsletter, pipeline, records, site
from .config import Publication


def rebuild_and_deploy(conn, pub: Publication, new_urls: list[str] | None = None) -> dict:
    out = site.build(conn, pub)
    result = {"site_dir": str(out.resolve()), "deploy": deploy.deploy(pub, out)}
    if result["deploy"].get("ok") and new_urls:
        result["indexnow"] = deploy.indexnow(pub, new_urls)
    return result


def publish(conn, pub: Publication, slug: str, targets: list[str], by: str = "you") -> dict:
    if not pipeline.publish_one(conn, pub.slug, slug):
        raise LookupError("Only an article that is ready, approved or checked can be published.")
    db.record_event(conn, pub.slug, "article_published", 1, by, slug=slug)
    if "site" in targets:
        result = rebuild_and_deploy(conn, pub, [f"https://{pub.domain}/{slug}/"] if pub.domain else None)
    else:
        out = site.build(conn, pub)
        result = {"site_dir": str(out.resolve()), "deploy": {"ok": False, "reason": "Site not selected."}}
    if "newsletter" in targets:
        result["newsletter"] = send_newsletter(conn, pub)
    records.sync_async(conn, f"published {slug}")
    return result


def unpublish(conn, pub: Publication, slug: str) -> dict:
    cur = conn.execute(
        "UPDATE articles SET status='unpublished' WHERE publication=? AND slug=? AND status='published'", (pub.slug, slug)
    )
    conn.commit()
    if not cur.rowcount:
        raise LookupError("Only a live article can be unpublished.")
    db.record_event(conn, pub.slug, "article_unpublished", 1, None, slug=slug)
    result = rebuild_and_deploy(conn, pub)
    records.sync_async(conn, f"unpublished {slug}")
    return result


def send_newsletter(conn, pub: Publication) -> dict:
    issue = newsletter.build_issue(conn, pub)
    if not issue:
        return {"ok": False, "reason": "No new articles for a newsletter issue."}
    try:
        ref = newsletter.send(conn, pub, issue)
    except RuntimeError as exc:
        # Unsent: drop the issue so its articles go into the next one.
        conn.execute("DELETE FROM issues WHERE id=?", (issue["id"],))
        conn.commit()
        return {"ok": False, "reason": f"The newsletter wasn't sent. {exc}"}
    if ref.startswith("buttondown:"):
        note = ("Sent through Buttondown to your confirmed subscribers." if ref.endswith("(sending)")
                else "Saved as a draft in Buttondown. Send it from there when you're ready.")
    else:
        note = "Saved as a file. Email sending isn't connected for this publication."
    records.sync_async(conn, "newsletter issue")
    return {"ok": True, "subject": issue["subject"], "ref": ref, "note": note}
