"""SQLite store for content, events, costs and revenue. Swap for Postgres later."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY,
    publication TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT,
    summary TEXT,
    score REAL DEFAULT 0,
    status TEXT DEFAULT 'new',          -- new | used | rejected
    created_at TEXT NOT NULL,
    UNIQUE(publication, title)
);
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY,
    publication TEXT NOT NULL,
    topic_id INTEGER,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    meta_description TEXT,
    body_md TEXT NOT NULL,
    sources_json TEXT DEFAULT '[]',
    factcheck_json TEXT DEFAULT '{}',
    seo_json TEXT DEFAULT '{}',
    distribution_json TEXT DEFAULT '{}',
    status TEXT DEFAULT 'draft',        -- draft | needs_review | approved | published | blocked
    created_at TEXT NOT NULL,
    published_at TEXT,
    UNIQUE(publication, slug)
);
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY,
    publication TEXT NOT NULL,
    subject TEXT NOT NULL,
    body_html TEXT NOT NULL,
    article_ids TEXT NOT NULL,
    status TEXT DEFAULT 'draft',        -- draft | sent
    created_at TEXT NOT NULL,
    sent_at TEXT
);
-- Every measurable thing: pageview, signup, open, click, affiliate_conversion, unsubscribe
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    publication TEXT NOT NULL,
    kind TEXT NOT NULL,
    value REAL DEFAULT 1,
    source TEXT,                        -- channel attribution: seo, reddit, referral, ads...
    meta_json TEXT DEFAULT '{}',
    occurred_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS costs (
    id INTEGER PRIMARY KEY,
    publication TEXT NOT NULL,
    category TEXT NOT NULL,             -- llm | email | hosting | domain | ads | other
    amount_usd REAL NOT NULL,
    detail TEXT,
    occurred_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revenue (
    id INTEGER PRIMARY KEY,
    publication TEXT NOT NULL,
    stream TEXT NOT NULL,               -- affiliate | sponsorship | ads | product | subscription
    amount_usd REAL NOT NULL,
    detail TEXT,
    occurred_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str | None = None) -> sqlite3.Connection:
    path = path or os.environ.get("LC_DB", "data/lettercenter.db")
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def record_event(conn, publication: str, kind: str, value: float = 1, source: str | None = None, **meta) -> None:
    conn.execute(
        "INSERT INTO events (publication, kind, value, source, meta_json, occurred_at) VALUES (?,?,?,?,?,?)",
        (publication, kind, value, source, json.dumps(meta), now()),
    )
    conn.commit()


def record_cost(conn, publication: str, category: str, amount_usd: float, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO costs (publication, category, amount_usd, detail, occurred_at) VALUES (?,?,?,?,?)",
        (publication, category, amount_usd, detail, now()),
    )
    conn.commit()


def record_revenue(conn, publication: str, stream: str, amount_usd: float, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO revenue (publication, stream, amount_usd, detail, occurred_at) VALUES (?,?,?,?,?)",
        (publication, stream, amount_usd, detail, now()),
    )
    conn.commit()
