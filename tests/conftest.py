import pytest


@pytest.fixture(autouse=True)
def _sandbox(monkeypatch):
    """Tests never push records, start real Claude Code sessions, or read a real inbox."""
    monkeypatch.setenv("LC_RECORDS_SYNC", "0")
    monkeypatch.setenv("LC_NO_AGENTS", "1")
    monkeypatch.setenv("LC_NO_INBOX", "1")
