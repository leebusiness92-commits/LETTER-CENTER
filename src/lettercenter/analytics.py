"""Visitor numbers from Cloudflare Web Analytics (cookieless), for the app's top bar and Visitors view.

Needs CLOUDFLARE_API_TOKEN with Account Analytics read. Cloudflare reports with a few minutes' delay,
so "right now" means the last 30 minutes. Results are cached briefly to keep the app light.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from .config import Publication

GRAPHQL = "https://api.cloudflare.com/client/v4/graphql"
CACHE_S = 90
_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()

# Long ranges come back sampled (estimated, in round numbers), so each day is asked for as its own window.
DAYS_SHOWN = 14
DAY_FIELDS = "\n".join(
    f"  d{i}: rumPageloadEventsAdaptiveGroups(limit: 1, filter: {{datetime_geq: $s{i}, datetime_lt: $e{i}, requestHost_like: $host}}) {{ count sum {{ visits }} }}"
    for i in range(DAYS_SHOWN))
QUERY = """query($a: String!, $host: String!, $now30: Time!, $today: Time!, $week: Time!, """ + ", ".join(
    f"$s{i}: Time!, $e{i}: Time!" for i in range(DAYS_SHOWN)) + """) {
 viewer { accounts(filter: {accountTag: $a}) {
  live: rumPageloadEventsAdaptiveGroups(limit: 1, filter: {datetime_geq: $now30, requestHost_like: $host}) { count sum { visits } }
  today: rumPageloadEventsAdaptiveGroups(limit: 1, filter: {datetime_geq: $today, requestHost_like: $host}) { count sum { visits } }
  week: rumPageloadEventsAdaptiveGroups(limit: 1, filter: {datetime_geq: $week, requestHost_like: $host}) { count sum { visits } }
""" + DAY_FIELDS + """
  pages: rumPageloadEventsAdaptiveGroups(limit: 8, filter: {datetime_geq: $week, requestHost_like: $host}, orderBy: [count_DESC]) { count dimensions { requestPath } }
  sources: rumPageloadEventsAdaptiveGroups(limit: 8, filter: {datetime_geq: $week, requestHost_like: $host}, orderBy: [sum_visits_DESC]) { sum { visits } dimensions { refererHost } }
  countries: rumPageloadEventsAdaptiveGroups(limit: 6, filter: {datetime_geq: $week, requestHost_like: $host}, orderBy: [count_DESC]) { count dimensions { countryName } }
  devices: rumPageloadEventsAdaptiveGroups(limit: 4, filter: {datetime_geq: $week, requestHost_like: $host}, orderBy: [count_DESC]) { count dimensions { deviceType } }
 } } }"""

# referrer hosts -> friendly names (the rest are shown as the host)
SOURCE_NAMES = {"pinterest": "Pinterest", "youtube": "YouTube", "google": "Google", "bing": "Bing", "facebook": "Facebook",
                "instagram": "Instagram", "reddit": "Reddit", "duckduckgo": "DuckDuckGo", "t.co": "X (Twitter)", "buttondown": "Newsletter"}


def source_name(host: str, own_domain: str) -> str:
    host = (host or "").lower()
    if not host or (own_domain and own_domain in host):
        return "Direct / typed in"
    for key, name in SOURCE_NAMES.items():
        if key in host:
            return name
    return host


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _total(rows) -> dict:
    r = rows[0] if rows else {"count": 0, "sum": {"visits": 0}}
    return {"visits": int(r["sum"]["visits"]), "views": int(r["count"])}


def parse(data: dict, pub: Publication, now: datetime) -> dict:
    a = data["viewer"]["accounts"][0]
    days = [(now - timedelta(days=i)).date() for i in range(DAYS_SHOWN - 1, -1, -1)]
    by_day = {days[i].isoformat(): _total(a[f"d{i}"])["visits"] for i in range(DAYS_SHOWN)}
    sources: dict[str, int] = {}
    for s in a["sources"]:
        name = source_name(s["dimensions"]["refererHost"], pub.domain)
        sources[name] = sources.get(name, 0) + int(s["sum"]["visits"])
    return {
        "ok": True,
        "live": _total(a["live"]), "today": _total(a["today"]), "week": _total(a["week"]),
        "daily": [{"date": d.isoformat(), "label": f"{d:%a}"[:2], "visits": by_day.get(d.isoformat(), 0)} for d in days],
        "pages": [{"path": p["dimensions"]["requestPath"], "views": int(p["count"])} for p in a["pages"]],
        "sources": sorted(({"name": k, "visits": v} for k, v in sources.items()), key=lambda s: -s["visits"]),
        "countries": [{"name": c["dimensions"]["countryName"], "views": int(c["count"])} for c in a["countries"]],
        "devices": [{"name": d["dimensions"]["deviceType"], "views": int(d["count"])} for d in a["devices"]],
        "as_of": now.strftime("%I:%M %p").lstrip("0"),
    }


def visitors(pub: Publication, now: datetime | None = None, fresh: bool = False) -> dict:
    """Visitor stats for the publication's domain, cached ~90 s."""
    token, account = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip(), os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if not token or not account or not pub.domain:
        return {"ok": False, "reason": "Connect Cloudflare (token and account ID in .env) to see visitors."}
    with _lock:
        hit = _cache.get(pub.slug)
        if hit and not fresh and time.time() - hit[0] < CACHE_S:
            return hit[1]
    now = now or datetime.now().astimezone()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    variables = {"a": account, "host": f"%{pub.domain}", "now30": _iso(now - timedelta(minutes=30)), "today": _iso(midnight),
                 "week": _iso(midnight - timedelta(days=6))}
    for i in range(DAYS_SHOWN):  # local-midnight windows, oldest first
        start = midnight - timedelta(days=DAYS_SHOWN - 1 - i)
        variables[f"s{i}"], variables[f"e{i}"] = _iso(start), _iso(start + timedelta(days=1))
    req = urllib.request.Request(GRAPHQL, data=json.dumps({"query": QUERY, "variables": variables}).encode(),
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.load(r)
    except (urllib.error.URLError, ValueError) as exc:
        return {"ok": False, "reason": f"Couldn't reach Cloudflare: {getattr(exc, 'reason', exc)}"}
    if body.get("errors"):
        msg = body["errors"][0].get("message", "")
        why = "Your Cloudflare token can't read analytics (add Account Analytics: Read)." if "authorized" in msg else msg
        return {"ok": False, "reason": why}
    result = parse(body["data"], pub, now)
    with _lock:
        _cache[pub.slug] = (time.time(), result)
    return result
