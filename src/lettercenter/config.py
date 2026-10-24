"""Load per-publication config. A publication is a folder with publication.yaml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PUBLICATIONS_DIR = Path("publications")


@dataclass
class Publication:
    slug: str
    name: str
    tagline: str
    audience: str
    voice: str
    domain: str = ""
    status: str = "active"
    brand: dict[str, Any] = field(default_factory=dict)
    sources: dict[str, list[str]] = field(default_factory=dict)
    seed_keywords: list[str] = field(default_factory=list)
    schedule: dict[str, Any] = field(default_factory=dict)
    content_types: list[str] = field(default_factory=list)
    seo: dict[str, Any] = field(default_factory=dict)
    monetization: dict[str, Any] = field(default_factory=dict)
    distribution: dict[str, Any] = field(default_factory=dict)
    email: dict[str, Any] = field(default_factory=dict)
    review: dict[str, Any] = field(default_factory=dict)
    analytics: dict[str, Any] = field(default_factory=dict)
    landing: dict[str, Any] = field(default_factory=dict)
    deploy: dict[str, Any] = field(default_factory=dict)
    social: dict[str, str] = field(default_factory=dict)

    @property
    def requires_approval(self) -> bool:
        return bool(self.review.get("require_human_approval", True))

    @property
    def min_words(self) -> int:
        return int(self.seo.get("min_words", 800))


REQUIRED = ("slug", "name", "tagline", "audience", "voice")


def load_publication(slug: str, base: Path = PUBLICATIONS_DIR) -> Publication:
    path = base / slug / "publication.yaml"
    if not path.exists():
        raise FileNotFoundError(f"No publication config at {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    missing = [k for k in REQUIRED if not data.get(k)]
    if missing:
        raise ValueError(f"{path}: missing required fields {missing}")
    known = Publication.__dataclass_fields__.keys()
    return Publication(**{k: v for k, v in data.items() if k in known})


def load_env(path: Path = Path(".env")) -> None:
    """Load KEY=value lines from .env into the environment. Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def load_network(path: Path = Path("network.yaml")) -> dict[str, Any]:
    """Settings shared by every publication (e.g. the signup form key)."""
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}


def list_publications(base: Path = PUBLICATIONS_DIR) -> list[Publication]:
    if not base.exists():
        return []
    return [
        load_publication(p.name, base)
        for p in sorted(base.iterdir())
        if (p / "publication.yaml").exists()
    ]
