import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from lettercenter import db, newsletter, pipeline, site
from lettercenter.agents.factcheck import rule_checks
from lettercenter.agents.opportunity import total_score
from lettercenter.config import load_env, load_publication
from lettercenter.controller import metrics, recommend

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def pub():
    # The template may be paused in its config; tests always exercise it as active.
    return replace(load_publication("ai-tools-weekly", ROOT / "publications"), status="active")


@pytest.fixture
def conn(monkeypatch):
    monkeypatch.setenv("LC_OFFLINE", "1")
    return db.connect(":memory:")


def test_full_offline_pipeline(conn, pub, tmp_path):
    results = pipeline.run(conn, pub, n_articles=2)
    assert len(results) == 2
    assert all(r["status"] == "needs_review" for r in results)  # approval required by config

    for r in results:
        assert pipeline.approve(conn, pub.slug, r["slug"])
    assert pipeline.publish_approved(conn, pub.slug) == 2

    out = site.build(conn, pub, tmp_path / "build")
    assert (out / "index.html").exists()
    assert len(json.loads((out / "search.json").read_text())) == 2
    assert (out / results[0]["slug"] / "index.html").exists()

    issue = newsletter.build_issue(conn, pub)
    assert issue and issue["articles"] == 2
    ref = newsletter.send(conn, pub, issue, newsletter.FileProvider(tmp_path / "outbox"))
    assert Path(ref).exists()
    assert newsletter.build_issue(conn, pub) is None  # nothing new to send


def test_factcheck_flags_invented_links(pub):
    pack = {"sources": [{"title": "a", "url": "https://real.example/a"}], "facts": []}
    body = " ".join(["word"] * 1000) + " [fake](https://invented.example/x) [ok](https://real.example/a)"
    issues = rule_checks(pub, {"body_markdown": body}, pack)
    assert any("invented" in i["problem"] for i in issues)
    assert not any(i["claim"] == "https://real.example/a" for i in issues)


def test_affiliate_links_and_disclosure(pub):
    body, used = site.insert_affiliate_links(pub, "We tested ExampleTool for a month.")
    assert used and "](https://example.com/?ref=aitw)" in body


def test_niche_score_bounds():
    card = {"demand": 10, "monetization": 10, "competition": 10, "feasibility": 10, "risk": 0}
    assert total_score(card) == 90
    assert total_score({**card, "risk": 10}) == 80


def test_controller_recommendations(conn, pub):
    m = metrics(conn, pub)
    assert recommend(m).action == "build"
    m.age_days, m.subscribers, m.revenue, m.cost = 200, 50, 0, 120
    assert recommend(m).action == "kill"
    m.age_days, m.subscribers, m.revenue, m.cost = 150, 1500, 900, 300
    assert recommend(m).action == "expand"


@pytest.mark.parametrize("slug", ["power-station-weekly", "secure-stack", "homelab-digest"])
def test_landing_pages_build(slug, tmp_path):
    pub = load_publication(slug, ROOT / "publications")
    out = site.build_landing(pub, tmp_path)
    html = (out / "index.html").read_text()
    assert pub.landing["headline"] in html.replace("&#39;", "'")
    assert 'name="utm_source"' in html


def test_landing_uses_shared_web3forms_key(tmp_path):
    # No publication form of its own, so the shared Web3Forms key is used.
    pub = replace(load_publication("power-station-weekly", ROOT / "publications"), email={})
    html = (site.build_landing(pub, tmp_path, network={"web3forms_access_key": "test-key-123"}) / "index.html").read_text()
    assert "api.web3forms.com/submit" in html and '"test-key-123"' in html
    assert '"power-station-weekly"' in html and "no signup form connected" not in html


def test_load_env_strips_values_and_keeps_real_env(tmp_path, monkeypatch):
    monkeypatch.delenv("LC_TEST_KEY", raising=False)
    monkeypatch.setenv("LC_TEST_SET", "real")
    env = tmp_path / ".env"
    env.write_text("# comment\nLC_TEST_KEY= sk-ant-abc \nLC_TEST_SET=from-file\n", encoding="utf-8")
    load_env(env)
    assert os.environ["LC_TEST_KEY"] == "sk-ant-abc"
    assert os.environ["LC_TEST_SET"] == "real"
    monkeypatch.delenv("LC_TEST_KEY")
