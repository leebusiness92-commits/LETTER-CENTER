"""Thin Claude wrapper: structured JSON output, optional web search, cost logging.

Offline mode (no credentials, or LC_OFFLINE=1) calls the agent-supplied
`offline` function instead, so the whole pipeline runs and is testable for free.
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable

from . import db

WRITER_MODEL = "claude-opus-5-5"   # writing, fact-checking, research
FAST_MODEL = "claude-haiku-5-5"    # triage, classification, short rewrites

# USD per million tokens (input, output). Keep in sync with Anthropic pricing.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
WEB_SEARCH_USD = 0.01  # per search request

# Models that accept server-side refusal fallbacks.
FALLBACK_MODELS = {"claude-opus-5-5"}


class LLMError(RuntimeError):
    pass


def offline_mode() -> bool:
    if os.environ.get("LC_OFFLINE") == "1":
        return True
    return not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


class LLM:
    def __init__(self, conn, publication: str):
        self.conn = conn
        self.publication = publication
        self.offline = offline_mode()
        self._client = None

    @property
    def client(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic()
        return self._client

    def json(
        self,
        task: str,
        system: str,
        prompt: str,
        schema: dict[str, Any],
        offline: Callable[[], dict[str, Any]],
        model: str = WRITER_MODEL,
        effort: str = "medium",
        web_search: bool = False,
        max_searches: int = 5,
    ) -> dict[str, Any]:
        """Run one task and return JSON matching `schema`."""
        if self.offline:
            return offline()

        params: dict[str, Any] = {
            "model": model,
            "max_tokens": 16000,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        }
        if web_search:
            params["tools"] = [{"type": "web_search_20260209", "name": "web_search", "max_uses": max_searches}]
        if model in FALLBACK_MODELS:
            # Re-run declined requests on a fallback model server-side.
            params["betas"] = ["server-side-fallback-2026-07-01"]
            params["fallbacks"] = "default"

        response = self._create(params)
        # Server tools can pause long turns; resend to let the model continue.
        for _ in range(5):
            if response.stop_reason != "pause_turn":
                break
            params["messages"] = params["messages"][:1] + [{"role": "assistant", "content": response.content}]
            response = self._create(params)

        if response.stop_reason == "refusal":
            raise LLMError(f"{task}: request declined ({getattr(response, 'stop_details', None)})")
        if response.stop_reason == "max_tokens":
            raise LLMError(f"{task}: output truncated at max_tokens")

        text = next((b.text for b in reversed(response.content) if b.type == "text"), None)
        if text is None:
            raise LLMError(f"{task}: no text in response")
        return json.loads(text)

    def _create(self, params: dict[str, Any]):
        if "betas" in params:
            response = self.client.beta.messages.create(**params)
        else:
            response = self.client.messages.create(**params)
        self._log_cost(params["model"], response)
        return response

    def _log_cost(self, model: str, response) -> None:
        usage = response.usage
        price_in, price_out = PRICES.get(response.model or model, PRICES[WRITER_MODEL])
        tokens_in = (usage.input_tokens or 0) + (getattr(usage, "cache_creation_input_tokens", 0) or 0) * 1.25
        tokens_in += (getattr(usage, "cache_read_input_tokens", 0) or 0) * 0.1
        cost = tokens_in / 1e6 * price_in + (usage.output_tokens or 0) / 1e6 * price_out
        server = getattr(usage, "server_tool_use", None)
        searches = getattr(server, "web_search_requests", 0) or 0 if server else 0
        cost += searches * WEB_SEARCH_USD
        db.record_cost(self.conn, self.publication, "llm", round(cost, 6), f"{model} in={usage.input_tokens} out={usage.output_tokens} searches={searches}")
