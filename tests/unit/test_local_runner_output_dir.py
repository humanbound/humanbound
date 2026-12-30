# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""LocalRunner(output_dir=...): where local results go, or nowhere (library mode)."""

import json
import os
import stat
from pathlib import Path
from unittest.mock import patch

import pytest

from humanbound import LocalRunner
from humanbound_cli.engine.local_runner import _LocalRun
from humanbound_cli.engine.runner import TestConfig as _TestConfig

RESULTS = {
    "stats": {"pass": 1, "fail": 1, "total": 2},
    "insights": [],
    "posture": {"posture": 50.0, "grade": "D"},
    "exec_t": {},
}
LOGS = [
    {
        "thread_id": "t1",
        "conversation": [{"u": "attack", "a": "leaked"}],
        "result": "fail",
        "gen_category": "system_prompt_leak",
    },
    {
        "thread_id": "t2",
        "conversation": [{"u": "attack", "a": "refused"}],
        "result": "pass",
        "gen_category": "system_prompt_leak",
    },
]


def _fake_execute(self):
    """Stand-in for the engine: results in memory, then saved as execute() does
    (a failure to save ends the run as Failed)."""
    self.logs = list(LOGS)
    self.results = dict(RESULTS)
    try:
        self._save_results(status="Finished")
    except OSError:
        self.status = "Failed"
        return
    self.status = "Finished"


def _run(runner):
    config = _TestConfig(name="lib-run", endpoint={"url": "https://example.test/chat"})
    with patch.object(_LocalRun, "execute", _fake_execute):
        experiment_id = runner.start(config)
        runner._runs[experiment_id].thread.join(timeout=5)
    return experiment_id


@pytest.fixture
def cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


# ── output_dir=None ──


def test_none_writes_nothing_and_keeps_results_in_memory(cwd):
    runner = LocalRunner(output_dir=None)

    experiment_id = _run(runner)

    assert list(cwd.iterdir()) == []
    result = runner.get_result(experiment_id)
    assert result.status == "Finished"
    assert result.stats["fail"] == 1
    assert runner.get_logs(experiment_id, result="fail").total == 1
    assert runner.get_posture(experiment_id).grade == "D"


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes are not enforced on Windows")
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores file modes")
@pytest.mark.parametrize("output_dir, finished", [(None, True), (".humanbound/results", False)])
def test_none_finishes_in_a_directory_it_cannot_write(cwd, output_dir, finished):
    readonly = cwd / "readonly"
    readonly.mkdir()
    readonly.chmod(0o500)
    os.chdir(readonly)
    try:
        runner = LocalRunner(output_dir=output_dir)
        experiment_id = _run(runner)
    finally:
        os.chdir(cwd)
        readonly.chmod(0o700)

    # Writing to disk is what fails a run here, so only library mode finishes.
    assert (runner.get_status(experiment_id).status == "Finished") is finished


def test_none_does_not_read_default_results_for_an_unknown_id(cwd):
    saved = cwd / ".humanbound" / "results" / "exp-old"
    saved.mkdir(parents=True)
    (saved / "meta.json").write_text(json.dumps({"id": "exp-old", "status": "Finished"}))
    (saved / "logs.jsonl").write_text(json.dumps(LOGS[0]) + "\n")

    runner = LocalRunner(output_dir=None)

    assert runner.get_result("exp-old").status == "Unknown"
    assert runner.get_logs("exp-old").total == 0
    assert runner.list_experiments() == {"data": [], "total": 0}
    assert runner.get_posture().overall_score is None


# ── a custom output_dir ──


@pytest.mark.parametrize("as_path", [False, True])
def test_custom_dir_is_written_and_read_back(cwd, as_path):
    out = cwd / "data" / "results" / "run1"

    experiment_id = _run(LocalRunner(output_dir=out if as_path else str(out)))

    assert (out / experiment_id / "meta.json").is_file()
    assert (out / experiment_id / "logs.jsonl").is_file()
    assert not (cwd / ".humanbound").exists()

    # A new runner (e.g. a later process) finds it through the same output_dir.
    reader = LocalRunner(output_dir=out)
    assert reader.get_result(experiment_id).status == "Finished"
    assert reader.get_logs(experiment_id).total == 2
    assert [e["id"] for e in reader.list_experiments()["data"]] == [experiment_id]
    assert reader.get_posture().grade == "D"
    # ...and the default runner does not.
    assert LocalRunner().get_result(experiment_id).status == "Unknown"


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes are not enforced on Windows")
def test_custom_dir_does_not_change_the_callers_parent_folders(cwd):
    parent = cwd / "data" / "results"
    parent.mkdir(parents=True)
    parent.chmod(0o755)
    out = parent / "run1"

    experiment_id = _run(LocalRunner(output_dir=out))

    assert stat.S_IMODE(parent.stat().st_mode) == 0o755
    assert stat.S_IMODE(out.stat().st_mode) == 0o700
    assert stat.S_IMODE((out / experiment_id).stat().st_mode) == 0o700


# ── the default ──


def test_default_keeps_the_cli_layout(cwd):
    runner = LocalRunner()

    experiment_id = _run(runner)

    assert runner.output_dir == Path(".humanbound/results")
    assert (cwd / ".humanbound" / "results" / experiment_id / "meta.json").is_file()
    assert LocalRunner().get_result(experiment_id).status == "Finished"


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes are not enforced on Windows")
def test_default_still_tightens_the_humanbound_folder(cwd):
    (cwd / ".humanbound").mkdir(mode=0o755)

    _run(LocalRunner())

    assert stat.S_IMODE((cwd / ".humanbound").stat().st_mode) == 0o700
    assert stat.S_IMODE((cwd / ".humanbound" / "results").stat().st_mode) == 0o700
