"""Unit tests for Humanbound-side wiring (install API key + webhook upsert)."""

from unittest.mock import MagicMock

from humanbound_cli.commands.webhooks import ALL_EVENT_TYPES, EXPLICIT_ONLY_EVENT_TYPES
from humanbound_cli.siem.azure import wiring
from humanbound_cli.siem.azure.wiring import SIEM_EVENT_TYPES

CONNECTOR_URL = "https://conn.example.net/api/events"


def _client(**overrides):
    c = MagicMock()
    c.organisation_id = "org-123"
    for k, v in overrides.items():
        setattr(c, k, v)
    return c


def test_mint_api_key_returns_id_and_value():
    c = _client()
    c.create_api_key.return_value = {"id": "key-1", "key": "hb_secretvalue"}
    key_id, key_value = wiring.mint_install_api_key(c)
    assert key_id == "key-1"
    assert key_value == "hb_secretvalue"
    c.create_api_key.assert_called_once()
    # Least privilege: the install key is scoped to the install organisation.
    _, kwargs = c.create_api_key.call_args
    assert kwargs.get("organisations") == ["org-123"]
    assert kwargs.get("scope") == "write"


def test_revoke_calls_delete_api_key():
    c = _client()
    wiring.revoke_install_api_key(c, "key-1")
    c.delete_api_key.assert_called_once_with("key-1")


def test_upsert_creates_when_absent():
    c = _client()
    c.get.return_value = {"data": []}
    c.create_webhook.return_value = {"id": "wh-new"}
    wid = wiring.upsert_webhook(c, CONNECTOR_URL, "sekret", SIEM_EVENT_TYPES)
    assert wid == "wh-new"
    c.create_webhook.assert_called_once()
    c.put.assert_not_called()


def test_upsert_updates_when_url_matches():
    c = _client()
    c.get.return_value = {"data": [{"id": "wh-existing", "url": CONNECTOR_URL}]}
    wid = wiring.upsert_webhook(c, CONNECTOR_URL, "sekret", SIEM_EVENT_TYPES)
    assert wid == "wh-existing"
    # Converges in place — no second webhook is created.
    c.create_webhook.assert_not_called()
    c.put.assert_called_once()
    put_path = c.put.call_args.args[0]
    assert put_path == "organisations/org-123/webhooks/wh-existing"


def test_siem_event_types_are_valid_platform_events():
    assert SIEM_EVENT_TYPES
    assert set(SIEM_EVENT_TYPES).issubset(set(ALL_EVENT_TYPES) | set(EXPLICIT_ONLY_EVENT_TYPES))


def test_siem_install_subscribes_to_firewall_verdicts():
    assert "firewall.verdict" in SIEM_EVENT_TYPES


def test_firewall_verdict_is_not_a_default_webhook_event():
    assert "firewall.verdict" in EXPLICIT_ONLY_EVENT_TYPES
    assert "firewall.verdict" not in ALL_EVENT_TYPES
