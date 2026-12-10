# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""`hb siem` — deploy the Humanbound CISO dashboard into a customer's SIEM.

Today only Microsoft Sentinel on Azure is supported. The command deploys the
Sentinel stack, wires the platform webhook to the deployed connector, and
verifies the pipe end-to-end — all from a single terminal command, with no
local ``az`` CLI and no manual copy-paste of secrets or URLs.
"""

import contextlib

import click
from rich.console import Console
from rich.prompt import Confirm, Prompt

from .. import telemetry
from ..client import HumanboundClient
from ..exceptions import APIError, NotAuthenticatedError
from ..siem.azure import teardown
from ..siem.azure.assets_loader import load_package_pin
from ..siem.azure.azure_ctx import (
    AzureContextError,
    get_credential,
    preflight_rbac,
    principal_object_id,
    resolve_subscription,
)
from ..siem.azure.deployer import (
    deploy,
    ensure_resource_group,
    find_existing_vault_name,
    grant_operator_vault_access,
    read_deployment_outputs,
    resolve_signing_secret,
)
from ..siem.azure.package import (
    PackageIntegrityError,
    compute_sha256,
    fetch_and_verify_package,
    fetch_package,
    restart_function,
    upload_package,
)
from ..siem.azure.verifier import (
    poll_until_seen,
    resolve_workspace_id,
    send_healthcheck,
)
from ..siem.azure.wiring import (
    SIEM_EVENT_TYPES,
    mint_install_api_key,
    revoke_install_api_key,
    upsert_webhook,
)

console = Console()

SUPPORTED_TARGETS = ("azure",)

DEFAULT_RESOURCE_GROUP = "humanbound-sentinel"
DEFAULT_LOCATION = "eastus"
DEFAULT_WORKSPACE_NAME = "la-humanbound"
DEFAULT_EVIDENCE = "critical-only"
EVIDENCE_CHOICES = ("summary", "critical-only", "full")

# How long to wait for the verification event to land, and the distinct exit
# code used when it does not (the install is intact; the pipe is just unproven).
VERIFY_TIMEOUT_S = 300
VERIFY_EXIT_CODE = 2


def _require_supported_target(target: str) -> None:
    """Exit non-zero unless ``target`` is a SIEM we can install."""
    if target not in SUPPORTED_TARGETS:
        console.print(
            f"[red]Unsupported target '{target}'.[/red] Only azure is supported right now."
        )
        raise SystemExit(1)


def _step(msg: str) -> None:
    """Log the start of a step (what the command is doing)."""
    console.print(f"[bold cyan]→[/bold cyan] {msg}")


def _ok(msg: str) -> None:
    """Log a step that succeeded."""
    console.print(f"  [green]✓[/green] {msg}")


def _fail(msg: str) -> None:
    """Log a step that failed."""
    console.print(f"  [red]✗[/red] {msg}")


def _detail(msg: str) -> None:
    """Log a sub-detail line (e.g. deployment progress)."""
    console.print(f"    [dim]{msg}[/dim]")


def _require_auth() -> HumanboundClient:
    """Return an authenticated client with an organisation, or exit."""
    client = HumanboundClient()
    if not client.is_authenticated():
        telemetry.fire_gated_command_hit()
        console.print("[red]Not authenticated.[/red] Run 'hb login' first.")
        raise SystemExit(1)
    if not client.organisation_id:
        console.print("[yellow]No organisation selected.[/yellow]")
        console.print("Use 'hb orgs use <org-id>' first.")
        raise SystemExit(1)
    return client


def _resolve(value, prompt_text, default, non_interactive):
    """Return an explicit flag value, else prompt (interactive) or default."""
    if value is not None:
        return value
    if non_interactive:
        return default
    return Prompt.ask(prompt_text, default=default)


@click.group("siem")
def siem_group():
    """Deploy the Humanbound CISO dashboard into your SIEM.

    \b
    Microsoft Sentinel (Azure):
      hb siem install azure      # Deploy + wire the webhook + verify the pipe
      hb siem verify azure       # Re-check the pipe against an existing install
      hb siem uninstall azure    # Remove the deployed resources + revoke keys
    """


@siem_group.command("install")
@click.argument("target")
@click.option(
    "--subscription",
    default=None,
    help="Azure subscription id (prompted if omitted and ambiguous).",
)
@click.option(
    "--resource-group", default=None, help=f"Resource group (default: {DEFAULT_RESOURCE_GROUP})."
)
@click.option("--location", default=None, help=f"Azure region (default: {DEFAULT_LOCATION}).")
@click.option(
    "--workspace-name",
    default=None,
    help=f"Log Analytics workspace name (default: {DEFAULT_WORKSPACE_NAME}).",
)
@click.option(
    "--evidence-ingestion",
    type=click.Choice(EVIDENCE_CHOICES),
    default=None,
    help=f"Evidence replication tier (default: {DEFAULT_EVIDENCE}).",
)
@click.option(
    "--enable-hbscan",
    is_flag=True,
    default=False,
    help="Enable the hb-scan (shadow-AI) webhook source.",
)
@click.option(
    "--enable-retest-playbook",
    is_flag=True,
    default=False,
    help="Deploy the critical-incident retest playbook (Logic App).",
)
@click.option(
    "--package-url",
    default=None,
    help="Connector package source (default: the pinned public baseline release). "
    "Point this at your own vetted mirror to avoid depending on the public repo.",
)
@click.option(
    "--package-sha256",
    default=None,
    help="Expected sha256 for --package-url. Required in non-interactive mode when "
    "overriding the source; interactively, omit to confirm the computed hash.",
)
@click.option(
    "--yes",
    "--non-interactive",
    "-y",
    "non_interactive",
    is_flag=True,
    default=False,
    help="Run non-interactively: accept defaults, no prompts (CI).",
)
@click.option(
    "--print-cloud-shell",
    is_flag=True,
    default=False,
    help="Print a paste-ready Azure Cloud Shell bundle instead of deploying locally.",
)
def install(
    target,
    subscription,
    resource_group,
    location,
    workspace_name,
    evidence_ingestion,
    enable_hbscan,
    enable_retest_playbook,
    package_url,
    package_sha256,
    non_interactive,
    print_cloud_shell,
):
    """Deploy the Sentinel stack and wire it to Humanbound.

    \b
    TARGET must be 'azure'.
    """
    _require_supported_target(target)
    client = _require_auth()

    resource_group = _resolve(
        resource_group, "Resource group", DEFAULT_RESOURCE_GROUP, non_interactive
    )
    location = _resolve(location, "Azure region", DEFAULT_LOCATION, non_interactive)
    workspace_name = _resolve(
        workspace_name, "Workspace name", DEFAULT_WORKSPACE_NAME, non_interactive
    )
    if evidence_ingestion is None:
        evidence_ingestion = (
            DEFAULT_EVIDENCE
            if non_interactive
            else Prompt.ask(
                "Evidence ingestion tier",
                choices=list(EVIDENCE_CHOICES),
                default=DEFAULT_EVIDENCE,
            )
        )

    if print_cloud_shell:
        from ..siem.azure import cloudshell

        console.print(
            cloudshell.render_cloud_shell(
                {
                    "resource_group": resource_group,
                    "location": location,
                    "workspace_name": workspace_name,
                    "evidence_ingestion": evidence_ingestion,
                    "enable_hbscan": enable_hbscan,
                    "enable_retest_playbook": enable_retest_playbook,
                    "organisation_id": client.organisation_id,
                }
            )
        )
        return

    try:
        _run_install(
            client,
            subscription,
            resource_group,
            location,
            workspace_name,
            evidence_ingestion,
            enable_hbscan,
            enable_retest_playbook,
            non_interactive,
            package_url,
            package_sha256,
        )
    except NotAuthenticatedError:
        telemetry.fire_gated_command_hit()
        console.print("[red]Not authenticated.[/red] Run 'hb login' first.")
        raise SystemExit(1)
    except APIError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1)


def _resolve_package_source(pin, package_url, package_sha256, non_interactive):
    """Decide where the connector code is pulled from and how it is verified.

    Returns (url, expected_sha256_or_None, label). The pinned public baseline is
    the default and is always verified against its pinned sha256. An operator may
    override the source (a vetted mirror); an override with a sha256 is verified
    against it, otherwise the computed hash is disclosed for explicit consent.
    """
    if package_url is None and not non_interactive:
        package_url = Prompt.ask("Connector package source (URL)", default=pin["url"])
    if package_url is None or package_url == pin["url"]:
        return pin["url"], pin["sha256"], f"baseline {pin['version']}"
    # Operator-supplied source.
    if package_sha256 is None and not non_interactive:
        entered = Prompt.ask(
            "Expected sha256 for this source (blank to confirm the computed hash)",
            default="",
        )
        package_sha256 = entered or None
    return package_url, package_sha256, "custom source"


def _confirm_deploy(subscription, resource_group, location, source, non_interactive) -> bool:
    """Disclose exactly what will be deployed — including that code is run and
    from where — and get explicit consent. In non-interactive mode (CI) consent
    is implied (an unverified custom source is rejected earlier)."""
    console.print()
    console.print("[bold]About to deploy into your Azure subscription:[/bold]")
    console.print(f"  Subscription:    {subscription}")
    console.print(f"  Resource group:  {resource_group}  ({location})")
    console.print(
        "  Resources:       Log Analytics + Microsoft Sentinel, DCE/DCR, "
        "Key Vault, Storage, and a Python Function App"
    )
    console.print("  [bold]This deploys and runs code:[/bold]")
    console.print(f"    • Connector ({source['label']})")
    console.print(f"    • Source:  {source['url']}")
    if source["verified"]:
        console.print(f"    • Integrity:  sha256 {source['sha256'][:16]}… [green]VERIFIED[/green]")
    else:
        console.print(
            f"    • Integrity:  sha256 {source['sha256'][:16]}… "
            "[yellow]UNVERIFIED[/yellow] (computed from the download; no pinned hash supplied)"
        )
    console.print(
        "    • Served from your OWN private storage blob via the app's managed "
        "identity — nothing is fetched from a public URL at runtime"
    )
    console.print("  Managed-identity roles granted to the Function App:")
    console.print("    • Monitoring Metrics Publisher (data collection rule — ingest)")
    console.print("    • Key Vault Secrets User (connector vault)")
    console.print("    • Storage Blob Data Reader (its own storage account)")
    console.print(
        "  In your Humanbound org: a webhook and a dedicated install API key are created."
    )
    console.print()
    if non_interactive:
        return True
    prompt = (
        "Proceed with the deployment?"
        if source["verified"]
        else "Proceed with this UNVERIFIED source?"
    )
    return Confirm.ask(prompt, default=False)


def _run_install(
    client,
    subscription,
    resource_group,
    location,
    workspace_name,
    evidence_ingestion,
    enable_hbscan,
    enable_retest_playbook,
    non_interactive=False,
    package_url=None,
    package_sha256=None,
):
    console.print(f"[bold]hb siem install azure[/bold] — org {client.organisation_id}")
    _ok(f"Humanbound session (org {client.organisation_id})")

    # 1. Azure sign-in + subscription.
    _step("Signing in to Azure (reuses `az` session, else device code)")
    try:
        cred = get_credential()
        subscription = resolve_subscription(cred, subscription)
    except AzureContextError as e:
        _fail(f"Azure sign-in failed: {e}")
        console.print(
            "[dim]Prefer not to deploy from this machine? "
            "Re-run with --print-cloud-shell for a Cloud Shell bundle.[/dim]"
        )
        raise SystemExit(1)
    _ok(f"Azure subscription {subscription}")

    # 2. RBAC preflight — report and stop before creating anything.
    _step(f"Preflighting RBAC on resource group '{resource_group}'")
    missing = preflight_rbac(cred, subscription, resource_group)
    if missing:
        _fail("insufficient Azure permissions; missing role(s): " + ", ".join(missing))
        console.print(
            "[dim]Deploying requires Contributor and User Access Administrator "
            "(or Owner) on the subscription or resource group.[/dim]"
        )
        console.print("\n[bold red]INSTALL FAILED[/bold red] — nothing was created.")
        raise SystemExit(1)
    _ok("RBAC OK (Contributor + User Access Administrator, or Owner)")

    # 2b. Resolve + fetch the connector package, verify its integrity, then
    # disclose and get consent — before any resource is created or key is minted.
    pin = load_package_pin()
    url, expected_sha, label = _resolve_package_source(
        pin, package_url, package_sha256, non_interactive
    )
    if expected_sha:
        _step(f"Fetching and verifying the connector package ({label})")
        try:
            package_bytes = fetch_and_verify_package(url, expected_sha)
        except PackageIntegrityError as e:
            _fail(str(e))
            console.print("\n[bold red]INSTALL ABORTED[/bold red] — nothing was created.")
            raise SystemExit(1)
        except Exception as e:
            _fail(f"could not fetch the connector package: {e}")
            console.print("\n[bold red]INSTALL ABORTED[/bold red] — nothing was created.")
            raise SystemExit(1)
        shown_sha, verified = expected_sha, True
        _ok(f"package verified (sha256 {expected_sha[:12]}…, {len(package_bytes) // 1024} KiB)")
    else:
        # Override with no known-good hash: refuse to deploy unverified code in
        # CI; interactively, compute + disclose the hash for explicit consent.
        if non_interactive:
            _fail("overriding --package-url in non-interactive mode requires --package-sha256")
            console.print("\n[bold red]INSTALL ABORTED[/bold red] — nothing was created.")
            raise SystemExit(1)
        _step(f"Fetching the connector package ({label})")
        try:
            package_bytes = fetch_package(url)
        except Exception as e:
            _fail(f"could not fetch the connector package: {e}")
            console.print("\n[bold red]INSTALL ABORTED[/bold red] — nothing was created.")
            raise SystemExit(1)
        shown_sha, verified = compute_sha256(package_bytes), False
        _ok(f"package downloaded ([yellow]unverified[/yellow], {len(package_bytes) // 1024} KiB)")

    source = {"label": label, "url": url, "sha256": shown_sha, "verified": verified}
    if not _confirm_deploy(subscription, resource_group, location, source, non_interactive):
        console.print("\n[bold yellow]INSTALL CANCELLED[/bold yellow] — nothing was created.")
        raise SystemExit(1)

    # 3. Signing secret + install API key. On a re-run (existing vault) reuse
    # the stored secret and keep the existing API key; on a fresh install,
    # generate the secret and mint a dedicated key.
    _step("Resolving the webhook signing secret")
    vault_name = find_existing_vault_name(cred, subscription, resource_group)
    secret = resolve_signing_secret(cred, subscription, resource_group, vault_name)
    minted_key_id = None
    if vault_name:
        api_key_value = ""  # empty -> ARM leaves the existing Key Vault secret intact
        _ok(f"reused existing signing secret from Key Vault '{vault_name}' (idempotent re-run)")
    else:
        _ok("generated a new signing secret")
        _step("Minting the install API key")
        minted_key_id, api_key_value = mint_install_api_key(client)
        _ok(f"install API key minted (id {minted_key_id})")

    # 4. Resource group + deployment.
    _step(f"Ensuring resource group '{resource_group}' in {location}")
    ensure_resource_group(cred, subscription, resource_group, location)
    _ok(f"resource group '{resource_group}' ready")

    params = {
        "workspaceName": workspace_name,
        "location": location,
        "evidenceIngestion": evidence_ingestion,
        "enableHbScanSource": enable_hbscan,
        "enableRetestPlaybook": enable_retest_playbook,
        "organisationId": client.organisation_id,
        "webhookSecret": secret,
        "humanboundApiKey": api_key_value,
    }
    _step("Deploying the Sentinel stack (Log Analytics, Sentinel, DCE/DCR, Key Vault, connector)")
    try:
        outputs = deploy(cred, subscription, resource_group, params, log=_detail)
    except Exception as e:
        # A fresh install that never reached Key Vault leaves a dangling key —
        # revoke it so a failed deploy accumulates no credentials.
        _fail(f"deployment failed: {e}")
        if minted_key_id:
            with contextlib.suppress(Exception):
                revoke_install_api_key(client, minted_key_id)
            _detail("revoked the minted install API key (failed deploy leaves no credential)")
        console.print("\n[bold red]INSTALL FAILED[/bold red]")
        raise
    _ok(f"stack deployed (connector {outputs.connector_url})")

    # 4b. Let the operator read the signing secret back (re-run / verify).
    if outputs.vault_name:
        _step("Granting the operator read access to the connector Key Vault")
        if grant_operator_vault_access(
            cred, subscription, resource_group, outputs.vault_name, principal_object_id(cred)
        ):
            _ok("operator can read the signing secret (re-runs and verify work)")
        else:
            _fail("could not grant Key Vault access; `verify` may need it granted manually")

    # 4c. Upload the integrity-verified package to the connector's own private
    # blob, then restart so it loads via managed identity (no public fetch).
    _step("Uploading the verified connector package to its private blob")
    upload_package(
        cred,
        subscription,
        resource_group,
        outputs.storage_account,
        outputs.package_container,
        outputs.package_blob_name,
        package_bytes,
        log=_detail,
    )
    _ok("connector package uploaded (private blob, managed-identity read)")
    _step("Restarting the connector to load the package")
    restart_function(cred, subscription, resource_group, outputs.function_name, log=_detail)
    _ok("connector restarted")

    # 5. Wire the webhook (CLI-authoritative; connector self-registration is off).
    _step(f"Registering the platform webhook at {outputs.connector_url}")
    webhook_id = upsert_webhook(client, outputs.connector_url, secret, SIEM_EVENT_TYPES)
    _ok(f"webhook registered (id {webhook_id}, {len(SIEM_EVENT_TYPES)} event types)")

    # 6. Verify the pipe with a benign synthetic event.
    _step("Verifying the connector pipe with a synthetic health-check event")
    verified = _verify_pipe(
        cred, subscription, resource_group, outputs.connector_url, outputs.workspace_name, secret
    )
    if verified:
        _ok("pipe verified (health-check event reached the workspace)")
    else:
        _fail(f"health-check not seen within {VERIFY_TIMEOUT_S}s")

    _print_summary(outputs, webhook_id, verified)
    if not verified:
        console.print(
            "\n[bold yellow]INSTALL COMPLETE — PIPE UNVERIFIED[/bold yellow] "
            f"(exit {VERIFY_EXIT_CODE}); re-run [green]hb siem verify azure[/green]."
        )
        raise SystemExit(VERIFY_EXIT_CODE)
    console.print("\n[bold green]INSTALL SUCCEEDED[/bold green]")


def _verify_pipe(cred, subscription, resource_group, connector_url, workspace_name, secret) -> bool:
    # Verification is best-effort: the connector may not be serving yet (cold
    # start, or code not published), so a transport/HTTP error or a workspace
    # query failure is a soft "not verified", never a hard crash.
    try:
        delivery_id = send_healthcheck(connector_url, secret)
    except Exception as e:
        _detail(f"connector not reachable yet: {e}")
        return False
    _detail(f"sent health-check (delivery {delivery_id}); polling the workspace")
    try:
        workspace_id = resolve_workspace_id(cred, subscription, resource_group, workspace_name)
        return poll_until_seen(cred, workspace_id, delivery_id, VERIFY_TIMEOUT_S)
    except Exception as e:
        _detail(f"workspace query failed: {e}")
        return False


def _print_summary(outputs, webhook_id, verified) -> None:
    console.print("\n[bold green]Humanbound Sentinel install complete.[/bold green]\n")
    console.print(f"  Workspace:   {outputs.workspace_name}")
    console.print(f"  Connector:   [dim]{outputs.connector_url}[/dim]")
    console.print(f"  Webhook id:  {webhook_id}")
    if verified:
        console.print("  Pipe check:  [green]verified[/green]")
    else:
        console.print(
            "  Pipe check:  [yellow]deployed but not verified[/yellow] — "
            "re-run [green]hb siem verify azure[/green]"
        )
    console.print(f"\n  CISO dashboard: [cyan]{outputs.dashboard_url}[/cyan]")
    console.print(
        "\n[dim]Next: connect an agent with 'hb connect' and run 'hb test' "
        "to populate the dashboard with real findings.[/dim]"
    )


@siem_group.command("verify")
@click.argument("target")
@click.option("--subscription", default=None, help="Azure subscription id.")
@click.option(
    "--resource-group", default=None, help=f"Resource group (default: {DEFAULT_RESOURCE_GROUP})."
)
@click.option(
    "--yes",
    "--non-interactive",
    "-y",
    "non_interactive",
    is_flag=True,
    default=False,
    help="Run non-interactively (CI).",
)
def verify(target, subscription, resource_group, non_interactive):
    """Verify the connector pipe for an existing install.

    \b
    TARGET must be 'azure'.
    """
    _require_supported_target(target)
    _require_auth()
    console.print("[bold]hb siem verify azure[/bold]")

    _step("Signing in to Azure")
    try:
        cred = get_credential()
        subscription = resolve_subscription(cred, subscription)
    except AzureContextError as e:
        _fail(f"Azure sign-in failed: {e}")
        raise SystemExit(1)
    _ok(f"Azure subscription {subscription}")

    resource_group = _resolve(
        resource_group, "Resource group", DEFAULT_RESOURCE_GROUP, non_interactive
    )

    _step(f"Locating the install in resource group '{resource_group}'")
    outputs = read_deployment_outputs(cred, subscription, resource_group)
    connector_url = outputs.get("connectorUrl", "")
    workspace_name = outputs.get("workspaceName", "")
    if not connector_url or not workspace_name:
        _fail("no Humanbound Sentinel install found in this resource group")
        console.print("Run 'hb siem install azure' first.")
        console.print("\n[bold red]VERIFY FAILED[/bold red]")
        raise SystemExit(1)
    _ok(f"found install (connector {connector_url})")

    _step("Reading the signing secret from Key Vault")
    vault_name = find_existing_vault_name(cred, subscription, resource_group)
    secret = resolve_signing_secret(cred, subscription, resource_group, vault_name)
    _ok(f"signing secret resolved from '{vault_name}'")

    _step("Verifying the connector pipe with a synthetic health-check event")
    verified = _verify_pipe(
        cred, subscription, resource_group, connector_url, workspace_name, secret
    )
    if verified:
        _ok("pipe verified")
        console.print("\n[bold green]VERIFY SUCCEEDED[/bold green] — connector pipe is live.")
    else:
        _fail(f"health-check not seen within {VERIFY_TIMEOUT_S}s")
        console.print(
            "\n[bold yellow]NOT VERIFIED[/bold yellow] — the event did not arrive in time; "
            "re-run [green]hb siem verify azure[/green]."
        )
        raise SystemExit(VERIFY_EXIT_CODE)


@siem_group.command("uninstall")
@click.argument("target")
@click.option("--subscription", default=None, help="Azure subscription id.")
@click.option(
    "--resource-group", default=None, help=f"Resource group (default: {DEFAULT_RESOURCE_GROUP})."
)
@click.option("--force", is_flag=True, default=False, help="Skip the confirmation prompt.")
@click.option(
    "--yes",
    "--non-interactive",
    "-y",
    "non_interactive",
    is_flag=True,
    default=False,
    help="Run non-interactively (CI).",
)
def uninstall(target, subscription, resource_group, force, non_interactive):
    """Remove a Humanbound SIEM install.

    \b
    Deletes only the resources this install created (the resource group itself
    is preserved), removes the webhook, and revokes the install API key.
    TARGET must be 'azure'.
    """
    _require_supported_target(target)
    client = _require_auth()
    console.print("[bold]hb siem uninstall azure[/bold]")

    _step("Signing in to Azure")
    try:
        cred = get_credential()
        subscription = resolve_subscription(cred, subscription)
    except AzureContextError as e:
        _fail(f"Azure sign-in failed: {e}")
        raise SystemExit(1)
    _ok(f"Azure subscription {subscription}")

    resource_group = _resolve(
        resource_group, "Resource group", DEFAULT_RESOURCE_GROUP, non_interactive
    )

    if not force and not non_interactive:
        if not Confirm.ask(
            f"Remove the Humanbound Sentinel install in [bold]{resource_group}[/bold]?"
        ):
            console.print("[dim]Cancelled.[/dim]")
            return

    _step(f"Removing the install from '{resource_group}' (resources + webhook + API key)")
    try:
        teardown.uninstall(cred, subscription, resource_group, client, log=_detail)
    except Exception as e:
        _fail(f"teardown error: {e}")
        console.print("\n[bold red]UNINSTALL FAILED[/bold red]")
        raise
    _ok("install removed (resource group itself preserved)")
    console.print("\n[bold green]UNINSTALL SUCCEEDED[/bold green]")
