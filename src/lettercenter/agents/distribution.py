"""Distribution Agent: repurpose each article for the channels where readers actually are.

Posts are drafted for human posting at first. Communities punish spam, so posts must
add value on their own and follow each community's self-promotion rules.
"""

from __future__ import annotations

from ..config import Publication
from ..llm import FAST_MODEL, LLM
from . import STR, arr, obj, pub_context

SCHEMA = obj({"posts": arr(obj({"channel": STR, "community": STR, "text": STR}))})


def draft_posts(llm: LLM, pub: Publication, article: dict, url: str) -> dict:
    channels = pub.distribution.get("channels", [])
    communities = pub.distribution.get("communities", [])
    return llm.json(
        task="distribution",
        model=FAST_MODEL,
        effort="medium",
        system=pub_context(pub),
        prompt=(
            f"Draft posts for this article on these channels: {channels}. "
            f"The communities {communities} are subreddits: write one reddit post per subreddit, "
            "with that subreddit as its community. For every other channel write one post and leave community empty. "
            "Each post must be useful on its own: share the key insight, not just a link. "
            "Reddit: no marketing tone, link only at the end and only if allowed. "
            "X: a short thread. LinkedIn: a story-led post.\n\n"
            f"Title: {article['title']}\nURL: {url}\n\n{article['body_markdown'][:5000]}"
        ),
        schema=SCHEMA,
        offline=lambda: {
            "posts": [{"channel": c, "community": "", "text": f"{article['title']}: {article['newsletter_blurb']} {url}"} for c in channels]
        },
    )
