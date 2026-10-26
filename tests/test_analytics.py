from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from lettercenter import analytics
from lettercenter.config import load_publication

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def pub():
    return replace(load_publication("power-station-weekly", ROOT / "publications"), status="active")


def group(visits, views=None, **dims):
    return {"count": views if views is not None else visits, "sum": {"visits": visits}, "dimensions": dims}


def test_parse_builds_the_view(pub):
    now = datetime(2026, 10, 26, 9, 30, tzinfo=timezone.utc)
    days = {f"d{i}": [group(30 if i == 9 else 0)] if i == 9 else [] for i in range(analytics.DAYS_SHOWN)}
    data = {"viewer": {"accounts": [{
        "live": [group(1)], "today": [group(4, 5)], "week": [group(75, 79)], **days,
        "pages": [group(0, 77, requestPath="/")],
        "sources": [group(69, refererHost=""), group(3, refererHost="www.pinterest.com"),
                    group(2, refererHost="pin.it.pinterest.com"), group(1, refererHost="www.google.com"),
                    group(2, refererHost="www.powerstationweekly.com")],
        "countries": [group(0, 48, countryName="US")], "devices": [group(0, 62, deviceType="desktop")],
    }]}}
    v = analytics.parse(data, pub, now)
    assert v["live"] == {"visits": 1, "views": 1} and v["today"]["views"] == 5 and v["week"]["visits"] == 75
    assert len(v["daily"]) == 14 and v["daily"][9]["visits"] == 30 and v["daily"][-1]["date"] == "2026-10-26"
    assert v["sources"][0] == {"name": "Direct / typed in", "visits": 71}     # own domain counts as direct
    assert {"name": "Pinterest", "visits": 5} in v["sources"] and {"name": "Google", "visits": 1} in v["sources"]


def test_without_cloudflare_it_says_why(pub, monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    v = analytics.visitors(pub)
    assert v["ok"] is False and "Cloudflare" in v["reason"]


def test_query_asks_each_day_separately():
    # long ranges come back sampled, so the chart must be built from one small window per day
    assert analytics.QUERY.count("datetime_lt: $e") == analytics.DAYS_SHOWN
