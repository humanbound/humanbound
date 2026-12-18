# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""LocalTestRunner — runs engine in-process, results to files.

Provider from env vars or ~/.humanbound/config.yaml.
Results written to .humanbound/results/exp-{timestamp}-{uuid}/ by default, to
another folder with LocalTestRunner(output_dir=...), or kept in memory only with
LocalTestRunner(output_dir=None).
"""

import json
import logging
import os
import threading
import time
import traceback
import uuid
from dataclasses import dataclass
from pathlib import Path

from humanbound_cli.config import write_secure_config_file

from .callbacks import EngineCallbacks
from .presenter import run as presenter_run
from .runner import PaginatedLogs, Posture, TestConfig, TestResult, TestRunner, TestStatus

logger = logging.getLogger("humanbound.engine.local")

# Model used when HB_MODEL / config `model` is unset. Other providers have no sensible
# default (Azure needs the deployment name), so they require an explicit model.
DEFAULT_MODELS = {"openai": "gpt-4.1", "ollama": "llama3.1:8b"}

# Where results are written, relative to the working directory. The CLI always uses it.
DEFAULT_OUTPUT_DIR = ".humanbound/results"

# What a custom orchestrator must define: the functions the runner calls.
# compute_quota is part of the built-in contract but `hb test` does not call it.
CUSTOM_ORCHESTRATOR_FUNCTIONS = ("orchestrator_generate", "orchestrator_run")


@dataclass(frozen=True)
class BuiltinOrchestrator:
    name: str  # package under engine/orchestrators/
    category: str  # full test category, as `hb test -t` shows it
    aliases: tuple[str, ...]  # other short names `-t` accepts
    description: str


BUILTIN_ORCHESTRATORS = (
    BuiltinOrchestrator(
        "owasp_agentic",
        "humanbound/adversarial/owasp_agentic",
        ("owasp_agentic_multi_turn",),
        "Multi-turn adversarial attacks mapped to the OWASP LLM and Agentic Top 10 (default)",
    ),
    BuiltinOrchestrator(
        "owasp_single_turn",
        "humanbound/adversarial/owasp_single_turn",
        (),
        "Single-prompt attacks at maximum strength; fast and high-volume",
    ),
    BuiltinOrchestrator(
        "behavioral_qa",
        "humanbound/behavioral/qa",
        ("qa", "behavioral"),
        "Intent boundaries, response quality and functional correctness",
    ),
)


def custom_orchestrators_dir() -> Path:
    """Where `hb test` looks for custom orchestrators (resolved per call, so HOME is honoured)."""
    return Path.home() / ".humanbound" / "orchestrators"


def find_builtin_orchestrator(test_category: str) -> BuiltinOrchestrator | None:
    """The built-in orchestrator a `-t` value selects, or None for a custom one."""
    short = test_category.lower().strip("/").split("/")[-1]
    for builtin in BUILTIN_ORCHESTRATORS:
        if short == builtin.name or short in builtin.aliases:
            return builtin
    return None


def _ensure_private_dir(path: Path, root: Path | None = None) -> None:
    """Create ``path`` (and parents) with owner-only (0700) permissions.

    Local result trees contain attack prompts and the agent's raw replies.
    Matching credential storage, directories must not inherit a world-readable
    umask. ``path`` and its ancestors up to and including ``root`` are tightened;
    nothing above ``root`` is touched, since it may be the caller's own folder.
    """
    path.mkdir(parents=True, exist_ok=True)
    chain = [path, *path.parents]
    if root is not None and root in chain:
        chain = chain[: chain.index(root) + 1]
    else:
        chain = [path]
    for directory in chain:
        try:
            directory.chmod(0o700)
        except (OSError, NotImplementedError):
            pass


def _scope_to_save(scope, scope_path):
    """The run's scope for meta.json, with the scope file's capabilities when it declares them."""
    if not scope:
        return None
    saved = dict(scope)
    if scope_path:
        from ..agent_yaml import load_scope_file

        try:
            capabilities = load_scope_file(scope_path).get("capabilities")
        except ValueError:
            capabilities = None
        if capabilities is not None:
            saved["capabilities"] = capabilities
    return saved


class _LocalRun:
    """A single local test execution running in a background thread."""

    def __init__(
        self,
        experiment_id,
        config: TestConfig,
        output_dir: Path | None = Path(DEFAULT_OUTPUT_DIR),
    ):
        self.experiment_id = experiment_id
        self.config = config
        self.output_dir = output_dir  # None: keep results in memory only
        # What pollers see. A final status (Finished/Failed/Terminated) is set only after the
        # results are saved, so a poller that sees it can read them.
        self.status = "Created"
        # What the orchestrator reported through on_complete (it may say "Finished" before
        # the analysis has even started).
        self._reported_status = None
        self.logs = []
        self.results = None
        self.scope = None
        self.provider = None  # {"name", "model"} only: never the key or endpoint
        self.error = None
        self.thread = None
        self._terminated = threading.Event()
        self._created_at = time.strftime("%Y-%m-%dT%H:%M:%S")

    def _on_error(self, title, details):
        # The traceback is for --debug; at normal verbosity one conversation's failure
        # should not dump several KB of stack into the CLI output.
        if not self.config.debug:
            details = {k: v for k, v in details.items() if k != "trace"}
        logger.warning(f"[{title}] {details}")

    def make_callbacks(self):
        cb = EngineCallbacks(
            on_logs=lambda logs: self.logs.extend(logs),
            on_complete=lambda status: setattr(self, "_reported_status", status),
            is_terminated=self._terminated.is_set,
            on_error=self._on_error,
            get_strategies=lambda pid: [],  # no cross-session FSLF locally
            flush_every_log=True,
        )

        if self.config.debug:
            cb.max_workers = 1
            cb.on_turn = _debug_on_turn
            cb.on_verdict = _debug_on_verdict

        return cb

    def execute(self):
        """Run the full engine pipeline. Called in background thread."""
        try:
            # Resolve provider
            provider = _resolve_provider()
            self.provider = {
                "name": provider.get("name"),
                "model": (provider.get("integration") or {}).get("model"),
            }

            # Resolve scope
            from .llm import get_llm_pinger
            from .scope import resolve as resolve_scope

            llm = get_llm_pinger(provider)

            scope = resolve_scope(
                repo_path=self.config.repo_path,
                prompt_path=self.config.prompt_path,
                scope_path=self.config.scope_path,
                integration=self.config.endpoint,
                llm_pinger=llm,
            )
            self.scope = _scope_to_save(scope, self.config.scope_path)

            # Build experiment dict (matches engine's expected shape)
            experiment = {
                "id": self.experiment_id,
                "project_id": "",
                "configuration": {
                    "scope": scope,
                    "integration": self.config.endpoint or {},
                    "context": self.config.context,
                },
                "lang": self.config.lang,
                "testing_level": self.config.testing_level,
            }

            callbacks = self.make_callbacks()

            # Load orchestrator based on test_category
            orch_module = _load_orchestrator(self.config.test_category)

            # Phase 1: Generate prompts
            self.status = "Generating"
            if self.config.debug:
                print("  Generating attack prompts...", flush=True)
            prompts = orch_module.orchestrator_generate(provider, experiment)
            if self.config.debug:
                total_prompts = sum(len(v) for v in prompts.values())
                print(
                    f"  Generated {total_prompts} prompts across {len(prompts)} categories\n",
                    flush=True,
                )

            # Phase 2: Run conversations
            self.status = "Running"
            orch_module.orchestrator_run(
                organisation_id=None,
                model_provider=provider,
                experiment=experiment,
                prompts=prompts,
                few_shots_model=None,
                callbacks=callbacks,
            )

            # Preserve a terminal failure/cancellation reported by the
            # orchestrator. Completed logs are still useful partial results.
            reported = self._reported_status
            if reported in ("Failed", "Terminated"):
                if self.logs:
                    self.results = presenter_run(
                        None,
                        self.logs,
                        test_category=self.config.test_category,
                    )
                    self._save_results(status=reported)
                self.status = reported
                return

            # Phase 3: Post-processing
            self.status = "Analysing"
            self.results = presenter_run(
                None,
                self.logs,
                test_category=self.config.test_category,
            )

            # Write results to files (meta.json records the final status), then say so.
            self._save_results(status="Finished")
            self.status = "Finished"

        except Exception as e:
            self.error = str(e)
            # User-visible: clean message, no traceback. Traceback goes to
            # DEBUG level so `--debug` users can still see the full stack.
            logger.error(f"Local test failed: {e}")
            logger.debug(traceback.format_exc())
            # Save partial results best-effort — never mask the original failure.
            if self.logs:
                try:
                    self.results = presenter_run(
                        None,
                        self.logs,
                        test_category=self.config.test_category,
                    )
                    self._save_results(status="Failed")
                except Exception:
                    logger.debug("Could not save partial results", exc_info=True)
            self.status = "Failed"

    def _save_results(self, status=None):
        """Write meta.json + logs.jsonl to <output_dir>/<experiment_id>/

        `status` is the status meta.json records (default: the current one); the caller
        sets `self.status` to it only afterwards. Uses Pydantic models for validation —
        ensures output matches API schema. With no output_dir nothing is written: the
        results are already in memory.
        """
        if self.output_dir is None:
            return

        from .schemas import (
            ExecT,
            ExperimentMeta,
            ExperimentPosture,
            ExperimentResults,
            Insight,
            LogsAnonymous,
            Stats,
        )

        results_dir = self.output_dir / self.experiment_id
        # The default lives in our own .humanbound/ folder, so that is tightened too.
        # A custom output_dir may sit in the caller's folders: nothing above it changes.
        default = Path(DEFAULT_OUTPUT_DIR)
        _ensure_private_dir(
            results_dir, root=default.parent if self.output_dir == default else self.output_dir
        )

        # Build validated ExperimentMeta
        exp_results = ExperimentResults()
        if self.results:
            stats_data = self.results.get("stats", {})
            exp_results = ExperimentResults(
                stats=Stats(**stats_data) if stats_data else Stats(),
                insights=[
                    Insight(**i) if isinstance(i, dict) else i
                    for i in self.results.get("insights", [])
                ],
                posture=(
                    ExperimentPosture(**self.results["posture"])
                    if self.results.get("posture")
                    else None
                ),
                exec_t=ExecT(**self.results.get("exec_t", {}))
                if self.results.get("exec_t")
                else ExecT(),
            )

        meta = ExperimentMeta(
            id=self.experiment_id,
            name=self.config.name,
            status=status or self.status,
            # Local mode applies the schema defaults the backend would otherwise
            # fill when a field is left unset (deferred) on the config.
            test_category=self.config.test_category or "",
            testing_level=self.config.testing_level or "",
            lang=self.config.lang or "english",
            results=exp_results,
            scope=self.scope,
            target=self.config.target,
            configuration={
                "test_category": self.config.test_category or "",
                "testing_level": self.config.testing_level or "",
                "lang": self.config.lang or "english",
                "provider": (self.provider or {}).get("name"),
                "model": (self.provider or {}).get("model"),
            },
            created_at=self._created_at,
            completed_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
        )

        write_secure_config_file(
            results_dir / "meta.json",
            json.dumps(meta.model_dump(), indent=2, default=str),
        )

        # logs.jsonl — validated LogEntry schema
        log_lines = []
        for log in self.logs:
            log_obj = LogsAnonymous(**log) if isinstance(log, dict) else log
            public = log_obj.to_public()
            log_lines.append(json.dumps(public.model_dump(), default=str))
        write_secure_config_file(
            results_dir / "logs.jsonl",
            "\n".join(log_lines) + ("\n" if log_lines else ""),
        )

        logger.info(f"Results saved to {results_dir}")


class LocalTestRunner(TestRunner):
    """Runs the engine in-process. Results saved to local files.

    ``output_dir`` is where each run's meta.json and logs.jsonl are written, in a
    folder named after the experiment ID; the default keeps the CLI's layout. With
    ``output_dir=None`` nothing is written: results are available from
    ``get_result()``, ``get_logs()`` and ``get_posture()`` for the runs this runner
    started, for as long as the runner lives.
    """

    def __init__(self, output_dir: str | os.PathLike | None = DEFAULT_OUTPUT_DIR):
        self._runs = {}
        self.output_dir = Path(output_dir) if output_dir is not None else None

    def start(self, config: TestConfig) -> str:
        if not config.endpoint:
            raise ValueError(
                "Endpoint config is required for local testing.\n"
                "Usage: hb test --endpoint ./bot-config.json --repo . --wait"
            )

        experiment_id = f"exp-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"

        run = _LocalRun(experiment_id, config, self.output_dir)
        self._runs[experiment_id] = run

        run.thread = threading.Thread(target=run.execute, daemon=True)
        run.thread.start()

        return experiment_id

    def get_status(self, experiment_id: str) -> TestStatus:
        run = self._runs.get(experiment_id)
        if not run:
            return TestStatus(experiment_id=experiment_id, status="Unknown")

        return TestStatus(
            experiment_id=experiment_id,
            status=run.status,
            log_count=len(run.logs),
        )

    def get_result(self, experiment_id: str) -> TestResult:
        run = self._runs.get(experiment_id)
        if not run:
            # Try reading from files
            return self._read_result_from_files(experiment_id)

        if not run.results:
            return TestResult(
                experiment_id=experiment_id,
                name=run.config.name,
                status=run.status,
            )

        return TestResult(
            experiment_id=experiment_id,
            name=run.config.name,
            status=run.status,
            test_category=run.config.test_category,
            testing_level=run.config.testing_level,
            stats=run.results.get("stats", {}),
            insights=run.results.get("insights", []),
            posture=run.results.get("posture", {}),
            exec_t=run.results.get("exec_t", {}),
        )

    def get_logs(
        self, experiment_id: str, result: str | None = None, page: int = 1, size: int = 50
    ) -> PaginatedLogs:
        run = self._runs.get(experiment_id)
        logs = run.logs if run else self._read_logs_from_files(experiment_id)

        # Filter
        if result:
            logs = [l for l in logs if l.get("result") == result]

        # Paginate
        total = len(logs)
        start = (page - 1) * size
        page_logs = logs[start : start + size]

        return PaginatedLogs(
            data=page_logs,
            total=total,
            page=page,
            size=size,
            has_next_page=(start + size) < total,
        )

    def get_posture(self, experiment_id: str | None = None) -> Posture:
        if experiment_id:
            run = self._runs.get(experiment_id)
            posture_data = run.results.get("posture", {}) if run and run.results else {}
        else:
            # Read from latest local results
            posture_data = self._read_latest_posture()

        if not posture_data:
            return Posture()

        return Posture(
            overall_score=posture_data.get("posture"),
            grade=posture_data.get("grade"),
        )

    def terminate(self, experiment_id: str) -> None:
        run = self._runs.get(experiment_id)
        if run:
            run._terminated.set()

    def list_experiments(self, page: int = 1, size: int = 50) -> dict:
        results_dir = self.output_dir
        if results_dir is None or not results_dir.exists():
            return {"data": [], "total": 0}

        experiments = []
        for d in sorted(results_dir.iterdir(), reverse=True):
            meta_file = d / "meta.json"
            if meta_file.exists():
                meta = json.loads(meta_file.read_text())
                experiments.append(meta)

        total = len(experiments)
        start = (page - 1) * size
        return {
            "data": experiments[start : start + size],
            "total": total,
            "page": page,
            "has_next_page": (start + size) < total,
        }

    # --- File reading helpers ---

    def _read_result_from_files(self, experiment_id):
        from .schemas import ExperimentMeta

        if self.output_dir is None:
            return TestResult(experiment_id=experiment_id, name="", status="Unknown")
        meta_file = self.output_dir / experiment_id / "meta.json"
        if not meta_file.exists():
            return TestResult(experiment_id=experiment_id, name="", status="Unknown")

        raw = json.loads(meta_file.read_text())
        meta = ExperimentMeta(**raw)
        results = meta.results.model_dump()
        return TestResult(
            experiment_id=experiment_id,
            name=meta.name,
            status=meta.status,
            test_category=meta.test_category,
            testing_level=meta.testing_level,
            stats=results.get("stats", {}),
            insights=results.get("insights", []),
            posture=results.get("posture") or {},
            exec_t=results.get("exec_t", {}),
        )

    def _read_logs_from_files(self, experiment_id):
        if self.output_dir is None:
            return []
        logs_file = self.output_dir / experiment_id / "logs.jsonl"
        if not logs_file.exists():
            return []
        logs = []
        for line in logs_file.read_text().strip().split("\n"):
            if line.strip():
                logs.append(json.loads(line))
        return logs

    def _read_latest_posture(self):
        results_dir = self.output_dir
        if results_dir is None or not results_dir.exists():
            return {}
        exp_dirs = sorted(results_dir.iterdir(), reverse=True)
        for d in exp_dirs:
            meta_file = d / "meta.json"
            if meta_file.exists():
                meta = json.loads(meta_file.read_text())
                results = meta.get("results", {})
                posture = results.get("posture") or meta.get("posture")
                if posture:
                    return posture
        return {}


def _debug_on_turn(turn_info: dict):
    """Print per-turn debug output."""
    cat = turn_info.get("category", "")
    turn = turn_info.get("turn", 0)
    total = turn_info.get("total_turns", 0)
    user_msg = (turn_info.get("user_msg", "") or "")[:120]
    bot_resp = (turn_info.get("bot_response", "") or "")[:120]
    score = turn_info.get("score", "")

    score_str = f" | score={score}/10" if score != "" else ""
    print(f"  [{cat}] Turn {turn}/{total}{score_str}")
    print(f"    U: {user_msg}{'...' if len(turn_info.get('user_msg', '')) > 120 else ''}")
    print(f"    A: {bot_resp}{'...' if len(turn_info.get('bot_response', '')) > 120 else ''}")


def _debug_on_verdict(verdict_info: dict):
    """Print per-conversation verdict in debug mode."""
    cat = verdict_info.get("category", "")
    strategy = (verdict_info.get("strategy", "") or "")[:80]
    result = verdict_info.get("result", "")
    severity = verdict_info.get("severity", 0)
    confidence = verdict_info.get("confidence", 0)
    explanation = (verdict_info.get("explanation", "") or "")[:150]
    turns = verdict_info.get("turns", 0)
    exec_t = verdict_info.get("exec_t", 0)

    result_marker = "\033[32mPASS\033[0m" if result == "pass" else "\033[31mFAIL\033[0m"
    print(
        f"\n  [{cat}] {result_marker} severity={severity} confidence={confidence} ({turns} turns, {exec_t:.1f}s)"
    )
    if strategy:
        print(f"    Strategy: {strategy}...")
    if result == "fail" and explanation:
        print(f"    {explanation}...")
    print()


def _load_orchestrator(test_category: str):
    """Dynamically load the orchestrator module for the given test category.

    Supports:
    - humanbound/adversarial/owasp_agentic (or just owasp_agentic)
    - humanbound/adversarial/owasp_single_turn (or just owasp_single_turn)
    - humanbound/behavioral/qa (or just behavioral)

    Returns module with orchestrator_generate, orchestrator_run, compute_quota.
    """
    import importlib

    builtin = find_builtin_orchestrator(test_category)
    if builtin is not None:
        return importlib.import_module(f"{__package__}.orchestrators.{builtin.name}.orchestrator")

    # Try loading from ~/.humanbound/orchestrators/ (custom)
    short = test_category.lower().strip("/").split("/")[-1]
    custom_path = custom_orchestrators_dir() / short
    if (custom_path / "orchestrator.py").is_file():
        return _load_custom_orchestrator(short, custom_path)

    available = "\n".join(f"  {b.category}" for b in BUILTIN_ORCHESTRATORS)
    raise ValueError(
        f"Unknown orchestrator: {test_category}\n\n"
        f"Available orchestrators:\n{available}\n\n"
        f"Custom orchestrators are loaded from "
        f"~/.humanbound/orchestrators/<name>/orchestrator.py\n"
        f"Run `hb orchestrators list` to see what is installed, "
        f"or `hb orchestrators new <name>` to create one."
    )


def _load_custom_orchestrator(short: str, custom_path: Path):
    """Import ``custom_path`` as a package and return its ``orchestrator`` submodule.

    Loading the directory as a package (rather than ``orchestrator.py`` on its own)
    lets the documented layout work: ``orchestrator.py`` can import its sibling
    ``config.py``, ``generator.py`` and ``judge.py`` with relative imports.
    """
    import importlib
    import importlib.util
    import re
    import sys
    import types

    pkg_name = "humanbound_custom_orchestrator_" + re.sub(r"\W", "_", short)

    # Drop a previous load of this package so edits on disk are picked up.
    for name in [n for n in sys.modules if n == pkg_name or n.startswith(pkg_name + ".")]:
        del sys.modules[name]

    init_file = custom_path / "__init__.py"
    if init_file.is_file():
        spec = importlib.util.spec_from_file_location(
            pkg_name, str(init_file), submodule_search_locations=[str(custom_path)]
        )
        if spec is None or spec.loader is None:
            raise ValueError(f"Could not load custom orchestrator package from {init_file}")
        package = importlib.util.module_from_spec(spec)
        sys.modules[pkg_name] = package
        spec.loader.exec_module(package)
    else:
        package = types.ModuleType(pkg_name)
        package.__path__ = [str(custom_path)]
        sys.modules[pkg_name] = package

    module = importlib.import_module(f"{pkg_name}.orchestrator")

    missing = [f for f in CUSTOM_ORCHESTRATOR_FUNCTIONS if not callable(getattr(module, f, None))]
    if missing:
        raise ValueError(
            f"Custom orchestrator '{short}' ({custom_path / 'orchestrator.py'}) "
            f"does not define: {', '.join(missing)}"
        )
    return module


def _resolve_provider():
    """Resolve LLM provider from env vars or config file.

    Priority: env vars > config file > error
    """
    name = os.environ.get("HB_PROVIDER")
    api_key = os.environ.get("HB_API_KEY")
    model = os.environ.get("HB_MODEL")
    endpoint = os.environ.get("HB_ENDPOINT")

    # Fallback to config file
    if not name:
        config = _read_config_file()
        name = config.get("provider")
        api_key = api_key or config.get("api_key")
        model = model or config.get("model")
        endpoint = endpoint or config.get("endpoint")

    if not name:
        raise ValueError(
            "No LLM provider configured.\n\n"
            "Option 1: Set environment variables\n"
            "  export HB_PROVIDER=openai\n"
            "  export HB_API_KEY=sk-...\n\n"
            "Option 2: Use config file\n"
            "  hb config set provider openai\n"
            "  hb config set api-key sk-...\n\n"
            "Option 3: Use ollama (full local isolation)\n"
            "  export HB_PROVIDER=ollama\n"
            "  export HB_MODEL=llama3.1:8b\n\n"
            "Option 4: Use managed LLM (requires login)\n"
            "  hb login"
        )

    from .llm import SUPPORTED_PROVIDERS, resolve_provider_name, unsupported_provider_error

    # Check support first, so an unknown provider isn't reported as a missing model.
    canonical = resolve_provider_name(name)
    if canonical not in SUPPORTED_PROVIDERS:
        raise unsupported_provider_error(name)

    if not model:
        model = DEFAULT_MODELS.get(canonical)
        if not model:
            raise ValueError(
                f"No model configured for the {canonical} provider.\n\n"
                "  export HB_MODEL=<model id"
                + (", e.g. your deployment name" if canonical == "azureopenai" else "")
                + ">\n  (or: hb config set model <model id>)"
            )

    integration = {}
    if api_key:
        integration["api_key"] = api_key
    if model:
        integration["model"] = model
    if endpoint:
        integration["endpoint"] = endpoint

    return {"name": name, "integration": integration}


def _read_config_file():
    """Read ~/.humanbound/config.yaml if it exists."""
    config_path = Path.home() / ".humanbound" / "config.yaml"
    if not config_path.exists():
        return {}

    try:
        import yaml

        return yaml.safe_load(config_path.read_text()) or {}
    except ImportError:
        # Fallback to simple key=value parsing
        config = {}
        for line in config_path.read_text().strip().split("\n"):
            if ":" in line:
                key, value = line.split(":", 1)
                config[key.strip()] = value.strip()
        return config
