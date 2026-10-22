"""Deploy a built site to Cloudflare Pages with wrangler (free hosting, one project per publication).

Needs CLOUDFLARE_API_TOKEN (permission: Cloudflare Pages, Edit) and CLOUDFLARE_ACCOUNT_ID in .env.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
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
    project = ensure_project(name)
    if not project["ok"]:
        return project
    try:
        done = _wrangler("pages", "deploy", str(site_dir), "--project-name", name, "--branch", "main", "--commit-dirty=true")
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "reason": str(exc)}
    if done.returncode != 0:
        return {"ok": False, "reason": "The upload to Cloudflare failed.", "log": _tail(done)}
    urls = re.findall(r"https://[\w.-]+\.pages\.dev\S*", done.stdout)
    result = {"ok": True, "url": f"https://{name}.pages.dev", "deployment_url": urls[-1] if urls else None}
    if pub.domain:
        result["domain"] = attach_domain(name, pub.domain)
        if result["domain"].get("ok"):
            result["url"] = f"https://{pub.domain}"
    return result


def _api(path: str, body: dict | None = None) -> dict:
    account, token = os.environ["CLOUDFLARE_ACCOUNT_ID"], os.environ["CLOUDFLARE_API_TOKEN"]
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/pages/projects{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def ensure_project(name: str) -> dict:
    """Create the Pages project through the API if it doesn't exist. (wrangler's `pages project
    create` now hands off to Workers and fails for a plain static folder.)"""
    try:
        try:
            _api(f"/{name}")
            return {"ok": True}
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
        _api("", {"name": name, "production_branch": "main"})
        return {"ok": True, "created": True}
    except (urllib.error.URLError, ValueError) as exc:
        detail = exc.read().decode(errors="replace")[:300] if isinstance(exc, urllib.error.HTTPError) else str(exc)
        return {"ok": False, "reason": f"Couldn't create the Cloudflare Pages project: {detail}"}


def attach_domain(project: str, domain: str) -> dict:
    """Point the custom domain at the Pages project. Cloudflare adds the DNS record itself
    when the domain's zone is in the same account."""
    try:
        if any(d.get("name") == domain for d in _api(f"/{project}/domains").get("result") or []):
            return {"ok": True, "status": "already connected"}
        status = (_api(f"/{project}/domains", {"name": domain}).get("result") or {}).get("status", "pending")
        return {"ok": True, "status": status}
    except (urllib.error.URLError, ValueError, KeyError) as exc:
        detail = exc.read().decode(errors="replace")[:300] if isinstance(exc, urllib.error.HTTPError) else str(exc)
        return {"ok": False, "reason": f"Couldn't connect {domain} automatically: {detail}"}


def _tail(p: subprocess.CompletedProcess) -> str:
    return (p.stdout + p.stderr)[-1500:]


def indexnow(pub: Publication, urls: list[str]) -> dict:
    """Tell IndexNow search engines (Bing, Yandex, Seznam, Naver) about new or changed pages."""
    key = pub.seo.get("indexnow_key")
    if not key or not pub.domain:
        return {"ok": False, "reason": "IndexNow isn't set up for this publication."}
    body = {"host": pub.domain, "key": key, "keyLocation": f"https://{pub.domain}/{key}.txt", "urlList": urls}
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return {"ok": r.status in (200, 202), "status": r.status}
    except urllib.error.URLError as exc:
        return {"ok": False, "reason": f"Search ping failed: {getattr(exc, 'code', '') or exc.reason}"}
