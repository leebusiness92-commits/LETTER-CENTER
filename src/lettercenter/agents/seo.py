"""SEO Agent: title tag, meta, keywords, internal links and FAQ for structured data."""

from __future__ import annotations

from ..config import Publication
from ..llm import FAST_MODEL, LLM
from . import STR, arr, obj, pub_context

SCHEMA = obj(
    {
        "title_tag": STR,
        "meta_description": STR,
        "primary_keyword": STR,
        "secondary_keywords": arr(STR),
        "internal_links": arr(obj({"slug": STR, "anchor_text": STR})),
        "faq": arr(obj({"question": STR, "answer": STR})),
    }
)


def optimize(llm: LLM, pub: Publication, article: dict, existing: list[dict]) -> dict:
    catalog = "\n".join(f"- {a['slug']}: {a['title']}" for a in existing) or "(none yet)"
    n_links = int(pub.seo.get("internal_links_per_article", 3))
    result = llm.json(
        task="seo",
        model=FAST_MODEL,
        effort="medium",
        system=pub_context(pub) + "\n\nYou are the SEO editor. Optimize for searcher intent, not keyword stuffing.",
        prompt=(
            f"Article: {article['title']}\nCurrent meta: {article['meta_description']}\n\n"
            f"{article['body_markdown'][:6000]}\n\n"
            "Return a title tag (<= 60 chars), meta description (<= 155 chars), keywords, "
            f"up to {n_links} internal links chosen ONLY from this catalog, and 3 FAQ items answered "
            f"from the article.\n\nCatalog:\n{catalog}"
        ),
        schema=SCHEMA,
        offline=lambda: {
            "title_tag": article["title"][:60],
            "meta_description": article["meta_description"][:155],
            "primary_keyword": article["title"].lower(),
            "secondary_keywords": [],
            "internal_links": [{"slug": a["slug"], "anchor_text": a["title"]} for a in existing[:n_links]],
            "faq": [],
        },
    )
    valid = {a["slug"] for a in existing}
    result["internal_links"] = [l for l in result["internal_links"] if l["slug"] in valid][:n_links]
    return result
