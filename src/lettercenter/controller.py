"""Portfolio Controller: per-publication metrics and scale / improve / pause / kill calls.

Early on, lists are too small for statistically meaningful A/B tests, so this uses
simple, explainable rules. Experiments come later, once lists pass ~2,000 subscribers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from .config import Publication


@dataclass
class Metrics:
    publication: str
    status: str
    age_days: int
    articles: int
    pageviews: float
    signups: float
    unsubscribes: float
    subscribers: float
    sends: float
    opens: float
    clicks: float
    revenue: float
    cost: float
    signups_by_source: dict[str, float] = field(default_factory=dict)

    @property
    def profit(self) -> float:
        return self.revenue - self.cost

    @property
    def open_rate(self) -> float | None:
        return self.opens / self.sends if self.sends else None

    @property
    def click_rate(self) -> float | None:
        return self.clicks / self.opens if self.opens else None

    @property
    def signup_rate(self) -> float | None:
        return self.signups / self.pageviews if self.pageviews else None

    @property
    def cost_per_subscriber(self) -> float | None:
        return self.cost / self.signups if self.signups else None

    @property
    def revenue_per_subscriber(self) -> float | None:
        return self.revenue / self.subscribers if self.subscribers else None

    def as_dict(self) -> dict:
        d = asdict(self)
        for k in ("profit", "open_rate", "click_rate", "signup_rate", "cost_per_subscriber", "revenue_per_subscriber"):
            d[k] = getattr(self, k)
        return d


def _sum(conn, table: str, column: str, pub: str, where: str = "", args: tuple = ()) -> float:
    row = conn.execute(f"SELECT COALESCE(SUM({column}),0) FROM {table} WHERE publication=? {where}", (pub, *args)).fetchone()
    return float(row[0])


def metrics(conn, pub: Publication) -> Metrics:
    ev = lambda kind: _sum(conn, "events", "value", pub.slug, "AND kind=?", (kind,))  # noqa: E731
    first = conn.execute("SELECT MIN(created_at) FROM articles WHERE publication=?", (pub.slug,)).fetchone()[0]
    age = 0
    if first:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(first)).days
    by_source = {
        (r[0] or "unknown"): float(r[1])
        for r in conn.execute(
            "SELECT source, SUM(value) FROM events WHERE publication=? AND kind='signup' GROUP BY source", (pub.slug,)
        )
    }
    signups, unsubs = ev("signup"), ev("unsubscribe")
    return Metrics(
        publication=pub.slug,
        status=pub.status,
        age_days=age,
        articles=int(conn.execute("SELECT COUNT(*) FROM articles WHERE publication=? AND status='published'", (pub.slug,)).fetchone()[0]),
        pageviews=ev("pageview"),
        signups=signups,
        unsubscribes=unsubs,
        subscribers=max(0.0, signups - unsubs),
        sends=ev("email_delivered"),
        opens=ev("email_open"),
        clicks=ev("email_click"),
        revenue=_sum(conn, "revenue", "amount_usd", pub.slug),
        cost=_sum(conn, "costs", "amount_usd", pub.slug),
        signups_by_source=by_source,
    )


@dataclass
class Recommendation:
    action: str        # build | expand | improve | pause | kill
    reasons: list[str]


def recommend(m: Metrics) -> Recommendation:
    reasons: list[str] = []
    if m.status != "active":
        return Recommendation("hold", [f"Publication is {m.status}."])

    # Validation gate from the plan: by ~day 120 we need real traction.
    if m.age_days >= 120 and m.subscribers < 200 and m.revenue == 0:
        if m.signup_rate is not None and m.signup_rate >= 0.02:
            return Recommendation("improve", ["Low audience after 4 months but visitors convert well: traffic is the problem. Double down on distribution before deciding."])
        return Recommendation("kill" if m.age_days >= 180 else "pause", [f"{int(m.subscribers)} subscribers and no revenue after {m.age_days} days."])

    if m.subscribers >= 1000 and m.profit > 0:
        return Recommendation("expand", [f"{int(m.subscribers)} subscribers and ${m.profit:,.0f} profit. Increase output and test sponsorships."])

    if m.open_rate is not None and m.sends >= 200 and m.open_rate < 0.25:
        reasons.append(f"Open rate {m.open_rate:.0%} is below 25%: test subject lines and clean inactive subscribers.")
    if m.click_rate is not None and m.opens >= 200 and m.click_rate < 0.05:
        reasons.append(f"Click rate {m.click_rate:.0%} of opens: make issues more actionable.")
    if m.signup_rate is not None and m.pageviews >= 1000 and m.signup_rate < 0.01:
        reasons.append(f"Only {m.signup_rate:.1%} of visitors subscribe: improve the signup offer and placement.")
    if m.cost_per_subscriber is not None and m.signups >= 50 and m.revenue_per_subscriber is not None:
        if m.cost_per_subscriber > 3 * max(m.revenue_per_subscriber, 0.01):
            reasons.append(f"Each subscriber costs ${m.cost_per_subscriber:.2f} but earns ${m.revenue_per_subscriber:.2f} so far.")
    if reasons:
        return Recommendation("improve", reasons)
    return Recommendation("build", [f"Day {m.age_days}: keep publishing and distributing; not enough data to judge yet."])


def portfolio(conn, pubs: list[Publication]) -> list[dict]:
    out = []
    for pub in pubs:
        m = metrics(conn, pub)
        r = recommend(m)
        out.append({**m.as_dict(), "name": pub.name, "action": r.action, "reasons": r.reasons})
    return out
