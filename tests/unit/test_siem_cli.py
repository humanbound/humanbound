"""Unit tests for the siem command group (scaffolding)."""

from click.testing import CliRunner

from humanbound_cli.main import cli

runner = CliRunner()


def test_siem_help_lists_subcommands():
    result = runner.invoke(cli, ["siem", "--help"])
    assert result.exit_code == 0
    assert "install" in result.output
    assert "verify" in result.output
    assert "uninstall" in result.output


def test_siem_install_rejects_unknown_target():
    result = runner.invoke(cli, ["siem", "install", "aws"])
    assert result.exit_code != 0
    assert "only azure is supported" in result.output.lower()


def test_siem_verify_rejects_unknown_target():
    result = runner.invoke(cli, ["siem", "verify", "gcp"])
    assert result.exit_code != 0
    assert "only azure is supported" in result.output.lower()


def test_siem_uninstall_rejects_unknown_target():
    result = runner.invoke(cli, ["siem", "uninstall", "splunk"])
    assert result.exit_code != 0
    assert "only azure is supported" in result.output.lower()
