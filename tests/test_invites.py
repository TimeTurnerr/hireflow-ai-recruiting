"""Offline tests for invite delivery mode (mock vs live) and the reserved-domain guard."""
from unittest.mock import patch

from hireflow.app import tools
from hireflow.app.config import settings


def test_reserved_domains_detected():
    assert tools.is_reserved_email("aarav@example.com")
    assert tools.is_reserved_email("x@corp.test")
    assert not tools.is_reserved_email("someone@gmail.com")


def test_per_run_override_beats_server_default():
    with patch.object(settings, "mock_google_workspace", False):
        res = tools._send_invite_sync("a@gmail.com", "s", "b", "2026-12-21T10:00:00+05:30", mock=True)
    assert res["mock"] is True and res["status"] == "sent"


def test_live_mode_skips_reserved_domain_without_touching_google():
    with patch.object(tools, "_load_google_credentials", side_effect=AssertionError("must not call Google")):
        res = tools._send_invite_sync("aarav@example.com", "s", "b", "2026-12-21T10:00:00+05:30", mock=False)
    assert res["status"] == "skipped" and res["mock"] is False


def test_server_default_used_when_no_override():
    with patch.object(settings, "mock_google_workspace", True):
        res = tools._send_invite_sync("a@gmail.com", "s", "b", "2026-12-21T10:00:00+05:30")
    assert res["mock"] is True
