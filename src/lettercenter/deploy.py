"""Deploy a built site to Cloudflare Pages with wrangler (free hosting, one project per publication).

Needs CLOUDFLARE_API_TOKEN (permission: Cloudflare Pages, Edit) and CLOUDFLARE_ACCOUNT_ID in .env.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .config import Publication

WRANGLER = "wrangler@4.145.0"
NOT_CONNECTED = (
    "Cloudflare isn't connected yet. Add CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID to .env, "
    "then publish again. The site was built on this computer."
)


def project_name(pub: Publication) -> str:
    return pub.deploy.get("project") or pub.slug


def configured() -> bool:
    return bool(os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID"))


def _wrangler(*args: str) -> subprocess.CompletedProcess:
    npx = shutil.which("npx")
    if not npx:
        raise RuntimeError("Node.js (npx) is needed to upload the site.")
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run(
        [npx, "--yes", WRANGLER, *args], capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=600, creationflags=flags,
    )


def deploy(pub: Publication, site_dir: Path) -> dict:
    if not configured():
        return {"ok": False, "reason": NOT_CONNECTED}
    name = project_name(pub)
    try:
        created = _wrangler("pages", "project", "create", name, "--production-branch", "main")
        if created.returncode != 0 and "already exists" not in (created.stdout + created.stderr).lower():
            return {"ok": False, "reason": "Couldn't create the Cloudflare Pages project.", "log": _tail(created)}
        done = _wrangler("pages", "deploy", str(site_dir), "--project-name", name, "--branch", "main", "--commit-dirty=true")
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "reason": str(exc)}
    if done.returncode != 0:
        return {"ok": False, "reason": "The upload to Cloudflare failed.", "log": _tail(done)}
    urls = re.findall(r"https://[\w.-]+\.pages\.dev\S*", done.stdout)
    return {"ok": True, "url": f"https://{name}.pages.dev", "deployment_url": urls[-1] if urls else None}


def _tail(p: subprocess.CompletedProcess) -> str:
    return (p.stdout + p.stderr)[-1500:]
