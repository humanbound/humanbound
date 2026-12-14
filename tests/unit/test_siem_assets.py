"""Unit tests for the vendored Azure SIEM assets and their loader."""

from humanbound_cli.siem.azure import assets_loader

REQUIRED_ARM_PARAMS = {
    "workspaceName",
    "location",
    "evidenceIngestion",
    "enableHbScanSource",
    "enableRetestPlaybook",
    "organisationId",
    "webhookSecret",
    "humanboundApiKey",
}


def test_arm_template_loads_and_has_required_params():
    template = assets_loader.load_arm_template()
    assert isinstance(template, dict)
    assert template.get("$schema", "").endswith("deploymentTemplate.json#")
    assert REQUIRED_ARM_PARAMS.issubset(assets_loader.arm_parameter_names())


def test_dashboard_asset_parses():
    # The CISO dashboard ships as an Azure portal dashboard definition
    # (Microsoft.Portal/dashboards properties: top-level lenses + metadata).
    dashboard = assets_loader.load_dashboard()
    assert isinstance(dashboard, dict)
    assert isinstance(dashboard.get("lenses"), list) and dashboard["lenses"]
