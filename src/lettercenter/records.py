"""Readable backup of every record, kept in the repo under records/ and pushed to GitHub.

Articles become one markdown file each; everything else (ideas, writer and checker runs, costs,
revenue, events, newsletter issues, affiliate programs, autopilot settings and log) becomes JSON.
Only changed files are rewritten, so the git history shows exactly what changed.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

log = logging.getLogger(__name__)

ROOT = Path("records")
TABLES = {  # table -> columns left out of the export (noisy or local-only)
    "topics": (), "writer_jobs": ("folder",), "checks": ("folder",), "costs": (), "revenue": (), "events": (),
    "issues": (), "affiliate_programs": (), "autopilot_log": (), "settings": (), "studio_items": (), "studio_runs": (), "affiliate_updates": (),
}
_lock = threading.Lock()


def _write(path: Path, text: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


def _rows(conn, table: str) -> list[dict]:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return []
    skip = TABLES[table]
    return [{k: r[k] for k in r.keys() if k not in skip} for r in conn.execute(f"SELECT * FROM {table} ORDER BY id" if table != "settings" else f"SELECT * FROM {table}")]


def article_markdown(a: dict) -> str:
    sources = json.loads(a["sources_json"] or "[]")
    check = json.loads(a["factcheck_json"] or "{}")
    meta = {
        "title": a["title"], "slug": a["slug"], "publication": a["publication"], "status": a["status"],
        "created_at": a["created_at"], "published_at": a["published_at"], "meta_description": a["meta_description"],
        "factcheck_verdict": check.get("verdict"), "open_issues": len(check.get("issues") or []),
    }
    lines = ["<!-- record: " + json.dumps(meta, ensure_ascii=False) + " -->", f"# {a['title']}", "", a["body_md"].strip(), ""]
    if sources:
        lines += ["## Sources", ""] + [f"- [{s.get('title') or s['url']}]({s['url']})" for s in sources] + [""]
    extras = {"seo": json.loads(a["seo_json"] or "{}"), "distribution": json.loads(a["distribution_json"] or "{}"),
              "factcheck": check}
    lines += ["<!-- data: " + json.dumps(extras, ensure_ascii=False) + " -->", ""]
    return "\n".join(lines)


def export(conn, root: Path = ROOT) -> list[Path]:
    """Write records/ from the database. Returns the files that changed."""
    changed = []
    seen = set()
    for row in conn.execute("SELECT * FROM articles ORDER BY id"):
        a = dict(row)
        path = root / a["publication"] / "articles" / f"{a['slug']}.md"
        seen.add(path)
        if _write(path, article_markdown(a)):
            changed.append(path)
    for table in TABLES:
        rows = _rows(conn, table)
        by_pub: dict[str, list] = {}
        for r in rows:
            by_pub.setdefault(r.get("publication") or "_shared", []).append(r)
        for pub, items in by_pub.items():
            path = root / pub / f"{table}.json"
            if _write(path, json.dumps(items, indent=1, ensure_ascii=False) + "\n"):
                changed.append(path)
    readme = root / "README.md"
    if _write(readme, "# Letter Center records\n\nA readable backup written by Letter Center after every change. "
                      "Each publication has one markdown file per article plus JSON for ideas, writer and checker runs, "
                      "costs, revenue, events, newsletter issues, affiliate programs and autopilot activity. "
                      "The working database is data/lettercenter.db (not in git).\n"):
        changed.append(readme)
    return changed


def _git(*args: str) -> subprocess.CompletedProcess:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=120, creationflags=flags)


def enabled() -> bool:
    return os.environ.get("LC_RECORDS_SYNC", "1") != "0" and Path(".git").exists()


def sync(conn, reason: str) -> dict:
    """Export, commit records/ only, and push. Never touches other files."""
    with _lock:
        export(conn)
        if not enabled():
            return {"ok": False, "reason": "Records sync is off here."}
        _git("add", "--", str(ROOT))
        if _git("diff", "--cached", "--quiet", "--", str(ROOT)).returncode == 0:
            return {"ok": True, "changed": False}
        done = _git("commit", "-m", f"records: {reason}", "--", str(ROOT))
        if done.returncode != 0:
            return {"ok": False, "reason": done.stderr.strip()[-300:]}
        _git("pull", "--rebase", "--autostash")
        pushed = _git("push")
        if pushed.returncode != 0:
            log.warning("records push failed: %s", pushed.stderr.strip()[-300:])
            return {"ok": False, "committed": True, "reason": "Saved locally; will push next time."}
        return {"ok": True, "changed": True}


def sync_async(conn, reason: str) -> None:
    """Back up in the background so the app never waits on git."""
    from . import db

    path = conn.execute("PRAGMA database_list").fetchone()[2] or None
    if not path or not enabled():
        return

    def run():
        c = db.connect(path)
        try:
            sync(c, reason)
        except Exception:
            log.exception("records sync failed")
        finally:
            c.close()

    threading.Thread(target=run, daemon=True, name="records-sync").start()
