"""Research Agent: build a cited source pack for one topic using web search."""

from __future__ import annotations

from ..config import Publication
from ..llm import LLM
from . import STR, arr, obj, pub_context

SCHEMA = obj(
    {
        "summary": STR,
        "facts": arr(obj({"claim": STR, "source_url": STR})),
        "sources": arr(obj({"title": STR, "url": STR})),
        "open_questions": arr(STR),
    }
)


def research(llm: LLM, pub: Publication, topic: dict) -> dict:
    return llm.json(
        task="research",
        effort="high",
        web_search=True,
        max_searches=8,
        system=pub_context(pub) + "\n\nYou are the research desk. You never invent facts or URLs.",
        prompt=(
            f"Topic: {topic['title']}\nAngle: {topic.get('summary') or ''}\n\n"
            "Research this for an article. Prefer primary sources (official docs, pricing pages, "
            "changelogs, studies) over blog roundups. Every fact must cite the URL it came from. "
            "Include current pricing and limitations where relevant. List anything you could not verify "
            "under open_questions."
        ),
        schema=SCHEMA,
        offline=lambda: {
            "summary": f"Offline research pack for {topic['title']}.",
            "facts": [
                {"claim": f"{topic['title']} is a topic our audience searches for.", "source_url": "https://example.com/source-1"},
                {"claim": "Pricing and features change often, so check before buying.", "source_url": "https://example.com/source-2"},
            ],
            "sources": [
                {"title": "Example source 1", "url": "https://example.com/source-1"},
                {"title": "Example source 2", "url": "https://example.com/source-2"},
            ],
            "open_questions": [],
        },
    )
