"""Unit tests for the synthetic health-check verifier."""

import hashlib
import hmac
import json
from unittest.mock import MagicMock, patch

from humanbound_cli.siem.azure import verifier

VER = "humanbound_cli.siem.azure.verifier"
SECRET = "0" * 64
CONNECTOR_URL = "https://conn.example.net/api/webhook"


def test_healthcheck_signature_matches():
    with patch(f"{VER}.requests.post") as mock_post:
        mock_post.return_value = MagicMock(status_code=200)
        delivery_id = verifier.send_healthcheck(CONNECTOR_URL, SECRET)

    assert mock_post.call_count == 1
    _, kwargs = mock_post.call_args
    body = kwargs["data"]
    headers = kwargs["headers"]

    expected = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    assert headers["X-Humanbound-Signature"] == expected
    assert headers["X-Humanbound-Event"] == "connector.healthcheck"
    # The delivery id is carried in the body so the row can be correlated.
    payload = json.loads(body)
    assert payload["event_type"] == "connector.healthcheck"
    assert payload["data"]["delivery_id"] == delivery_id


def _logs_client_with_rows(rows):
    client = MagicMock()
    resp = MagicMock()
    table = MagicMock()
    table.rows = rows
    resp.tables = [table]
    client.query_workspace.return_value = resp
    return client


def test_poll_returns_true_when_row_present():
    client = _logs_client_with_rows([["connector.healthcheck"]])
    with patch(f"{VER}._logs_client", return_value=client):
        assert verifier.poll_until_seen(MagicMock(), "ws-guid", "deliv-1", timeout_s=5) is True
    client.query_workspace.assert_called()


def test_poll_times_out_returns_false():
    client = _logs_client_with_rows([])  # never any rows
    with patch(f"{VER}._logs_client", return_value=client):
        assert verifier.poll_until_seen(MagicMock(), "ws-guid", "deliv-1", timeout_s=0) is False


def test_resolve_workspace_id_reads_customer_id():
    resp = MagicMock(status_code=200)
    resp.json.return_value = {"properties": {"customerId": "cust-guid-123"}}
    with (
        patch(f"{VER}._arm_token", return_value="tok"),
        patch(f"{VER}.requests.get", return_value=resp) as mock_get,
    ):
        guid = verifier.resolve_workspace_id(MagicMock(), "sub-1", "rg-1", "la-humanbound")
    assert guid == "cust-guid-123"
    assert "Microsoft.OperationalInsights/workspaces/la-humanbound" in mock_get.call_args.args[0]
