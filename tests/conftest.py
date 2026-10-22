import pytest


@pytest.fixture(autouse=True)
def _sandbox(monkeypatch):
    """Tests never push records or start real Claude Code sessions."""
    monkeypatch.setenv("LC_RECORDS_SYNC", "0")
    monkeypatch.setenv("LC_NO_AGENTS", "1")
