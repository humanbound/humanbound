"""Unit tests for the Azure stack deployer + signing-secret resolution."""

from unittest.mock import MagicMock, patch

import pytest

from humanbound_cli.siem.azure import deployer
from humanbound_cli.siem.azure.deployer import DeployOutputs

DEP = "humanbound_cli.siem.azure.deployer"


ARM_OUTPUTS = {
    "connectorUrl": "https://conn.example.net/api/events",
    "connectorHbScanUrl": "https://conn.example.net/api/hbscan",
    "workspaceName": "la-humanbound",
    "keyVaultName": "kvhbabc123",
    "cisoDashboardUrl": "https://portal.azure.com/#@/dashboard/arm/subscriptions/sub-1/ciso",
}


def _succeeded_deployment(outputs: dict) -> MagicMock:
    resp = MagicMock(status_code=200)
    resp.json.return_value = {
        "properties": {
            "provisioningState": "Succeeded",
            "outputs": {k: {"value": v} for k, v in outputs.items()},
        }
    }
    return resp


def test_deploy_returns_outputs():
    put = MagicMock(status_code=201)
    get = _succeeded_deployment(ARM_OUTPUTS)
    with (
        patch(f"{DEP}._arm_token", return_value="tok"),
        patch(f"{DEP}.requests.put", return_value=put) as mock_put,
        patch(f"{DEP}.requests.get", return_value=get),
    ):
        out = deployer.deploy(MagicMock(), "sub-1", "rg-1", {"workspaceName": "la-humanbound"})
    assert isinstance(out, DeployOutputs)
    assert out.connector_url == "https://conn.example.net/api/events"
    assert out.hbscan_url == "https://conn.example.net/api/hbscan"
    assert out.workspace_name == "la-humanbound"
    assert out.vault_name == "kvhbabc123"
    # dashboard_url comes straight from the ARM cisoDashboardUrl output.
    assert out.dashboard_url == "https://portal.azure.com/#@/dashboard/arm/subscriptions/sub-1/ciso"
    # The deployment targets the Resource Manager deployments REST endpoint.
    assert "Microsoft.Resources/deployments" in mock_put.call_args.args[0]


def test_deploy_is_incremental():
    put = MagicMock(status_code=201)
    get = _succeeded_deployment(ARM_OUTPUTS)
    with (
        patch(f"{DEP}._arm_token", return_value="tok"),
        patch(f"{DEP}.requests.put", return_value=put) as mock_put,
        patch(f"{DEP}.requests.get", return_value=get),
    ):
        deployer.deploy(MagicMock(), "sub-1", "rg-1", {"workspaceName": "la-humanbound"})
    body = mock_put.call_args.kwargs["json"]
    assert body["properties"]["mode"] == "Incremental"


def test_deploy_raises_on_failed_state():
    put = MagicMock(status_code=201)
    get = MagicMock(status_code=200)
    get.json.return_value = {"properties": {"provisioningState": "Failed", "error": {"code": "X"}}}
    with (
        patch(f"{DEP}._arm_token", return_value="tok"),
        patch(f"{DEP}.requests.put", return_value=put),
        patch(f"{DEP}.requests.get", return_value=get),
        pytest.raises(RuntimeError),
    ):
        deployer.deploy(MagicMock(), "sub-1", "rg-1", {"workspaceName": "la-humanbound"})


def test_resolve_secret_reuses_existing():
    with patch(f"{DEP}._read_vault_secret", return_value="stored-secret-value"):
        secret = deployer.resolve_signing_secret(MagicMock(), "sub-1", "rg-1", "kvhbabc123")
    assert secret == "stored-secret-value"


def test_resolve_secret_generates_when_absent():
    secret = deployer.resolve_signing_secret(MagicMock(), "sub-1", "rg-1", None)
    assert len(secret) == 64
    int(secret, 16)  # must be valid hex


def test_resolve_secret_generates_when_vault_read_fails():
    with patch(f"{DEP}._read_vault_secret", side_effect=RuntimeError("not found")):
        secret = deployer.resolve_signing_secret(MagicMock(), "sub-1", "rg-1", "kvhbabc123")
    assert len(secret) == 64
    int(secret, 16)


def test_ensure_resource_group_creates_when_absent():
    client = MagicMock()
    client.resource_groups.check_existence.return_value = False
    with patch(f"{DEP}._resource_client", return_value=client):
        deployer.ensure_resource_group(MagicMock(), "sub-1", "rg-1", "westeurope")
    client.resource_groups.create_or_update.assert_called_once()


def test_ensure_resource_group_skips_when_present():
    client = MagicMock()
    client.resource_groups.check_existence.return_value = True
    with patch(f"{DEP}._resource_client", return_value=client):
        deployer.ensure_resource_group(MagicMock(), "sub-1", "rg-1", "westeurope")
    client.resource_groups.create_or_update.assert_not_called()


def test_find_existing_vault_name_returns_managed_vault():
    client = MagicMock()
    client.resource_groups.check_existence.return_value = True
    vault = MagicMock()
    vault.name = "kvhbabc123"
    client.resources.list_by_resource_group.return_value = [vault]
    with patch(f"{DEP}._resource_client", return_value=client):
        name = deployer.find_existing_vault_name(MagicMock(), "sub-1", "rg-1")
    assert name == "kvhbabc123"


def test_find_existing_vault_name_none_when_rg_absent():
    client = MagicMock()
    client.resource_groups.check_existence.return_value = False
    with patch(f"{DEP}._resource_client", return_value=client):
        assert deployer.find_existing_vault_name(MagicMock(), "sub-1", "rg-1") is None
