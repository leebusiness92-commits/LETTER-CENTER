"""Agents: each is one focused LLM task with a JSON schema and an offline fallback."""

from __future__ import annotations

import re

from ..config import Publication


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80] or "untitled"


def obj(properties: dict, required: list[str] | None = None) -> dict:
    """JSON schema helper for structured outputs (strict objects)."""
    return {
        "type": "object",
        "properties": properties,
        "required": required if required is not None else list(properties),
        "additionalProperties": False,
    }


STR = {"type": "string"}
NUM = {"type": "number"}


def arr(items: dict) -> dict:
    return {"type": "array", "items": items}


def pub_context(pub: Publication) -> str:
    return (
        f"Publication: {pub.name} — {pub.tagline}\n"
        f"Audience: {pub.audience.strip()}\n"
        f"Voice: {pub.voice.strip()}"
    )
