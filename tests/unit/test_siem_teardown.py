"""Unit tests for resource-scoped uninstall."""

from unittest.mock import MagicMock, call, patch

from humanbound_cli.siem.azure import teardown
from humanbound_cli.siem.azure.wiring import INSTALL_API_KEY_NAME

TD = "humanbound_cli.siem.azure.teardown"
CONNECTOR_URL = "https://conn.example.net/api/webhook"


def _client():
    c = MagicMock()
    c.organisation_id = "org-123"
    return c


def test_uninstall_is_resource_scoped():
    rclient = MagicMock()
    client = _client()
    client.get.return_value = {"data": []}
    client.list_api_keys.return_value = {"data": []}
    with (
        patch(f"{TD}._resource_client", return_value=rclient),
        patch(f"{TD}.read_deployment_outputs", return_value={"connectorUrl": CONNECTOR_URL}),
        patch(f"{TD}.deployed_resource_ids", return_value=["/sub/res1", "/sub/res2"]),
        patch(f"{TD}._delete_resource") as mock_delete,
    ):
        teardown.uninstall(MagicMock(), "sub-1", "rg-1", client)

    assert mock_delete.call_count == 2
    # Each deleted by (cred, resource_client, resource_id).
    assert [c.args[1] for c in mock_delete.call_args_list] == [rclient, rclient]
    assert [c.args[2] for c in mock_delete.call_args_list] == ["/sub/res1", "/sub/res2"]
    # The resource group itself is never deleted.
    rclient.resource_groups.begin_delete.assert_not_called()


def test_uninstall_removes_webhook_and_revokes_key():
    client = _client()
    client.get.return_value = {"data": [{"id": "wh-1", "url": CONNECTOR_URL}]}
    client.list_api_keys.return_value = {
        "data": [
            {"id": "key-1", "name": INSTALL_API_KEY_NAME},
            {"id": "key-other", "name": "Some other key"},
        ]
    }
    with (
        patch(f"{TD}._resource_client", return_value=MagicMock()),
        patch(f"{TD}.read_deployment_outputs", return_value={"connectorUrl": CONNECTOR_URL}),
        patch(f"{TD}.deployed_resource_ids", return_value=[]),
        patch(f"{TD}._delete_resource"),
    ):
        teardown.uninstall(MagicMock(), "sub-1", "rg-1", client)

    client.delete_webhook.assert_called_once_with("wh-1")
    client.delete_api_key.assert_called_once_with("key-1")


def test_uninstall_handles_no_install():
    client = _client()
    client.get.return_value = {"data": []}
    client.list_api_keys.return_value = {"data": []}
    with (
        patch(f"{TD}._resource_client", return_value=MagicMock()),
        patch(f"{TD}.read_deployment_outputs", return_value={}),
        patch(f"{TD}.deployed_resource_ids", return_value=[]),
        patch(f"{TD}._delete_resource") as mock_delete,
    ):
        teardown.uninstall(MagicMock(), "sub-1", "rg-1", client)

    mock_delete.assert_not_called()
    client.delete_webhook.assert_not_called()
