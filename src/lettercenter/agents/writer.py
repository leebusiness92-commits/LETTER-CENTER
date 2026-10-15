"""Writing Agent: turn a source pack into an article + newsletter blurb, and revise on feedback."""

from __future__ import annotations

import json

from ..config import Publication
from ..llm import LLM
from . import STR, obj, pub_context, slugify

SCHEMA = obj({"title": STR, "meta_description": STR, "body_markdown": STR, "newsletter_blurb": STR})

RULES = """Rules:
- Use only facts from the source pack. Cite inline as markdown links to the source URL.
- If the pack can't support a claim, leave it out. Never invent numbers, quotes or URLs.
- Be genuinely useful: concrete steps, comparisons, trade-offs, who it's NOT for.
- Use H2/H3 headings, short paragraphs, and a clear verdict or next step.
- Do not include the article title as an H1 in the body.
- newsletter_blurb: 60-90 words that make a subscriber want to click."""


def write(llm: LLM, pub: Publication, topic: dict, pack: dict) -> dict:
    result = llm.json(
        task="write",
        effort="high",
        system=pub_context(pub) + "\n\n" + RULES,
        prompt=(
            f"Write an article of at least {pub.min_words} words.\n"
            f"Topic: {topic['title']}\nAngle: {topic.get('summary') or ''}\n\n"
            f"Source pack (JSON):\n{json.dumps(pack, indent=1)}"
        ),
        schema=SCHEMA,
        offline=lambda: _offline_article(pub, topic, pack),
    )
    result["slug"] = slugify(result["title"])
    return result


def revise(llm: LLM, pub: Publication, article: dict, pack: dict, issues: list[dict]) -> dict:
    result = llm.json(
        task="revise",
        effort="high",
        system=pub_context(pub) + "\n\n" + RULES,
        prompt=(
            "A fact-checker flagged problems. Fix every issue: correct it from the source pack or "
            "remove the claim. Keep everything else.\n\n"
            f"Issues:\n{json.dumps(issues, indent=1)}\n\n"
            f"Source pack:\n{json.dumps(pack, indent=1)}\n\n"
            f"Article title: {article['title']}\n\nArticle body:\n{article['body_markdown']}"
        ),
        schema=SCHEMA,
        offline=lambda: {k: article[k] for k in SCHEMA["properties"]},
    )
    result["slug"] = article["slug"]
    return result


def _offline_article(pub: Publication, topic: dict, pack: dict) -> dict:
    cites = "\n".join(f"- [{s['title']}]({s['url']})" for s in pack["sources"])
    para = (
        f"This is offline placeholder text for {topic['title']}. In live mode the writing agent "
        f"produces a full, cited article for {pub.name} readers. "
    )
    body = "\n\n".join(
        [
            "## The short answer\n\n" + para * 3,
            "## What matters most\n\n" + para * 4,
            "## Who this is not for\n\n" + para * 3,
            "## Verdict\n\n" + para * 2,
            "## Sources\n\n" + cites,
        ]
    )
    title = topic["title"].strip().title()
    return {
        "title": title,
        "meta_description": f"{title}: a practical, no-hype guide from {pub.name}.",
        "body_markdown": body,
        "newsletter_blurb": f"New this week: {title}. What actually matters, and who should skip it.",
    }
