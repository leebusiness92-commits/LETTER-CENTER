"""Render the portfolio dashboard as a static HTML page."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from .controller import portfolio
from .site import env


def pct(v):
    return "—" if v is None else f"{v:.1%}"


def money(v):
    return "—" if v is None else f"${v:,.2f}"


def render(conn, pubs, out: Path = Path("build/dashboard/index.html")) -> Path:
    rows = portfolio(conn, pubs)
    totals = SimpleNamespace(**{k: sum(r[k] for r in rows) for k in ("subscribers", "pageviews", "revenue", "cost")})
    html = env.get_template("dashboard.html").render(
        rows=rows, totals=totals, pct=pct, money=money,
        generated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
