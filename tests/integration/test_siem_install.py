"""Integration tests for `hb siem install azure` (collaborators mocked)."""

import contextlib
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from humanbound_cli.main import cli
from humanbound_cli.siem.azure.deployer import DeployOutputs
from humanbound_cli.siem.azure.package import PackageIntegrityError

runner = CliRunner()

SIEM = "humanbound_cli.commands.siem"

DEFAULT_OUTPUTS = DeployOutputs(
    connector_url="https://conn.example.net/api/webhook",
    hbscan_url="https://conn.example.net/api/hbscan",
    dashboard_url="https://portal.azure.com/#@/resource/subscriptions/sub-1/"
    "resourceGroups/rg-1/providers/Microsoft.OperationalInsights/"
    "workspaces/la-humanbound/Workbooks",
    workspace_name="la-humanbound",
    vault_name="kvhbabc123",
    function_name="func-hb-connector-abc123",
    storage_account="sthbconnabc123",
    package_container="app-package",
    package_blob_name="connector.zip",
)

PIN = {
    "version": "connector-v0.1.0",
    "url": "https://github.com/humanbound/humanbound-siem-integration/releases/"
    "download/connector-v0.1.0/connector.zip",
    "sha256": "ab" * 32,
}


def _mock_client():
    c = MagicMock()
    c.is_authenticated.return_value = True
    c.organisation_id = "org-123"
    return c


@contextlib.contextmanager
def _patched(**overrides):
    client = overrides.pop("client", None) or _mock_client()
    specs = {
        "get_credential": MagicMock(return_value=MagicMock()),
        "resolve_subscription": MagicMock(return_value="sub-1"),
        "preflight_rbac": MagicMock(return_value=[]),
        "find_existing_vault_name": MagicMock(return_value=None),
        "resolve_signing_secret": MagicMock(return_value="gen-secret"),
        "mint_install_api_key": MagicMock(return_value=("key-1", "hb_val")),
        "revoke_install_api_key": MagicMock(),
        "load_package_pin": MagicMock(return_value=PIN),
        "fetch_and_verify_package": MagicMock(return_value=b"connector-zip-bytes"),
        "upload_package": MagicMock(),
        "restart_function": MagicMock(),
        "ensure_resource_group": MagicMock(),
        "grant_operator_vault_access": MagicMock(return_value=True),
        "principal_object_id": MagicMock(return_value="oid-operator"),
        "deploy": MagicMock(return_value=DEFAULT_OUTPUTS),
        "upsert_webhook": MagicMock(return_value="wh-1"),
        "send_healthcheck": MagicMock(return_value="deliv-1"),
        "resolve_workspace_id": MagicMock(return_value="ws-guid"),
        "poll_until_seen": MagicMock(return_value=True),
    }
    specs.update(overrides)
    with contextlib.ExitStack() as stack:
        stack.enter_context(patch(f"{SIEM}.HumanboundClient", return_value=client))
        mocks = {"client": client}
        for name, mock in specs.items():
            stack.enter_context(patch(f"{SIEM}.{name}", mock))
            mocks[name] = mock
        yield mocks


def _deploy_params(mocks) -> dict:
    return mocks["deploy"].call_args.args[3]


def test_install_happy_path():
    with _patched() as m:
        result = runner.invoke(cli, ["siem", "install", "azure", "--non-interactive"])
    assert result.exit_code == 0, result.output
    assert "Workbooks" in result.output  # the dashboard URL is printed
    m["deploy"].assert_called_once()
    params = _deploy_params(m)
    assert params["webhookSecret"] == "gen-secret"
    assert params["humanboundApiKey"] == "hb_val"
    assert params["organisationId"] == "org-123"
    m["mint_install_api_key"].assert_called_once()
    m["upsert_webhook"].assert_called_once()
    up_args = m["upsert_webhook"].call_args.args
    assert up_args[1] == "https://conn.example.net/api/webhook"
    assert up_args[2] == "gen-secret"
    m["poll_until_seen"].assert_called_once()
    # The connector package is fetched + verified against the pin, then uploaded
    # to the install's own private blob and the function restarted.
    m["fetch_and_verify_package"].assert_called_once_with(PIN["url"], PIN["sha256"])
    m["upload_package"].assert_called_once()
    up_pkg = m["upload_package"].call_args.args
    assert up_pkg[3] == "sthbconnabc123"  # storage account
    assert up_pkg[4] == "app-package"  # container
    assert up_pkg[5] == "connector.zip"  # blob
    assert up_pkg[6] == b"connector-zip-bytes"  # verified bytes
    m["restart_function"].assert_called_once()
    assert m["restart_function"].call_args.args[3] == "func-hb-connector-abc123"


def test_install_rerun_reuses_secret_and_upserts():
    with _patched(
        find_existing_vault_name=MagicMock(return_value="kvhbexisting"),
        resolve_signing_secret=MagicMock(return_value="reused-secret"),
    ) as m:
        result = runner.invoke(cli, ["siem", "install", "azure", "--non-interactive"])
    assert result.exit_code == 0, result.output
    params = _deploy_params(m)
    assert params["webhookSecret"] == "reused-secret"
    # Re-run does not mint a new key; the existing Key Vault secret is kept.
    assert params["humanboundApiKey"] == ""
    m["mint_install_api_key"].assert_not_called()
    # Upsert converges in place — no duplicate webhook.
    m["upsert_webhook"].assert_called_once()


def test_install_revokes_minted_key_on_deploy_failure():
    with _patched(deploy=MagicMock(side_effect=RuntimeError("quota exceeded"))) as m:
        result = runner.invoke(cli, ["siem", "install", "azure", "--non-interactive"])
    assert result.exit_code != 0
    m["mint_install_api_key"].assert_called_once()
    # The freshly minted key is revoked so a failed install leaves no dangling key.
    m["revoke_install_api_key"].assert_called_once_with(m["client"], "key-1")


def test_install_unverified_when_connector_not_reachable():
    # The connector may not be serving yet (e.g. code not published): a failed
    # health-check is soft — the install is complete-but-unverified (exit 2),
    # not a hard crash.
    import requests

    with _patched(
        send_healthcheck=MagicMock(side_effect=requests.exceptions.HTTPError("404 Not Found"))
    ) as m:
        result = runner.invoke(cli, ["siem", "install", "azure", "--non-interactive"])
    assert result.exit_code == 2
    assert "not verified" in result.output.lower()
    m["deploy"].assert_called_once()  # deploy succeeded; only verification failed


def test_install_aborts_on_missing_rbac():
    with _patched(preflight_rbac=MagicMock(return_value=["User Access Administrator"])) as m:
        result = runner.invoke(cli, ["siem", "install", "azure", "--non-interactive"])
    assert result.exit_code != 0
    assert "User Access Administrator" in result.output
    m["deploy"].assert_not_called()
    m["mint_install_api_key"].assert_not_called()


# --- verify ---------------------------------------------------------------


@contextlib.contextmanager
def _patched_verify(**overrides):
    client = overrides.pop("client", None) or _mock_client()
    specs = {
        "get_credential": MagicMock(return_value=MagicMock()),
        "resolve_subscription": MagicMock(return_value="sub-1"),
        "read_deployment_outputs": MagicMock(
            return_value={
                "connectorUrl": "https://conn.example.net/api/webhook",
                "workspaceName": "la-humanbound",
            }
        ),
        "find_existing_vault_name": MagicMock(return_value="kvhbabc123"),
        "resolve_signing_secret": MagicMock(return_value="reused-secret"),
        "send_healthcheck": MagicMock(return_value="deliv-1"),
        "resolve_workspace_id": MagicMock(return_value="ws-guid"),
        "poll_until_seen": MagicMock(return_value=True),
    }
    specs.update(overrides)
    with contextlib.ExitStack() as stack:
        stack.enter_context(patch(f"{SIEM}.HumanboundClient", return_value=client))
        mocks = {"client": client}
        for name, mock in specs.items():
            stack.enter_context(patch(f"{SIEM}.{name}", mock))
            mocks[name] = mock
        yield mocks


def test_verify_happy_path():
    with _patched_verify() as m:
        result = runner.invoke(cli, ["siem", "verify", "azure", "--non-interactive"])
    assert result.exit_code == 0, result.output
    assert "verified" in result.output.lower()
    m["poll_until_seen"].assert_called_once()


def test_verify_timeout_message():
    with _patched_verify(poll_until_seen=MagicMock(return_value=False)):
        result = runner.invoke(cli, ["siem", "verify", "azure", "--non-interactive"])
    # Distinct, recoverable exit code; install left intact.
    assert result.exit_code == 2
    assert "not verified" in result.output.lower()
    assert "verify azure" in result.output  # points at the recovery command


def test_verify_reports_when_no_install():
    with _patched_verify(read_deployment_outputs=MagicMock(return_value={})):
        result = runner.invoke(cli, ["siem", "verify", "azure", "--non-interactive"])
    assert result.exit_code != 0
    assert "no humanbound sentinel install" in result.output.lower()


# --- uninstall ------------------------------------------------------------


def test_uninstall_command_invokes_teardown():
    client = _mock_client()
    with (
        patch(f"{SIEM}.HumanboundClient", return_value=client),
        patch(f"{SIEM}.get_credential", MagicMock(return_value=MagicMock())),
        patch(f"{SIEM}.resolve_subscription", MagicMock(return_value="sub-1")),
        patch(f"{SIEM}.teardown") as mock_teardown,
    ):
        result = runner.invoke(cli, ["siem", "uninstall", "azure", "--force", "--non-interactive"])
    assert result.exit_code == 0, result.output
    mock_teardown.uninstall.assert_called_once()


# --- code-deploy transparency + integrity ---------------------------------


def test_install_aborts_on_package_integrity_failure():
    # A tampered/sha-mismatched package aborts BEFORE any Azure write or key mint.
    with _patched(
        fetch_and_verify_package=MagicMock(
            side_effect=PackageIntegrityError("connector package sha256 mismatch")
        )
    ) as m:
        result = runner.invoke(cli, ["siem", "install", "azure", "--non-interactive"])
    assert result.exit_code == 1
    assert "aborted" in result.output.lower()
    m["mint_install_api_key"].assert_not_called()
    m["deploy"].assert_not_called()


def test_install_discloses_code_deploy_and_cancels_on_decline():
    # Interactive: the disclosure names the code source + version, and declining
    # the confirmation creates nothing.
    with _patched(Confirm=MagicMock(ask=MagicMock(return_value=False))) as m:
        result = runner.invoke(
            cli,
            [
                "siem",
                "install",
                "azure",
                "--resource-group",
                "rg-1",
                "--location",
                "eastus",
                "--workspace-name",
                "la-humanbound",
                "--evidence-ingestion",
                "critical-only",
                "--package-url",
                PIN["url"],  # == baseline, so no source prompt
            ],
        )
    assert result.exit_code == 1
    assert "cancelled" in result.output.lower()
    # The disclosure told the operator code would be deployed, and from where.
    assert "deploys and runs code" in result.output.lower()
    assert PIN["version"] in result.output
    m["deploy"].assert_not_called()
    m["mint_install_api_key"].assert_not_called()


def test_install_override_source_with_sha_is_verified():
    # An operator can point at a vetted mirror; with a sha256 it is verified
    # against it and the install proceeds.
    mirror = "https://mirror.internal/connector.zip"
    with _patched() as m:
        result = runner.invoke(
            cli,
            [
                "siem",
                "install",
                "azure",
                "--non-interactive",
                "--package-url",
                mirror,
                "--package-sha256",
                PIN["sha256"],
            ],
        )
    assert result.exit_code == 0, result.output
    m["fetch_and_verify_package"].assert_called_once_with(mirror, PIN["sha256"])
    m["deploy"].assert_called_once()


def test_install_override_without_sha_rejected_in_ci():
    # Overriding the source in non-interactive mode without a hash is refused —
    # we never deploy unverified code unattended.
    with _patched() as m:
        result = runner.invoke(
            cli,
            [
                "siem",
                "install",
                "azure",
                "--non-interactive",
                "--package-url",
                "https://mirror.internal/connector.zip",
            ],
        )
    assert result.exit_code == 1
    assert "requires --package-sha256" in result.output
    m["deploy"].assert_not_called()
    m["mint_install_api_key"].assert_not_called()
