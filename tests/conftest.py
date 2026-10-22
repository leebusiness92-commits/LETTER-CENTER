import pytest


@pytest.fixture(autouse=True)
def _no_records_push(monkeypatch):
    """Tests must never commit or push records."""
    monkeypatch.setenv("LC_RECORDS_SYNC", "0")
