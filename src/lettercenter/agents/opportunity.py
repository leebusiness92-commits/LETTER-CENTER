"""Opportunity Intelligence: research and score candidate niches (0-100)."""

from __future__ import annotations

from ..llm import LLM
from . import NUM, STR, arr, obj

WEIGHTS = {"demand": 25, "monetization": 30, "competition": 20, "feasibility": 15}
RISK_MAX = 10

SCHEMA = obj(
    {
        "niche": STR,
        "demand": NUM,          # each sub-score 0-10
        "monetization": NUM,
        "competition": NUM,     # 10 = weak competition
        "feasibility": NUM,
        "risk": NUM,            # 10 = high risk (YMYL, legal, policy)
        "evidence": arr(obj({"point": STR, "source_url": STR})),
        "affiliate_programs": arr(obj({"name": STR, "commission": STR, "url": STR})),
        "sponsor_examples": arr(STR),
        "moat_idea": STR,       # the data/tool asset that makes this hard to copy
        "summary": STR,
    }
)


def total_score(card: dict) -> float:
    score = sum(card[k] / 10 * w for k, w in WEIGHTS.items())
    return round(max(0.0, score - card["risk"] / 10 * RISK_MAX), 1)


def score_niche(llm: LLM, niche: str) -> dict:
    card = llm.json(
        task="opportunity",
        effort="high",
        web_search=True,
        max_searches=10,
        system=(
            "You are a media-business analyst evaluating niches for a newsletter + website. "
            "Be skeptical and evidence-based; cite a URL for every evidence point. Never invent "
            "commission rates or traffic numbers - say 'unknown' instead."
        ),
        prompt=(
            f"Evaluate the niche: {niche}\n\nScore 0-10 each: demand (search volume, trend, community size), "
            "monetization (affiliate payouts, buyer intent, sponsor CPMs), competition (10 = weak incumbents), "
            "feasibility (can AI + public sources produce genuinely useful content), risk (10 = YMYL/legal/policy "
            "exposure). Name real affiliate programs and newsletters/sponsors in the space, and propose a moat: "
            "a data asset or tool (tracker, comparison database, calculator) we could build."
        ),
        schema=SCHEMA,
        offline=lambda: {
            "niche": niche, "demand": 5, "monetization": 5, "competition": 5, "feasibility": 5, "risk": 2,
            "evidence": [], "affiliate_programs": [], "sponsor_examples": [],
            "moat_idea": "offline", "summary": "Offline placeholder scorecard.",
        },
    )
    card["total"] = total_score(card)
    return card
