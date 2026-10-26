import json
from dataclasses import replace
from pathlib import Path

import pytest

from lettercenter import affiliate_inbox, affiliates, db
from lettercenter.config import load_publication

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def pub():
    return replace(load_publication("power-station-weekly", ROOT / "publications"), status="active")


@pytest.fixture
def conn(pub):
    c = db.connect(":memory:")
    affiliates.ensure(c, pub)
    return c


def status(conn, pub, name):
    return next(p["status"] for p in affiliates.programs(conn, pub) if p["name"] == name)


@pytest.mark.parametrize("subject,body,outcome", [
    ("Your application to EcoFlow has been approved", "Welcome! You can now get links.", "approved"),
    ("Application update", "Unfortunately, Anker SOLIX has declined your application at this time.", "declined"),
    ("Action required", "Please provide additional information about your traffic sources.", "needs_reply"),
    ("[affiliatly] Your registration for affiliate program", "You have successfully registered as a partner for www.jackery.com.", "registered"),
    ("Changes made to account – CID 8109606", "You recently made some changes to your payment information.", "account"),
    ("Your approval status", "We regret to inform you that you have not been approved.", "declined"),
])
def test_classify(subject, body, outcome):
    assert affiliate_inbox.classify(subject, body) == outcome


def test_emails_update_program_status(conn, pub):
    msgs = [
        {"id": "1", "sender": "hello@affiliatly.com", "subject": "[affiliatly] Your registration for affiliate program",
         "body": "You have successfully registered as a partner for the affiliate program of www.jackery.com.", "date": "2026-10-26T04:21:28Z"},
        {"id": "2", "sender": "no-response@cj.com", "subject": "Your application has been approved",
         "body": "EcoFlow has approved your application to join their program.", "date": "2026-10-27T10:00:00Z"},
        {"id": "3", "sender": "no-response@cj.com", "subject": "Changes made to account", "body": "payment info changed",
         "date": "2026-10-26T05:00:00Z"},
    ]
    found = affiliate_inbox.import_messages(conn, pub, msgs)
    assert [(f["program"], f["outcome"], f["network"]) for f in found] == [
        ("Jackery", "registered", "Affiliatly"), ("EcoFlow", "approved", "CJ"), (None, "account", "CJ")]
    assert status(conn, pub, "Jackery") == "applied" and status(conn, pub, "EcoFlow") == "approved"
    assert affiliate_inbox.import_messages(conn, pub, msgs) == []            # same emails aren't imported twice
    later = [{"id": "4", "sender": "no-response@cj.com", "subject": "Application received", "body": "EcoFlow: application received",
              "date": "2026-10-28T10:00:00Z"}]
    affiliate_inbox.import_messages(conn, pub, later)
    assert status(conn, pub, "EcoFlow") == "approved"                         # a stray notice never downgrades an approval


def test_cloud_file_lines_are_parsed():
    text = json.dumps({"id": "a", "subject": "s"}) + "\n\nnot json\n" + json.dumps({"subject": "no id"}) + "\n"
    assert [m["id"] for m in affiliate_inbox.parse_lines(text)] == ["a"]


def test_imap_is_off_without_a_password(conn, pub, monkeypatch):
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    assert affiliate_inbox.check_imap(conn, pub) == []
