"""Fact-Check Agent: verify claims against the source pack, plus hard rule checks."""

from __future__ import annotations

import json
import re

from ..config import Publication
from ..llm import LLM
from . import STR, arr, obj

SCHEMA = obj(
    {
        "verdict": {"type": "string", "enum": ["pass", "revise", "block"]},
        "issues": arr(obj({"claim": STR, "problem": STR, "fix": STR})),
    }
)

SYSTEM = """You are a strict fact-checker for a publication that lives on reader trust.
Check every factual claim in the article (numbers, prices, features, dates, quotes,
comparisons) against the source pack. A claim passes only if the pack supports it.
- verdict "pass": no unsupported or wrong claims.
- verdict "revise": fixable problems; list each with a concrete fix.
- verdict "block": the article is fundamentally unsupported, misleading, or unsafe advice."""


def rule_checks(pub: Publication, article: dict, pack: dict) -> list[dict]:
    """Deterministic checks that never depend on the model."""
    issues = []
    body = article["body_markdown"]
    words = len(body.split())
    if words < pub.min_words * 0.8:
        issues.append({"claim": "length", "problem": f"{words} words; target {pub.min_words}", "fix": "Expand with useful detail from the pack."})
    allowed = {s["url"] for s in pack.get("sources", [])} | {f["source_url"] for f in pack.get("facts", [])}
    for url in re.findall(r"\]\((https?://[^)\s]+)\)", body):
        if url not in allowed:
            issues.append({"claim": url, "problem": "Link not in the source pack (possibly invented).", "fix": "Remove or replace with a pack source."})
    if not re.search(r"\]\(https?://", body):
        issues.append({"claim": "citations", "problem": "No cited sources.", "fix": "Cite pack sources inline."})
    return issues


def factcheck(llm: LLM, pub: Publication, article: dict, pack: dict) -> dict:
    result = llm.json(
        task="factcheck",
        effort="high",
        system=SYSTEM,
        prompt=(
            f"Source pack:\n{json.dumps(pack, indent=1)}\n\n"
            f"Article: {article['title']}\n\n{article['body_markdown']}"
        ),
        schema=SCHEMA,
        offline=lambda: {"verdict": "pass", "issues": []},
    )
    hard = rule_checks(pub, article, pack)
    if hard and result["verdict"] == "pass":
        result["verdict"] = "revise"
    result["issues"] = result["issues"] + hard
    return result
