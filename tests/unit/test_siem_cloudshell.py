"""Unit tests for the Cloud Shell print fallback."""

from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from humanbound_cli.main import cli
from humanbound_cli.siem.azure import cloudshell

runner = CliRunner()
SIEM = "humanbound_cli.commands.siem"

PARAMS = {
    "resource_group": "humanbound-sentinel",
    "location": "eastus",
    "workspace_name": "la-humanbound",
    "evidence_ingestion": "critical-only",
    "enable_hbscan": False,
    "enable_retest_playbook": True,
    "organisation_id": "org-123",
}


def test_cloud_shell_bundle_contains_deployment():
    bundle = cloudshell.render_cloud_shell(PARAMS)
    # Deploys the same ARM template.
    assert "az deployment group create" in bundle
    assert "az group create" in bundle
    assert "deploymentTemplate.json" in bundle  # the vendored template is embedded
    # References all the collected params.
    assert "workspaceName=la-humanbound" in bundle
    assert "location=eastus" in bundle
    assert "evidenceIngestion=critical-only" in bundle
    assert "enableHbScanSource=false" in bundle
    assert "enableRetestPlaybook=true" in bundle
    assert "organisationId=org-123" in bundle


def _mock_client():
    c = MagicMock()
    c.is_authenticated.return_value = True
    c.organisation_id = "org-123"
    return c


def test_install_print_cloud_shell_skips_deploy():
    with (
        patch(f"{SIEM}.HumanboundClient", return_value=_mock_client()),
        patch(f"{SIEM}.get_credential") as mock_cred,
        patch(f"{SIEM}.deploy") as mock_deploy,
    ):
        result = runner.invoke(
            cli,
            ["siem", "install", "azure", "--print-cloud-shell", "--non-interactive"],
        )
    assert result.exit_code == 0, result.output
    assert "az deployment group create" in result.output
    # No local SDK deploy and no Azure device-code sign-in happened.
    mock_deploy.assert_not_called()
    mock_cred.assert_not_called()
