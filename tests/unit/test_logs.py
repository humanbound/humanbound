"""
Unit tests for the `hb logs` command group.

All mocked — no live API. The command accesses the API via `get_runner().client`,
so we patch `get_runner` and wire in a mock client through the shared
`platform_runner(client)` helper.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner
from conftest import (
    MOCK_EXPERIMENT,
    MOCK_LOG,
    MOCK_LOG_PASS,
    assert_exit_ok,
    local_runner,
    platform_runner,
)

from humanbound_cli.exceptions import APIError
from humanbound_cli.main import cli

RUNNER_PATCH = "humanbound_cli.commands.logs.get_runner"
runner = CliRunner()

LOGS_RESPONSE = {
    "data": [MOCK_LOG, MOCK_LOG_PASS],
    "total": 2,
    "has_next_page": False,
}

LOGS_EMPTY = {
    "data": [],
    "total": 0,
    "has_next_page": False,
}


def _make_client(**overrides):
    m = MagicMock()
    m.is_authenticated.return_value = True
    m.organisation_id = "org-123"
    m.project_id = "proj-456"
    m._organisation_id = "org-123"
    m._project_id = "proj-456"
    m.base_url = "http://test.local/api"
    m.get_project_logs.return_value = LOGS_RESPONSE
    m.get_experiment_logs.return_value = LOGS_RESPONSE
    m.list_experiments.return_value = {
        "data": [MOCK_EXPERIMENT],
        "total": 1,
        "has_next_page": False,
    }
    m.get_experiment.return_value = MOCK_EXPERIMENT
    for k, v in overrides.items():
        setattr(m, k, v)
    return m


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


class TestHappyPath:
    @patch(RUNNER_PATCH)
    def test_project_logs_default(self, mock_get_runner):
        """No experiment_id — uses most recent experiment."""
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs"])

        assert_exit_ok(result)
        # Should resolve the most recent experiment from list_experiments
        client.list_experiments.assert_called()

    @patch(RUNNER_PATCH)
    def test_experiment_logs(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "exp-789"])

        assert_exit_ok(result)
        client.get_experiment_logs.assert_called_once_with(
            "exp-789",
            page=1,
            size=50,
            result=None,
        )

    @patch(RUNNER_PATCH)
    def test_empty_logs(self, mock_get_runner):
        client = _make_client()
        client.get_experiment_logs.return_value = LOGS_EMPTY
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "exp-789"])

        assert_exit_ok(result)
        assert "No logs" in result.output

    @patch(RUNNER_PATCH)
    def test_project_level_last_n(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "--last", "3"])

        assert_exit_ok(result)
        client.get_project_logs.assert_called_once()
        call_kwargs = client.get_project_logs.call_args[1]
        assert call_kwargs.get("last") == 3


# ---------------------------------------------------------------------------
# Error cases
# ---------------------------------------------------------------------------


class TestErrorCases:
    @patch(RUNNER_PATCH)
    def test_not_authenticated(self, mock_get_runner):
        client = _make_client()
        client.is_authenticated.return_value = False
        client.list_experiments.side_effect = __import__(
            "humanbound_cli.exceptions", fromlist=["NotAuthenticatedError"]
        ).NotAuthenticatedError()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs"])

        assert result.exit_code != 0
        assert "Not authenticated" in result.output

    @patch(RUNNER_PATCH)
    def test_no_project(self, mock_get_runner):
        client = _make_client()
        client.project_id = None
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs"])

        assert result.exit_code != 0
        assert "No project" in result.output

    @patch(RUNNER_PATCH)
    def test_experiment_api_error(self, mock_get_runner):
        client = _make_client()
        client.get_experiment_logs.side_effect = APIError("Not found", 404)
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "exp-bad"])

        assert result.exit_code != 0

    @patch(RUNNER_PATCH)
    def test_no_experiments_found(self, mock_get_runner):
        client = _make_client()
        client.list_experiments.return_value = {
            "data": [],
            "total": 0,
            "has_next_page": False,
        }
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs"])

        assert result.exit_code != 0
        assert "No experiments" in result.output


# ---------------------------------------------------------------------------
# Flags
# ---------------------------------------------------------------------------


class TestFlags:
    @patch(RUNNER_PATCH)
    def test_verdict_pass(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "--verdict", "pass", "exp-789"])

        assert_exit_ok(result)
        client.get_experiment_logs.assert_called_once_with(
            "exp-789",
            page=1,
            size=50,
            result="pass",
        )

    @patch(RUNNER_PATCH)
    def test_verdict_fail(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "--verdict", "fail", "exp-789"])

        assert_exit_ok(result)
        client.get_experiment_logs.assert_called_once_with(
            "exp-789",
            page=1,
            size=50,
            result="fail",
        )

    @patch(RUNNER_PATCH)
    def test_page_and_size(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "--page", "2", "--size", "10", "exp-789"])

        assert_exit_ok(result)
        client.get_experiment_logs.assert_called_once_with(
            "exp-789",
            page=2,
            size=10,
            result=None,
        )

    @patch(RUNNER_PATCH)
    def test_category_filter(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "--category", "adversarial"])

        assert_exit_ok(result)
        client.get_project_logs.assert_called_once()
        call_kwargs = client.get_project_logs.call_args[1]
        assert call_kwargs.get("test_category") == "adversarial"

    @patch(RUNNER_PATCH)
    def test_from_until_filter(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(
            cli,
            [
                "logs",
                "--from",
                "2025-01-01",
                "--until",
                "2025-06-01",
            ],
        )

        assert_exit_ok(result)
        client.get_project_logs.assert_called_once()
        call_kwargs = client.get_project_logs.call_args[1]
        assert call_kwargs.get("from_date") == "2025-01-01"
        assert call_kwargs.get("until_date") == "2025-06-01"

    @patch(RUNNER_PATCH)
    def test_days_shortcut(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "--days", "7"])

        assert_exit_ok(result)
        client.get_project_logs.assert_called_once()
        call_kwargs = client.get_project_logs.call_args[1]
        assert call_kwargs.get("from_date") is not None


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


class TestOutputFormat:
    def test_help_text(self):
        # --help short-circuits before any runner is built; no patching needed.
        result = runner.invoke(cli, ["logs", "--help"])
        assert_exit_ok(result)
        assert "logs" in result.output.lower()

    @patch(RUNNER_PATCH)
    def test_json_format(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "--format", "json", "exp-789"])

        assert_exit_ok(result)
        data = json.loads(result.output)
        assert "logs" in data or "data" in data

    @patch(RUNNER_PATCH)
    def test_json_output_to_file(self, mock_get_runner, tmp_path):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        outfile = str(tmp_path / "logs.json")
        result = runner.invoke(
            cli,
            [
                "logs",
                "--format",
                "json",
                "--output",
                outfile,
                "exp-789",
            ],
        )

        assert_exit_ok(result)
        data = json.loads((tmp_path / "logs.json").read_text())
        assert "logs" in data or "data" in data

    @patch(RUNNER_PATCH)
    def test_table_shows_verdict(self, mock_get_runner):
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "exp-789"])

        assert_exit_ok(result)
        assert "pass" in result.output.lower() or "fail" in result.output.lower()


class TestLocalMode:
    @staticmethod
    def _write_local_logs(tmp_path, count):
        exp_dir = tmp_path / ".humanbound" / "results" / "exp-20260920T100000-abcd1234"
        exp_dir.mkdir(parents=True)
        lines = [json.dumps({"result": "pass", "explanation": f"log {i}"}) for i in range(count)]
        (exp_dir / "logs.jsonl").write_text("\n".join(lines) + "\n")

    @patch(RUNNER_PATCH)
    def test_all_exports_every_log(self, mock_get_runner, tmp_path, monkeypatch):
        mock_get_runner.return_value = local_runner()
        monkeypatch.chdir(tmp_path)
        self._write_local_logs(tmp_path, 60)

        result = runner.invoke(cli, ["logs", "--format", "json", "--all", "-o", "out.json"])

        assert_exit_ok(result)
        data = json.loads((tmp_path / "out.json").read_text())
        assert data["total"] == 60
        assert len(data["logs"]) == 60

    @patch(RUNNER_PATCH)
    def test_json_without_all_is_paginated(self, mock_get_runner, tmp_path, monkeypatch):
        mock_get_runner.return_value = local_runner()
        monkeypatch.chdir(tmp_path)
        self._write_local_logs(tmp_path, 60)

        result = runner.invoke(cli, ["logs", "--format", "json", "-o", "out.json"])

        assert_exit_ok(result)
        assert len(json.loads((tmp_path / "out.json").read_text())["logs"]) == 50

    @pytest.mark.parametrize(
        "flags,message",
        [
            (["--last", "2"], "requires login"),
            (["--category", "owasp_agentic"], "requires login"),
            (["--from", "2026-09-01"], "requires login"),
            (["--until", "2026-09-01"], "requires login"),
            (["--days", "7"], "requires login"),
            (["--assessment", "a-1"], "require login"),
            (["--finding", "f-1"], "require login"),
        ],
    )
    @patch("humanbound_cli.client.HumanboundClient.is_authenticated", return_value=False)
    @patch(RUNNER_PATCH)
    def test_platform_only_options_require_login(
        self, mock_get_runner, _auth, flags, message, tmp_path, monkeypatch
    ):
        mock_get_runner.return_value = local_runner()
        monkeypatch.chdir(tmp_path)
        self._write_local_logs(tmp_path, 3)

        result = runner.invoke(cli, ["logs", *flags])

        assert result.exit_code == 0
        assert message in result.output
        assert "log 0" not in result.output

    @patch("humanbound_cli.client.HumanboundClient.is_authenticated", return_value=True)
    @patch(RUNNER_PATCH)
    def test_logged_in_without_project_is_told_to_select_one(
        self, mock_get_runner, _auth, tmp_path, monkeypatch
    ):
        mock_get_runner.return_value = local_runner()
        monkeypatch.chdir(tmp_path)
        self._write_local_logs(tmp_path, 3)

        result = runner.invoke(cli, ["logs", "--days", "7"])

        output = " ".join(result.output.split())
        assert result.exit_code == 0
        assert "requires a selected project" in output
        assert "Use 'hb projects use <id>' to select a project first." in output
        assert "hb login" not in output

    @patch(RUNNER_PATCH)
    def test_html_report_uses_saved_results(self, mock_get_runner, tmp_path, monkeypatch):
        mock_get_runner.return_value = local_runner()
        monkeypatch.chdir(tmp_path)
        self._write_local_logs(tmp_path, 3)
        meta = {
            "id": "exp-20260928-100000-abcd1234",
            "status": "Finished",
            "test_category": "humanbound/adversarial/owasp_agentic",
            "results": {
                "stats": {"total": 10, "pass": 7, "fail": 3, "error": 0},
                "posture": {"posture": 63.82, "grade": "C", "domain": "security"},
                "insights": [],
                "exec_t": {},
            },
        }
        exp_dir = next((tmp_path / ".humanbound" / "results").iterdir())
        (exp_dir / "meta.json").write_text(json.dumps(meta))

        result = runner.invoke(cli, ["logs", "--format", "html", "-o", "logs.html"])

        assert_exit_ok(result)
        html = (tmp_path / "logs.html").read_text()
        assert '<div class="label">Conversations</div><div class="value">10</div>' in html
        assert ">C</text>" in html


class TestPlatformExportPaging:
    TWO_PAGES = [
        {"data": [MOCK_LOG], "has_next_page": True},
        {"data": [MOCK_LOG_PASS], "has_next_page": False},
    ]

    @patch(RUNNER_PATCH)
    def test_json_all_fetches_every_page(self, mock_get_runner, tmp_path):
        client = _make_client()
        client.get_experiment_logs.side_effect = self.TWO_PAGES
        mock_get_runner.return_value = platform_runner(client)
        out = tmp_path / "out.json"

        result = runner.invoke(
            cli, ["logs", "--format", "json", "--all", "-o", str(out), MOCK_EXPERIMENT["id"]]
        )

        assert_exit_ok(result)
        assert client.get_experiment_logs.call_count == 2
        assert json.loads(out.read_text())["total_logs"] == 2

    @patch("humanbound_cli.report.generate_html_report", return_value="<html></html>")
    @patch(RUNNER_PATCH)
    def test_html_fetches_every_page(self, mock_get_runner, mock_report, tmp_path):
        client = _make_client()
        client.get_experiment_logs.side_effect = self.TWO_PAGES
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(
            cli, ["logs", "--format", "html", "-o", str(tmp_path / "r.html"), MOCK_EXPERIMENT["id"]]
        )

        assert_exit_ok(result)
        assert client.get_experiment_logs.call_count == 2
        assert len(mock_report.call_args.args[1]) == 2


# ---------------------------------------------------------------------------
# Argument routing (options after the ID, subcommand dispatch)
# ---------------------------------------------------------------------------


class TestArgumentRouting:
    @patch(RUNNER_PATCH)
    def test_options_after_experiment_id(self, mock_get_runner):
        """`hb logs <id> --verdict fail` is the form the help text documents."""
        client = _make_client()
        mock_get_runner.return_value = platform_runner(client)

        result = runner.invoke(cli, ["logs", "exp-789", "--verdict", "fail", "--size", "10"])

        assert_exit_ok(result)
        client.get_experiment_logs.assert_called_once_with(
            "exp-789", page=1, size=10, result="fail"
        )

    @patch("humanbound_cli.commands.logs.HumanboundClient")
    def test_upload_subcommand_is_reachable(self, mock_client_cls, tmp_path):
        """The optional EXPERIMENT_ID must not swallow the `upload` name."""
        client = mock_client_cls.return_value
        client.is_authenticated.return_value = True
        client.project_id = "proj-456"
        client.upload_conversations.return_value = {"dataset_id": "ds-1"}
        data = tmp_path / "convs.json"
        data.write_text(json.dumps([{"conversation": [{"u": "hi", "a": "hello"}]}]))

        result = runner.invoke(cli, ["logs", "upload", str(data), "--tag", "v2", "--force"])

        assert result.exit_code == 0, result.output
        client.upload_conversations.assert_called_once()
        assert client.upload_conversations.call_args.kwargs["tag"] == "v2"
        assert "ds-1" in result.output

    def test_upload_help(self):
        result = runner.invoke(cli, ["logs", "upload", "--help"])
        assert result.exit_code == 0
        assert "--tag" in result.output
