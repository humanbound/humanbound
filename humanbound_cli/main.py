# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Humanbound CLI entry point."""

import atexit

import click
from rich.console import Console

from . import __version__
from . import telemetry as telemetry_pkg
from .client import HumanboundClient
from .commands import (
    api_keys,
    arena,
    assessments,
    auth,
    campaigns,
    completion,
    config_cmd,
    connect,
    docs,
    experiments,
    findings,
    firewall,
    guardrails,
    logs,
    mcp,
    members,
    monitor,
    orchestrators,
    orgs,
    posture,
    projects,
    providers,
    redteam,
    report,
    siem,
    test,
    webhooks,
)
from .commands import telemetry as telemetry_cmd

console = Console()


def get_client() -> HumanboundClient:
    """Get a configured Humanbound client."""
    return HumanboundClient()


@click.group()
@click.version_option(version=__version__, prog_name="hb")
@click.option(
    "--base-url",
    envvar="HUMANBOUND_BASE_URL",
    help="API base URL (default: https://api.humanbound.ai)",
)
@click.pass_context
def cli(ctx, base_url: str):
    """Humanbound CLI - AI agent security testing from the command line.

    \b
    Local (no login required):
      hb test --endpoint ./config.json --repo . --wait    # Run test
      hb posture                                          # View score
      hb logs                                             # View logs
      hb report -o report.html                            # Export report
      hb guardrails -o rules.yaml                         # Export rules
      hb arena run <agent>                                # Run a vulnerable agent
      hb test --target arena://<agent>                    # Test an arena agent

    \b
    Platform (with login):
      hb login                                            # Authenticate
      hb connect --endpoint ./config.json                 # Connect agent
      hb test --wait                                      # Run test
      hb posture --trends                                 # Score trends
      hb monitor                                          # Continuous testing

    \b
    Docs: https://docs.humanbound.ai
    """
    ctx.ensure_object(dict)
    ctx.obj["base_url"] = base_url


# ---------------------------------------------------------------------------
# Layer 1 — The 9 Verbs (top-level commands)
# login, connect, test, status, findings, posture, logs, report, monitor
# These are registered below as aliases or direct commands.
# ---------------------------------------------------------------------------

# Layer 2 — Noun groups (always available)
cli.add_command(projects.projects_group)
cli.add_command(experiments.experiments_group)
cli.add_command(providers.providers_group)
cli.add_command(findings.findings_group)
cli.add_command(api_keys.api_keys_group)
cli.add_command(members.members_group)
cli.add_command(campaigns.campaigns_group)
cli.add_command(webhooks.webhooks_group)
cli.add_command(assessments.assessments_group)
cli.add_command(firewall.firewall_group)
cli.add_command(auth.auth_group)
cli.add_command(orgs.orgs_group)
cli.add_command(completion.completion_command)
cli.add_command(guardrails.guardrails_command)
cli.add_command(docs.docs_command)
cli.add_command(config_cmd.config_group)
cli.add_command(arena.arena_group)
cli.add_command(orchestrators.orchestrators_group)
cli.add_command(siem.siem_group)

# MCP server (optional — requires mcp SDK)
if mcp is not None:
    cli.add_command(mcp.mcp_command)

# Layer 1 — Top-level verbs
cli.add_command(connect.connect_command)
cli.add_command(test.test_command)
cli.add_command(logs.logs_group)
cli.add_command(posture.posture_command)
cli.add_command(monitor.monitor_command)
cli.add_command(redteam.redteam_group)
cli.add_command(report.report_command)
cli.add_command(telemetry_cmd.telemetry_group)


# Convenience aliases at top level
@cli.command("login")
@click.option("--port", default=8085, help="Local callback port (default: 8085)")
@click.option(
    "--force", "-f", is_flag=True, help="Force re-authentication even if already logged in"
)
@click.pass_context
def login_alias(ctx, port, force):
    """Authenticate with Humanbound (alias for 'auth login')."""
    ctx.invoke(auth.login, base_url=ctx.obj.get("base_url"), port=port, force=force)


@cli.command("logout")
@click.option("--revoke", is_flag=True, help="Also clear browser SSO session (opens browser)")
@click.option("--port", default=8085, help="Local callback port (default: 8085)")
@click.pass_context
def logout_alias(ctx, revoke, port):
    """Clear stored credentials (alias for 'auth logout')."""
    ctx.invoke(auth.logout, revoke=revoke, port=port)


@cli.command("whoami")
@click.pass_context
def whoami_alias(ctx):
    """Show current authentication status (alias for 'auth whoami')."""
    ctx.invoke(auth.whoami)


@cli.command("status")
@click.argument("experiment_id", required=False)
@click.option("--watch", "-w", is_flag=True, help="Watch status until completion")
@click.option("--interval", default=10, help="Polling interval in seconds (with --watch)")
@click.option(
    "--all", "show_all", is_flag=True, help="Show all project experiments (polls every 60s)"
)
@click.pass_context
def status_alias(ctx, experiment_id: str, watch: bool, interval: int, show_all: bool):
    """Check experiment status (alias for 'experiments status').

    If no experiment_id is provided, shows the most recent experiment.
    Use --all to see a dashboard of all project experiments.
    """
    if show_all:
        ctx.invoke(
            experiments.experiment_status,
            experiment_id=None,
            watch=False,
            interval=10,
            show_all=True,
        )
        return

    client = HumanboundClient()

    if not experiment_id:
        # Get most recent experiment
        if not client.project_id:
            console.print("[yellow]No project selected.[/yellow]")
            console.print("Use 'hb projects use <id>' to select a project.")
            raise SystemExit(1)

        try:
            response = client.list_experiments(page=1, size=1)
            exps = response.get("data", [])
            if not exps:
                console.print("[yellow]No experiments found.[/yellow]")
                raise SystemExit(1)
            experiment_id = exps[0].get("id")
        except Exception as e:
            console.print(f"[red]Error:[/red] {e}")
            raise SystemExit(1)

    ctx.invoke(
        experiments.experiment_status,
        experiment_id=experiment_id,
        watch=watch,
        interval=interval,
        show_all=False,
    )


def main():
    """Entrypoint with session expiry handling and telemetry init."""
    from .exceptions import APIError, NotAuthenticatedError, SessionExpiredError

    telemetry_pkg.maybe_fire_startup_events()
    atexit.register(telemetry_pkg.shutdown)

    try:
        cli(standalone_mode=False)
    except SystemExit as e:
        raise SystemExit(e.code)
    except click.ClickException as e:
        e.show()
        raise SystemExit(e.exit_code)
    except SessionExpiredError:
        console.print("[yellow]Session expired.[/yellow] Re-authenticating...\n")
        client = HumanboundClient()
        client.logout()
        client.login()
        console.print("\n[green]Logged in.[/green] Please re-run your command.")
    except APIError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1)
    except NotAuthenticatedError:
        # Fire gated_command_hit before re-raising so user sees the original UX
        telemetry_pkg.fire_gated_command_hit()
        console.print("[red]Not authenticated.[/red] Run 'hb login' first.")
        raise SystemExit(1)
    except click.Abort:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
