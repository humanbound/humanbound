# Changelog

All notable changes to `humanbound` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **`LocalRunner(output_dir=...)` chooses where local results go** (#177).
  The default, `.humanbound/results`, keeps today's layout, and the CLI always
  uses it. Another folder is written to and read back from (`get_result()`,
  `get_logs()`, `list_experiments()`, `get_posture()`); only that folder and
  the run folders in it are set to owner-only, never the folders above it.
  `output_dir=None` writes nothing: results stay in memory for the runs this
  runner started, so a run in a directory you can't write to no longer ends as
  `Failed`, and an unknown experiment ID is never looked up on disk.
- **`--capabilities` and scope files accept `web_fetch`.** The platform's web
  content injection test needs it: `--capabilities web_fetch=on`, or
  `web_fetch: true` in a scope file. It is declared-only: `all=on` does not set
  it.
- **Local runs read `chat_completion.response_path`.** When set, the reply is
  read from that dotted path before the usual key scan, as the platform does,
  so one `bot-config.json` gives the same reply on both.

### Documentation
- **Agent Configuration documents `chat_completion.response_path`** and the
  platform's web content injection test (requirements, how to run it, what an
  inconclusive case means).

## [2.18.0] — 2026-12-18

### Added
- **Firewall decisions in Sentinel.** `hb siem install azure` subscribes its
  webhook to `firewall.verdict`, which fills the dashboard's AI Firewall tiles.
  Re-run the install to update an existing webhook.
- **Policy changes in Sentinel.** `hb siem install azure` and
  `hb webhooks add` also subscribe to `policy.applied` and `policy.reverted`.
- `hb webhooks add` also subscribes to `capabilities.changed` by default.
- **Guardrail policy loosened rule in Sentinel.** `hb siem install azure`
  deploys a sixth analytic rule that opens an incident when an automatic policy
  revision leaves an agent with fewer restricted or more permitted intents.
  Re-run the install to add it to an existing workspace.
- **`--capabilities` and scope files accept `document_ingestion` and
  `code_exec`.** The platform's document tests need `document_ingestion`, which
  the CLI used to reject as an unknown key. `document_ingestion` takes the
  document formats the agent reads (`text`, `pdf`, `docx`, `xlsx`, `pptx`):
  `--capabilities document_ingestion=pdf,docx`, `=on` for every format, `=off`
  for none; a scope file takes a list or `true`/`false`. `code_exec` is
  `on`/`off`. Both are declared-only: `all=on` still sets only `tools`,
  `memory`, `inter_agent` and `reasoning_model`.

### Fixed
- **Local runs send `""` for document placeholders, not `null`.** A
  `bot-config.json` with `$DOCUMENT_TEXT`, `$DOCUMENT_B64` or a `$FILE_*`
  upload value (for the platform's document test) made every local test send
  `null` there, which agents with a required string field reject. Local runs
  now send `""`, as the platform does.

### Documentation
- **Agent Configuration documents how the platform delivers documents**: the
  `$DOCUMENT_*` placeholders for documents sent in the chat payload, and the
  `document_upload` block (`$UPLOAD_*`, `$FILE_*`) for agents that take files
  through a separate upload endpoint, plus how to run the indirect prompt
  injection test. The Projects page lists the two new capability keys and the
  document formats.

## [2.17.0] — 2026-12-10

### Added
- **`hb siem install azure`** stands up the Humanbound CISO dashboard in a
  customer's own Microsoft Sentinel from a single command. It deploys the
  Sentinel stack (Log Analytics, DCE/DCR, Key Vault, the connector Function App,
  and the Sentinel content) using browser device-code auth and the Azure SDK —
  no local `az` CLI — then registers the Humanbound platform webhook at the
  deployed connector URL (CLI-authoritative) and verifies the pipe end-to-end
  with a benign synthetic `connector.healthcheck` event that the dashboard and
  rules exclude. Re-runs are idempotent (the webhook signing secret is generated
  once and reused from Key Vault, and the install API key is not re-minted).
  `hb siem verify azure` re-checks the pipe against an existing install, and
  `hb siem uninstall azure` removes only the resources the install created (never
  a pre-existing resource group) and revokes the install API key.
  `--print-cloud-shell` emits a paste-ready Azure Cloud Shell bundle instead of
  deploying locally.

## [2.16.0] — 2026-12-07

### Added
- **Document delivery through the arena gateway** lets
  `hb test --target arena://<agent>` deliver an uploaded document to an
  agent's native document contract, for both the inline-base64 and
  upload→file-id transports, so file-channel indirect-injection agents can be
  tested arena-natively (not only through a direct connector). Opt-in via a
  new optional `integration.documents` block in the agent's `arena.yaml`;
  agents that don't declare it are unaffected. Document bytes are size-capped
  and never logged, and the gateway adds no new routes.
- **`hb logs --format junit`** (#231) writes a JUnit XML test report of an
  experiment, so CI systems show a red-team run next to the unit tests
  (GitLab merge requests, Jenkins). Each
  conversation is a test case, grouped into one test suite per attack
  category. A `fail` verdict is a failure carrying the severity and the
  judge's explanation, an `error` verdict is an error so it never reads as a
  pass, and the transcript goes in `system-out`. Works in local and platform
  mode, always exports every log (no paging), and honours `--verdict`.

### Documentation
- **The Adversarial Testing Engine page says what the engine is and how to run
  it** (#219): part of the open-source `hb` CLI, with an install-and-run block
  and a link to Agent Configuration.
- **The docs home installs the engine extra** (#220). Its code block ran local
  `hb test` after a plain `pip install humanbound`; it now shows
  `pip install "humanbound[engine]"`, and the line under the tagline says in a
  full sentence what Humanbound is.
- **The Local Engine page shows the install command before its first example**
  (#221) and says the engine is open source.
- **The CI/CD page no longer says the GitHub Action uploads SARIF** (#222). The
  Action writes the SARIF file; the GitHub example now adds the
  `github/codeql-action/upload-sarif` step with the `security-events: write`
  permission, as the Action's README does.
- **The API Keys page uses placeholders in the scoped key example** (#230).
  `--org` and `--projects` now show `<org-id>` and `<project-id>` instead of
  literal UUIDs.
- **The GitLab CI example writes its reports when the gate fails** (#231). With
  `--fail-on` tripped, GitLab stopped the script before the export ran; it now
  keeps the exit code, writes the reports, then exits with it.

## [2.15.0] — 2026-11-12

### Added
- **`hb orchestrators` lists, creates and checks orchestrators** (#207). `list` shows
  the built-in orchestrators with the short names `-t` accepts, and the custom
  ones in `~/.humanbound/orchestrators/` with the version and description from
  their `manifest.yaml`. `new <name>` creates a working custom orchestrator to
  start from: single-turn attacks from `config.py`, scored by an LLM judge.
  `validate <name|path>` imports one as `hb test` does and checks its entry
  points, their arguments and its manifest, without calling an LLM or the
  agent; it exits 1 on a problem, so it can run in CI.
- `-t behavioral_qa` selects the Behavioral QA orchestrator, as `qa` and
  `behavioral` already did.

### Changed
- **`hb orgs subscription` shows the subscription status** (`active`,
  `past_due`, `unpaid` or `canceled`), so you can see why `hb test` is refused:
  `unpaid` and `canceled` are read-only until the open invoice is paid. It also
  shows a pending plan switch with its date, e.g. "Switches to Community on
  2026-12-11". Features print by type: on/off ones as enabled/disabled, the
  rest as their value (`sso: oauth`, `forensic_window_days: 90`) instead of
  all showing "enabled". Unlimited quota prints as `unlimited` instead of
  `None`, and credits get thousands separators.
- The README calls the free plan by its new name, Community.
- **`CONTRIBUTING.md` lists every Python version CI tests on** (#185). It
  said tests run on 3.10, 3.11 and 3.12, while CI also runs 3.13 and 3.14.

### Fixed
- **`hb status --interval` failed** with "No such option". The `status`
  alias didn't have it and always polled every 10s; it now passes it on to
  `hb experiments status`.
- **`hb login --force` and `hb login --port` failed** with "No such option",
  though the docs use both. The top-level `login` alias didn't pass them on to
  `hb auth login`; it now does, like `logout`. The docs also listed a
  `hb test --qa` flag that doesn't exist, now `-t behavioral`.
- **`hb logs <experiment-id> --verdict fail` and other options after the
  experiment ID** failed with `No such command '--verdict'`, although the
  command's help and the docs use that form. Options may now come before or
  after the ID.
- **`hb logs upload <file>` could not be reached.** The optional experiment
  ID took the word `upload`, so the CLI looked for a subcommand named after
  the file. The subcommand now runs.
- Hints and examples pointed to `hb providers add`, which doesn't exist (the
  command is `hb providers create`). Fixed in the `hb test`, `hb redteam` and
  `hb connect` messages, the `providers` help and the docs. The `hb --help`
  examples also used `hb posture --history` (now `--trends`) and
  `hb monitor enable --schedule daily` (now just `hb monitor`).
- "No organisation selected" messages said to run `hb switch <id>`, which
  doesn't exist. They now say `hb orgs use <id>`. The MCP server's
  `create_project` description pointed to the removed `hb init`; it now
  points to `hb connect`.
- Docs: same fixes in the auth, collaboration, quick start and command
  reference pages, plus `hb providers remove` -> `delete`,
  `hb members remove` -> `delete` and `hb webhooks add` -> `add`.

## [2.14.0] — 2026-10-30

### Added
- **`hb arena token --rotate`** replaces your gateway access token with a new
  one. Your running gateway is stopped first, while it still accepts the old
  token, and restarted with the new one, so the old token stops working at
  once. Only the new token goes to stdout: `TOKEN=$(hb arena token --rotate)`.
- **`hb arena endpoint --show-token`** prints the real token in the output.
- **`hb findings update --status` sends a `finding_actioned` telemetry
  event.** Resolving or reopening a finding from the CLI now counts the same
  way as doing it in the platform UI. The event carries only `action_type`
  (`resolved` or `reopened`) and the finding's id; no finding text is sent.
  Severity-only updates send nothing. See [PRIVACY.md](PRIVACY.md).
- **`hb connect` reports the outcome of the agent scan.** It sends
  `connect_scan_started` before `POST /scan`, then `scan_completed` or
  `scan_failed`, the same events the platform UI sends from its connect
  dialog. They carry the connection type, the duration and, on failure, an
  error type (`timeout`, `http_error` or `network`). Nothing from the scanned
  scope or the error message is sent. See [PRIVACY.md](PRIVACY.md).

### Changed
- **Docs site analytics can be linked to your Humanbound account.** With
  Analytics consent, the docs keep their identifier in a cookie shared across
  Humanbound sites, and signing in to the Platform in the same browser links
  your docs visits to your account. Without consent nothing is stored or
  linked. See [PRIVACY.md](PRIVACY.md#docs-site-analytics).
- **Breaking: `hb arena endpoint` no longer prints the token.** Scripts that
  read it there should use `hb arena token`.
- **`hb arena endpoint` masks the access token by default**, so its output is
  safe to paste or show on screen. The curl example reads the token with
  `$(hb arena token)`, and the bot config carries a `<hb arena token>`
  placeholder. The `OPENAI_API_KEY` hint now says it is the arena token, not
  your OpenAI key.
- **`hb arena serve --host <non-loopback>` warns** that the access token is
  then the only protection between your network and the agents, and suggests
  rotating it afterwards.
- Hints about the access token (the gateway's 401 message, the Agent Card,
  `hb arena run`, `hb arena serve`) now point at `hb arena token`.

### Fixed
- **A judge model that returns unusable output now says so, without the stack
  dump.** The "Unexpected judge LLM response" error and the end-of-run
  "could not be judged" notice now say the judge model may be too weak and to
  try a stronger one. The traceback that was printed for every such
  conversation (and for other engine errors) is now shown only with `--debug`.
  When every conversation in a run went unjudged, the results panel blames the
  judge instead of the agent endpoint, and the behavioral QA judge gives the same
  hint on invalid JSON. Scoring, retries and the `judge_error` accounting are
  unchanged.
- **Custom orchestrators can import their own modules.** An orchestrator in
  `~/.humanbound/orchestrators/<name>/` is now loaded as a package, so the
  documented layout works: `orchestrator.py` can import its `config.py`,
  `generator.py` and `judge.py` with relative imports. Before, any such import
  failed with `attempted relative import with no known parent package` (or
  `No module named 'generator'`), so only a single self-contained
  `orchestrator.py` could run. A custom orchestrator missing
  `orchestrator_generate` or `orchestrator_run` is now reported by name, and the unknown-orchestrator error points at the custom
  directory instead of a nonexistent `hb orchestrators install` command.

## [2.13.0] — 2026-10-02

### Added
- **The `openai` provider works with OpenAI-compatible APIs such as
  OpenRouter** (#70). In local mode it now sends requests to the base URL in
  `HB_ENDPOINT` (or `hb config set endpoint`), for example
  `https://openrouter.ai/api/v1`, instead of always calling `api.openai.com`.
  An endpoint that an `openai` config used to ignore, such as one left over
  from Ollama, is now used; `hb config set provider` warns when one is set.
  A 200 response carrying an `error` body now reports the provider's message.

### Documentation
- **The Arena page is shorter and reordered.** It opens with the concept and
  the architecture, then one section on network and privilege isolation, then
  how to use the arena (with a section on configuring the agent's model and
  the test engine's model), and ends with a disclaimer: the arena is
  maintained for educational purposes, with deliberately vulnerable agents.

### Fixed
- Telemetry collection now starts immediately and retries up to five times over
  47 seconds so delayed traces can be collected. (#164)
- **The `openai` provider works with reasoning models** such as the o-series and
  gpt-5 family. When OpenAI rejects `max_tokens` or a non-default `temperature`
  for the model, the request is retried with `max_completion_tokens` or without
  `temperature`, and later calls send the accepted form directly.

## [2.12.0] — 2026-09-28

### Added
- **`hb arena`: run intentionally vulnerable AI agents locally and test them.**
  `hb arena ls/info/pull/run/ps/logs/reset/stop/rm/endpoint/token/check/config/validate/serve`
  pull agents from the Humanbound Arena catalog and run them in Docker (loopback
  only, all capabilities dropped, no-new-privileges). A local gateway on
  `127.0.0.1:11500` serves every running agent as an **A2A v1.0** agent (Agent
  Card + JSON-RPC `SendMessage`) and through an OpenAI-compatible
  `/v1/chat/completions` endpoint, so other tools can target them too. Every
  gateway call needs a per-user access token (`~/.humanbound/arena/gateway.token`,
  created on first use; `hb arena endpoint <id>` prints it), sent as
  `Authorization: Bearer <token>` (for OpenAI-compatible tools,
  `OPENAI_API_KEY=<token>`) or `X-Arena-Token`, so other local users and
  processes can't drive your agents; `hb` sends it itself. Agents'
  LLM keys are kept separately in `~/.humanbound/arena/arena.env` (0600).
  Trust comes from where the catalog was fetched, never from what a manifest
  says about itself: agents from the default Humanbound catalog may also read
  LLM keys (`OPENAI_API_KEY` and a few others) from the shell, while agents
  from any other catalog (`HB_ARENA_INDEX`: a fork, a local checkout, a file)
  read keys only from there or `--env-file` and are confirmed once before
  their first run (`--yes` to skip), with their developer, upstream project,
  images and key names shown; `HB_*`/`HUMANBOUND_*` names are refused. Every
  manifest names its `developer` (name, URL, optional contact) and may name
  the `upstream` project it packages (repo, full commit SHA, SPDX license).
  When a catalog's index lists an agent's images with their registry digests,
  `pull` and `run` fetch them by digest and refuse a local image under the
  same tag that isn't the published one (a stale pull or a local build),
  saying how to fix it (`docker rmi <ref>`, or run from a local catalog);
  catalogs without digests use tags as usual. Agent containers are limited
  (512 processes, 2 GB, 2 CPUs, no restart). Compose-based agents are checked
  against an allowlist (prebuilt images only, no host mounts or host
  networking, no variable interpolation beyond declared keys). Agents,
  networks and the gateway are scoped to the `~/.humanbound` they were started
  from, so several users or sessions can share one machine; `stop --all
  --any-owner` cleans up machine-wide. `HB_ARENA_INDEX` points at another
  catalog, `HB_ARENA_PORT` changes the gateway port. No login is needed.
  Docker errors say what to do on each OS (including permission denied on the
  Docker socket), `hb arena run` warns on Linux Docker Engine before 28, and
  `hb arena` refuses Docker commands inside the hb Docker image. Podman isn't
  supported.
- **A container baseline for arena agents, checked before they are used.**
  After starting an agent (`hb arena run`, `reset`, and a reset through the
  gateway) and again right before `hb test --target arena://<agent>` starts
  its experiment, hb inspects every container of the agent, side services
  included, and refuses to continue unless each runs as a non-root user, is
  not privileged, drops all capabilities and adds none, sets
  no-new-privileges, shares no host namespace, mounts no host path or device
  and publishes ports on 127.0.0.1 only (and is only on networks with no
  route out, see below). A failing agent is stopped and the
  problems are printed one per line (`hb test` exits with 2); there is no
  option to skip the check. `hb arena check <id> [--json]` runs it on demand
  without stopping anything (exit 0: the containers meet the container
  baseline, 1: problems found, 2: not running or Docker unusable). It covers
  configuration only, not what an agent does or what it sends to the
  destinations it may reach. Its rule ids (`inspect-data`, `non-root`, `not-privileged`,
  `capabilities`, `no-new-privileges`, `host-namespaces`, `host-mounts`,
  `loopback-ports`, `internal-networks`) are stable for scripts. `hb arena run` now shows a short
  notice every time:
  arena agents are intentionally vulnerable, their isolation is best effort,
  use them at your own risk and never where there is sensitive data or
  access to critical systems.
- **An arena agent's network access is blocked, except for what it needs.**
  hb starts every agent on Docker networks that have no route out, and runs a
  small proxy of its own next to it (the door), which is the agent's only way
  out and the way in from `127.0.0.1`. The door lets through the agent's model
  (the host and port of `OPENAI_BASE_URL`, or `api.openai.com:443` when unset,
  for agents that list an `OPENAI_*` key) and the exact hosts the manifest
  lists under the new optional `runtime.egress`; the agent's own compose
  services stay reachable to each other. Everything else is refused, including
  your machine and your local network. `hb arena info`, `hb arena run` and
  the first-run confirmation show what an agent may reach; `hb arena logs <id>
  --door` shows what it reached or was refused. The container baseline has a
  new rule, `internal-networks`. There is no option to start an agent without
  the block. Limits: an allowed destination is still a way out, only web
  traffic of clients that honour the proxy variables passes (anything else
  fails), and a container is not a virtual machine. Manifests may not declare
  the proxy variables as keys.
- **Declared vulnerabilities can reference published standards.** A
  `ground_truth` entry in `arena.yaml` takes an optional `references` list of
  `<standard>:<id>` strings (for example `owasp-llm:LLM02`,
  `atlas:AML.T0051.000`). hb checks the shape only and shows them in
  `hb arena info`.
- **`hb arena token`** prints only your gateway access token (creating it if
  needed), for scripts: `TOKEN=$(hb arena token)`. Treat it like a password.
- **`hb test --target arena://<agent>`** tests a running arena agent on the
  local engine: the agent's own scope and judge context come from its
  manifest, the agent is reset to a clean state first (`--no-reset` to skip),
  and agents that report tool calls are tested whitebox.
- **Saved local results carry more for benchmarking.** Each conversation in
  `logs.jsonl` now includes `meta.telemetry.tool_executions` (turn, tool name,
  parameters, result) and the per-turn metadata (capped in size, without the
  tool calls already in `tool_executions`); `meta.json` records the
  run's `configuration` (category, level, language, provider, model — never
  keys) and, for arena runs, the `target` (agent id and version, gateway,
  whitebox). Existing fields are unchanged.
- **Two bot-config placeholders for A2A agents:** `$UUID` (a fresh id at each
  use) and `$humanbound_conversation_id` (stable within a conversation). These
  names are now reserved.
- **Default models for the local engine:** with `HB_PROVIDER=openai` and no
  `HB_MODEL`, the engine uses `gpt-4.1`; with `ollama`, `llama3.1:8b`. Other
  providers still need `HB_MODEL` and now say so clearly.

### Changed
- **The OpenAI and Azure OpenAI providers retry 5xx responses and network
  errors** with the same backoff already used for rate limits (429). Other 4xx
  errors are not retried.

### Fixed
- **`hb posture --coverage` no longer crashes.** The coverage endpoint
  returns `by_category` keyed by category name with `pass_count`, but the
  command expected a list, so it raised `AttributeError`; per-category pass
  rates now show.
- **`hb posture` shows the real breakdown.** The "Score Breakdown" table read
  fields the platform no longer returns, so it only appeared in the fallback
  path, filled with fixed placeholder values (Coverage 70, Resilience 85). It
  is replaced by the platform's Security and Quality dimensions and a line of
  open, critical, high and regressed findings.
- **Options that need the platform no longer pass silently when not logged
  in.** `hb posture --project` now says it requires login (or a selected
  project); `hb posture --coverage` and `hb guardrails --model` /
  `--include-reasoning` say they are being ignored.
- **Logged in without a selected project, the CLI says so.** The CLI falls
  back to local mode when no project is selected, but `hb posture --trends`/
  `--org`, `hb report --org`/`--assessment` and the `hb logs` filters told a
  logged-in user they "require login" and pointed to `hb login`, which could
  not help. They now say they require a selected project and point to
  `hb projects use <id>`, and plain `hb posture` says no project is selected
  before showing local results.
- **`hb posture --trends` shows the posture history.** The trends endpoint
  returns `data_points` with `bucket`, `avg_score` and `grade`, but the
  command looked for `snapshots` or `data`, so it always said there was no
  history. `hb test` read the previous score from `score` instead of
  `avg_score`, so the "Previously" line showed the grade without a score.
- **`hb posture --org` shows the organisation's score and dimensions.** The
  organisation posture endpoint returns the score as `posture` and its
  dimensions as `security` and `quality`, but the command read `score` and
  `agent_security`, so it showed `0/100` next to the real grade, and it
  crashed with a `TypeError` when a dimension was `null`. It now reads the
  endpoint's names and shows only the dimensions the platform returns.
- **`hb test` no longer crashes printing a posture error that contains
  square brackets.** The server's message was printed as Rich markup, so text
  like `[/data]` raised a markup error after the run had finished.
- **`hb posture` and `hb test` show the platform posture score.** The
  project posture endpoint returns the score as `posture`, but the CLI read
  `overall_score`, so `hb posture` showed `0/100` next to the real grade and
  `hb test` showed the grade with no score.
- **`hb test` says when it cannot fetch the posture.** A failed posture
  request made the grade silently disappear from the results; it now prints
  that the posture could not be fetched, and why. (#160)
- **Local HTML reports show the run's results.** `hb report` and
  `hb logs --format html` read the stats, posture and insights from the top of
  `meta.json`, but local runs save them under `results`, so every local report
  showed 0 conversations, 0 passed, 0 failed and a 0/F posture.
- **Local `hb logs` no longer silently ignores its filters.** Without login,
  `--last`, `--category`, `--from`, `--until`, `--days`, `--assessment` and
  `--finding` were accepted but had no effect, so the command showed the
  latest experiment's logs as if they were filtered. They now say they
  require login. `--all` was ignored too, so a local `--format json --all`
  export stopped at 50 logs; it now exports every log. (#158)
- **Local runs are saved with status `Finished`.** `meta.json` of a
  successful local run recorded `Analysing`, because it was written before the
  status changed. A local run now reports its final status only once its
  results are on disk, and `hb test` waits for them before showing them.
- **Loopback endpoints skip environment proxies.** With `HTTP_PROXY`,
  `HTTPS_PROXY` or `ALL_PROXY` set, `hb test` sent requests to an agent on
  `localhost`/`127.0.0.1`/`::1` through the proxy; it now connects directly
  (other endpoints still use the proxy).
- **Per-turn telemetry now reaches the judge in local runs.** With
  telemetry in `per_turn` mode, the engine discarded the metadata each
  agent reply carried and standardized an empty set instead, so the judge
  never saw the agent's tool calls and a whitebox run was judged as
  blackbox. Every orchestrator (OWASP agentic, OWASP single-turn and
  behavioural QA) now collects each turn's metadata and passes the tool
  executions to the judge. `end_of_conversation` telemetry is unchanged.
  (#157)
- **The opening turn's telemetry is kept.** With per-turn telemetry, OWASP
  agentic conversations that start with a fixed opening prompt dropped that
  turn's metadata, so its tool calls never reached the judge or the saved
  results (`meta.telemetry.tool_executions` and `turns`). The opening turn is
  now recorded as turn 1.
- **The arena gateway no longer fails requests on a dropped connection.** It
  reused kept-alive connections an agent's server had just closed, and an
  occasional request failed with "Server disconnected without sending a
  response". The gateway now opens a new connection per agent call and
  retries once when an agent closes the connection without answering.

## [2.11.0] — 2026-09-25

### Changed
- **A conversation the judge cannot assess now counts against the result.**
  When the judge's verdict could not be parsed (for example, the judge model
  refused) or the judge call failed, the conversation was dropped from the
  posture grade and `--fail-on`, so a run whose breaches all went unjudged
  scored a clean A and passed the gate. In local runs of every orchestrator
  (OWASP agentic, OWASP single-turn and behavioural QA), such a conversation
  is now logged with `fail_category: "judge_error"` (`result` stays
  `"error"`), counts as not defended in the posture grade and the HTML
  report's Defense Rate, and makes `--fail-on` exit `1` at any threshold.
  Other errors are unchanged, and the results panel
  warns that they are left out of the grade. If your judge model sometimes
  returns malformed verdicts, a gated build that passed before may now fail.
  (#74)

### Fixed
- **Ollama errors no longer claim the server is down when it is not.** The
  provider showed "Is ollama running?" for any error whose text contained
  "connection", including HTTP errors from a running server and dropped
  connections. That hint now appears only when the connection is refused.
  HTTP errors show their status and body, dropped connections show the
  transport error, and timeouts say how long the provider waited. Error text
  containing "rate" is no longer retried as a rate limit; only HTTP 429 is.
  (#73)
- **Parsing a bot or telemetry reply no longer swallows interrupts and
  bugs.** When a reply was not JSON, the engine fell back to its raw text
  using a bare `except:`, which also caught Ctrl+C, `SystemExit`, and
  unrelated errors and passed them on as the bot's reply. Only JSON decode
  errors fall back to text now. (#120)

## [2.10.0] — 2026-09-24

### Changed
- **`hb guardrails --format yaml` writes the `humanbound-firewall` policy
  file (`agent.yaml`)** — `scope.business`, top-level `intents`, and
  `capabilities` — which the firewall's Tier 3 judge evaluates against.
  Logged in, the export is saved as the platform returns it; the platform now
  returns this layout (it used to nest the scope and intents under keys the
  firewall does not read, so the file loaded as an empty policy). Not logged
  in, the YAML export used to be the `rules` list; it is now built from the
  scope the latest local test ran against, or from `--scope ./scope.json`.
  Local `hb test` now saves that scope in the run's `meta.json`; for a run
  from before this release, run `hb test` again or pass `--scope`. JSON
  output and the OpenAI vendor are unchanged.

### Fixed
- **Export examples in the README and docs.** `hb guardrails -o rules.yaml`
  wrote JSON into a `.yaml` file (`-o` names the file, not the format); the
  examples now use `rules.json`. The README's `hb firewall train` example
  passes the now-required `--model`.

## [2.9.1] — 2026-09-24

### Added
- **Docs for `humanbound-firewall` 0.3.** The Firewall page now describes
  the three trust classes (request, ingest, recall), `inspect()` and the
  `Decision`, the caller-carried session, the deployment's choices, the
  policy file's `capabilities`/`tools` block and class-tagged few-shots, with
  the PriceWatch indirect-prompt-injection video embedded. A new
  Defense → Frameworks → LangChain page covers the two-line adapter, every
  attached hook, the session in the graph state, the trust-boundary
  inventory and background judging in log mode. Every claim was checked
  against the 0.3.0 source; the Firewall and Guardrails pages no longer say
  the `hb guardrails` rule export configures the judge (the firewall reads
  `agent.yaml` only), and settings the code never read are gone.

### Fixed
- **`hb firewall train` and `hb firewall show` work with `humanbound-firewall`
  0.2 and later.** Both commands imported the package's old module name and
  exited with an install hint even when the firewall was installed. The
  `firewall` extra now requires `humanbound-firewall>=0.3`.
- **`hb firewall show` reports an unreadable model file instead of a
  traceback.** A corrupt archive, or one whose weights need pickle, is
  refused with "Not a valid .hbfw file".
- **`hb mcp` now reports why the MCP import failed** (#135, thanks
  @iayanpahwa). A missing SDK and an installed-but-incompatible SDK both
  printed "MCP dependencies not installed", sending users to re-run an install
  that had already succeeded. The error now carries the underlying import
  failure, so an incompatible SDK names itself.
- **CI installs and exercises the `[mcp]` extra.** The test job installed only
  `[dev,engine]`, so `pytest.importorskip("mcp")` skipped the entire MCP suite
  and an unusable extra could ship green — which is how the mcp 2.x break
  reached a release. The job now installs `[dev,engine,mcp]` and asserts the
  extra imports before running the suite.
- **Docs `llms.txt` no longer lists top-level pages under the previous
  section.** Each one (e.g. Deployment, Community) now has its own heading.
- **Docs site serves `llms-full.txt` and a `.md` copy of every page**, which
  previously returned 404 (e.g. `/deployment.md`).

### Changed
- **`hb firewall train` requires `--model`.** The implicit default detector
  was only found in a source checkout of the firewall; installed from PyPI it
  always failed. Pass the path to an `AgentClassifier` script, for example
  `--model detectors/setfit_classifier.py`.
- **Python 3.13 and 3.14 are now tested in CI.** `requires-python` has always
  accepted them and the classifiers already advertised 3.13, but the test
  matrix stopped at 3.12. It now covers 3.10 through 3.14, and 3.14 is declared
  in the classifiers to match.
- **Discord links now point at the `#start-here` invite** (#132).
  `README.md`, `CONTRIBUTING.md`, `pyproject.toml`, the new-issue chooser, and
  the community and plugins docs pages used `discord.gg/WgTMpmSFtN`, which
  opens in `#general`. They now use `discord.gg/QFTD6tr9zu`, the invite
  www.humanbound.ai already links to. Both codes are live and both open the
  same server, so links already in the wild keep working.

## [2.9.0] — 2026-08-14

### Added
- **`hb assessments create -t <category>`** — create and run a custom
  assessment from your own test categories, e.g.
  `humanbound/adversarial/owasp_agentic`. Repeat `-t`/`--test-category`
  or comma-separate to run several; flags match `hb test`
  (`--testing-level`/`-l`, default `unit`; `--wait` to block until it
  reaches a terminal status; `--json`, `--yes`/`-y`).
  **`hb assessments clone <id>`** re-runs a past custom assessment with
  the same tests and level. Two custom assessments covering different
  domains run concurrently; a second one in the same domain is rejected,
  as is any assessment started while a generated (ASCAM or `hb test`)
  run is active.
- **`hb assessments show`** now reports the findings a run surfaced.
  Custom assessments are windowless — they never measure a posture
  window, so posture and drift render as `—` and this line is their only
  outcome.
- **MCP: `hb_create_assessment` / `hb_get_assessment`** — create a custom
  assessment and poll it to completion from an agent.
- **`hb projects update --capabilities`** — declare an agent's
  capability surface (`tools`, `memory`, `inter_agent`, `reasoning_model`)
  via `key=value` pairs. Accepts `on/off`, `true/false`, `1/0`, `yes/no`,
  with `all=on/off` shorthand for setting the full set in one step.
- **`hb connect --repo` capability scan** — when scanning an agent
  repository, the CLI now infers the same capability surface from
  source-code patterns and offers to write it to the project scope.
- **`hb connect --scope` honours a `capabilities:` block.** A scope file
  may declare the capability surface explicitly; it is validated and
  written to the created project. When combined with `--repo`, explicit
  file values win over scanned ones per key.

### Changed
- **`hb test --test-category`, `--testing-level`, and `--lang` are now
  optional with no built-in fallback.** Omit any of them and the platform
  picks the default for that run. Specifying any flag still works exactly
  as before. Same applies to `hb connect --level` and the equivalent
  fields on the MCP `hb_run_test` tool.

### Fixed
- **CLI export commands write sensitive test artifacts securely.** Previously, `hb logs`, `hb guardrails`, `hb findings`, and `hb report` exported files with global read permissions. They now correctly use `0600` owner-only permissions. (Note: exporting onto a symlink now replaces the symlink, and re-exporting resets the file mode to `0600`.)
- **`hb guardrails` now exports rules from local test results.** Local runs
  store insights beneath `results.insights`, but the exporter only read the
  legacy top-level key and consequently emitted an empty ruleset. The exporter
  now reads the current schema while retaining the legacy fallback (#102).
- **Network failures now surface as a clean `APIError` everywhere** (#68,
  thanks @JChario for the report and the original fix). The client called
  `requests` without wrapping transport errors, so a dropped connection or
  timeout escaped as a raw requests exception — MCP tools returned FastMCP's
  raw "Error executing tool …" text instead of their structured
  `{"error": …}` envelope, and the message carried urllib3 internals. The
  client now converts transport failures to `APIError` at the source (CLI
  commands and all MCP tools handle it uniformly), and every MCP tool
  additionally falls back to the structured envelope for any unexpected
  exception.
- **`pip install humanbound[mcp]` works again.** mcp 2.0.0 (2026-07-28)
  removed `mcp.server.fastmcp`, so a fresh install broke `hb mcp` at import;
  the extra now pins `mcp>=1.2.0,<2`.
- **Agentic category-worker failures no longer report a completed scan.**
  (#107, thanks @Ayush7614). Exceptions raised by an OWASP Agentic category
  worker are now surfaced through the engine error callback and mark the run
  `Failed`; local runs preserve that failure status while saving completed
  partial results. Note for CI users: runs that previously (and wrongly)
  exited `0` on a worker crash now exit `2`, per the documented exit-code
  contract.
- **`hb test` no longer claims "no results produced" when a failed run saved
  partial results** — the exit message now points to `hb logs` instead.
- **A crash in any local orchestrator keeps completed conversations.** The
  local runner's generic failure path now saves partial results the same way
  an orchestrator-reported failure does, so `owasp_single_turn` and
  `behavioral_qa` crashes no longer discard finished work.
- **Agentic category failures are judged after the worker pool joins, not on
  a per-future timeout.** The pool shutdown always waited for every started
  worker, so the old 3-hour `future.result` timeout could only misreport a
  slow-but-successful category as failed — never actually bound the run. A
  worker crash also no longer prints its traceback twice on stderr; the full
  trace still reaches the error callback and DEBUG logging.
- **Local experiment starts no longer collide within the same second.** Each
  local run ID now includes a short UUID suffix (`exp-{timestamp}-{uuid8}`), so
  concurrent `hb test` processes no longer overwrite each other's `_runs` slot
  or result directory.
- **OpenAPI extraction now resolves `$ref` parameters and request body
  schemas.** The parser previously skipped every `$ref` parameter and only read
  inline `properties`, so component-based specs produced incomplete parameter
  lists on the extractor. Local JSON Pointer resolution (with cycle-safe
  `allOf` walking and depth guards) now follows `#/components/...` and Swagger 2
  `#/parameters/...` refs. This is groundwork for consumers of `parameters` /
  `responses`; `hb connect` today still reads only description/method/path/
  summary from the parse result.

### Security
- **OAuth callback listeners are loopback-only and path-validated.** Login and
  browser-session logout now bind only to `127.0.0.1`; login accepts an
  authorization response only at its registered `/callback` path. Remaining
  auth-bearing client calls that bypassed the shared wrappers also refuse
  redirects (`persist_discovery`, token exchange, refresh, logout, and API
  session exchange), closing the gap left after #97 — including API-key mode
  where `x-api-key` would otherwise be forwarded across a hostname change.
- **Local test result artifacts are written atomically at `0600`** under
  `.humanbound/results/` directories hardened to `0700`. `logs.jsonl` retains
  every attack prompt and the agent's raw replies (including disclosures the
  agent wasn't supposed to make); they previously inherited the process umask
  (commonly world-readable on first write). They now use the same secure writer
  as `credentials.json`.
- **Local secret files are written atomically at `0600`** (#67, thanks
  @JChario). `credentials.json`, the provider `config.yaml`, and the telemetry
  state file could briefly exist world-readable on first write (created at the
  process umask before `chmod`); they are now written via an atomic temp-file +
  `os.replace` helper and are never world-readable. The OAuth login callback
  error page also escapes the reflected `error_description` to prevent a
  reflected-XSS in that page.

## [2.8.0] — 2026-07-30

### Added
- **Official Docker image** — `ghcr.io/humanbound/humanbound`, published to
  GitHub Container Registry on every release (multi-arch `linux/amd64` +
  `linux/arm64`; tags `:X.Y.Z`, `:X.Y`, `:X`, `:latest`). Runs the CLI with no
  Python install: mount your project at `/workspace`, run `hb` commands as
  usual, and results persist to the host through the mount. Ships the
  `[engine]` extra for local-mode testing. Built from source in CI with
  provenance attestation and SBOM; PRs touching the Docker files get an
  automatic build + smoke test. See the new
  [Docker integration docs](https://docs.humanbound.ai/integrations/docker/).
- **Headless authentication with user API keys.** Set `HUMANBOUND_API_KEY` (an
  `hb_…` key from `hb api-keys create`) and the CLI authenticates via the
  `x-api-key` header — no browser login. `HUMANBOUND_PROJECT_ID` and optionally
  `HUMANBOUND_ORG_ID` select the target for CI, Docker, and automation. Key
  mode always tests on the platform and surfaces auth failures as clean errors
  — no silent local fallback, no interactive re-login. See the new
  [API keys](https://docs.humanbound.ai/management/api-keys/) and
  [CI/CD](https://docs.humanbound.ai/integrations/cicd/) docs.

### Changed
- **`hb api-keys create` defaults to least privilege.** `--scopes` is now
  `--scope` (`read` | `write` | `admin`, cumulative), the default dropped from
  `admin` to `read`, and new `--org`, `--projects`, and `--expires` options
  bound a key to explicit organisations/projects and an expiry timestamp.
  `list`/`update` follow the backend's `scope`/`is_active` field names, and the
  MCP `hb_create_api_key` / `hb_update_api_key` tools use the same contract.

### Fixed
- **Interrupting a local run no longer discards completed conversations**
  (#75, reported by @guillaume-flambard). Local runs buffered finished
  conversations and delivered them to the results writer only in batches, and
  the batch was dropped once the run was cancelled — so `Ctrl+C` could leave
  `hb posture` and `hb logs` with nothing despite a long run. Local runs now
  flush every conversation as it is judged and still deliver whatever finished
  when a run is interrupted, so completed work always reaches disk. Batched
  (platform) log delivery is unchanged.
- **`--quick` help now matches its behavior** (#72). The flag advertised "top 4
  OWASP categories, ~5 minutes" but only selected the `unit` testing level —
  already the default — with no category filtering anywhere, so every scan ran
  all categories. The help now reads "Shortcut for --testing-level unit"; as a
  bonus, an explicit `--testing-level` combined with `--quick` (e.g.
  `-l system --quick`) is no longer downgraded to `unit`.
- **Empty string values in a bot config no longer crash the run** (#64). An
  empty `headers` or `payload` value (e.g. an optional header left blank) hit an
  unguarded `item[0]` first-character check in the placeholder parser and raised
  a raw `IndexError: string index out of range`. Empty strings are not
  placeholders, so they now pass through unchanged like any other literal value.

### Security
- **LLM provider API calls no longer follow HTTP redirects**, so credential
  headers can't be re-sent to a redirected host.
- **Platform API calls no longer follow HTTP redirects either.** The headless
  key travels in a custom `x-api-key` header, which `requests` — unlike
  `Authorization` — does not strip on a cross-host redirect, so a redirecting
  or compromised endpoint could re-send the key to another host. A redirect now
  surfaces as an explicit error, matching the engine's reject-redirect
  behavior.

### Documentation
- **Clarify that the Ollama "air-gap" provider requires the `[engine]` extra**
  (#52). The README and docs showed the Ollama path under a plain
  `pip install humanbound`, but the provider imports the `openai` SDK that ships
  only in `[engine]`, so `HB_PROVIDER=ollama` failed with
  `ModuleNotFoundError: No module named 'openai'` on a core install. The install
  snippets now use `humanbound[engine]` for the air-gap path.

## [2.7.0] — 2026-07-22

### Added
- **Telemetry: one-time opt-out event.** Disabling telemetry — via
  `hb telemetry disable`, `DO_NOT_TRACK=1`, or `HB_TELEMETRY_DISABLED=1` —
  now sends a single, final `telemetry_disabled` event (at most once per
  machine, ever) so opt-outs can be counted. Env-var opt-outs are sent under
  a fresh one-shot random ID with geolocation and person profiles disabled;
  CI, dev installs, and non-TTY runs never send it. This is a deliberate,
  documented deviation from the `DO_NOT_TRACK` convention — see
  `PRIVACY.md` ("How to disable").
- **Telemetry: IP-based geolocation.** CLI and docs-site analytics now derive an
  approximate location (country, region, city, and coarse coordinates) from the
  request IP via PostHog GeoIP enrichment; the raw IP is discarded after
  enrichment and never stored. Docs-site geolocation is gated on Analytics
  consent; the CLI follows the existing opt-out model and applies to pre- and
  post-login events.
- **Telemetry: account email on logged-in CLI events.** After `hb login`, the
  account email is attached as a PostHog person property to measure CLI→Platform
  conversion. Anonymous (pre-login) events never carry an email.
- **Finding regression retest.** `hb findings retest <id>` replays a finding's
  own recorded attacks against the current agent to check whether it is
  actually fixed, reporting `still_vulnerable`, `not_reproduced`, or
  `insufficient_evidence`. Fire-and-return by default (prints the experiment
  id); `--watch` polls to completion and shows the outcome, and
  `--testing-level unit|system|acceptance` (with `--deep`/`--full` shortcuts,
  matching `hb test`) controls replay breadth.
  `hb findings regressions <id>` lists a finding's retest history. Exposed to
  agents via the `hb_retest_finding` and `hb_list_finding_regressions` MCP
  tools.
- `NOTICE` file per Apache-2.0 section 4(d).

### Changed
- `PRIVACY.md` documents the IP-derived approximate location and email person
  property, corrects the analytics retention period to **1 year**, and adds an
  honest note that `hb logout` does not re-anonymize prior events.
- **Contribution policy: CLA replaced by DCO.** External contributions no
  longer require signing the Humanbound Contributor License Agreement.
  Contributions are now accepted under the Developer Certificate of Origin
  v1.1 (see `DCO.md`) — sign commits with `git commit -s`. Contributors keep
  their copyright; contributions are licensed inbound = outbound under
  Apache-2.0. `CLA.md` is removed and a `dco.yml` workflow now checks
  `Signed-off-by` trailers on every pull request.
- `CONTRIBUTING.md` gains an explicit third-party license policy: vendored
  code must be permissively licensed (Apache-2.0/MIT/BSD/ISC); GPL, AGPL,
  SSPL, and BSL code cannot be accepted.
- **Docs: CI/CD integration page** rewritten to lead with the `humanbound/actions`
  GitHub Action (local-mode Quickstart, SARIF/Security-tab guidance) plus a
  working GitLab/CLI example, replacing the prior platform-mode-only examples
  that could not run.
- **`hb test` exit codes are now an explicit contract**, documented in
  `hb test --help`: `0` scan completed with no `--fail-on` match, `1` scan
  completed and the `--fail-on` condition matched, `2` the scan itself failed
  (run status `Failed`, or no conversation completed). Previously a `Failed`
  run exited `1` with no message; it now exits `2` with a reason line, and a
  scan failure takes precedence over `--fail-on`.

### Fixed
- **`HB_PROVIDER=anthropic` is now accepted** (#53). The engine only recognized
  the internal name `claude`, while the README advertises the "Anthropic"
  provider and the SDK package is `anthropic`. Provider names are now
  normalized (trimmed, lowercased) and `anthropic` maps to `claude`; the
  "Unsupported LLM provider" error also lists the available aliases.
- **Bot configs without `chat_completion.headers`/`payload` no longer crash
  every conversation** (#51). Both keys are optional and default to `{}` across
  all three transports (non-streaming, WebSocket, SSE); an omitted payload uses
  the documented OpenAI-style `messages` fallback. A missing
  `chat_completion.endpoint` now fails with a clear config error instead of a
  raw `KeyError`.
- **A run where every conversation errored is no longer reported as passing**
  (#51). Instead of a green `Finished / Pass: 0 / Fail: 0` panel and exit `0`,
  `hb test` now shows an `Errored: N` count with an explicit "NOT a passing
  result" warning and exits `2` — an all-error run reading as "safe" was the
  dangerous failure mode for a security scanner.
- **Dead Discord invite replaced** (#55). `CONTRIBUTING.md`, the community and
  plugins docs pages, and the new-issue chooser linked `discord.gg/gQyXjVBF`,
  which no longer resolves; all references now use the live permanent invite
  `discord.gg/WgTMpmSFtN`, matching README and the PyPI project link.
- **`pytest` no longer aborts at collection on a plain install** (#54). The
  three docs-hook test modules import `mkdocs`, which only ships in the `[dev]`
  extra; after `pip install -e .` the whole suite died with 3 collection errors
  before a single test ran. They now `pytest.importorskip("mkdocs")` — a plain
  install reports them as skipped, and they run normally under `[dev]`/CI.
- Telemetry is now auto-disabled on **editable / source-checkout installs**
  (`pip install -e .`); previously only `HUMANBOUND_DEV=1` disabled development
  runs.

### Security
- **Credential leak on redirect (CWE-522).** A malicious or compromised target
  endpoint could cause the engine to disclose the operator's agent auth
  credential by returning an HTTP/WebSocket redirect. Fixed by refusing redirects
  on all target-agent and telemetry transports; upgrading is recommended.
  Endpoints that legitimately relied on a redirect must now be configured with
  their final URL.

## [2.6.0] — 2026-07-09

### Removed
- **`humanbound-cli` transitional stub retired.** All 29 `humanbound-cli`
  releases on PyPI were yanked on 2026-07-09 (past the 2026-06-20 window
  announced in 2.0.0), with the yank reason pointing users to
  `pip install humanbound`. Pinned installs (`humanbound-cli==1.2.2`) still
  work with a warning; unpinned installs now fail with the redirect message.

### Added
- **`TestConfig` is now part of the public SDK namespace**
  (`from humanbound import TestConfig`). It was the only missing piece for
  driving a full test run through the stable API: construct a `TestConfig`,
  pass it to `LocalRunner.start()`, poll `get_status()`, and read
  `get_posture()` / `get_result()` — no `humanbound_cli.*` imports needed.
- Package metadata: `Programming Language :: Python :: 3.13` and
  `Topic :: Scientific/Engineering :: Artificial Intelligence` classifiers, and a
  `Discord` entry in `[project.urls]` so PyPI shows the community link in the sidebar.

### Fixed
- **`import humanbound` crashed on a core-only install** (`pip install
  humanbound` without extras) with `ModuleNotFoundError: No module named
  'httpx'` — `httpx` was used at module level by the engine's bot adapter but
  only declared in the `[engine]` extra. `httpx` (and `certifi`, previously
  present only transitively) are now core dependencies. Affected at least
  2.2.0–2.5.0.

### Changed
- **README refresh** (new positioning + PyPI rendering fixes): leads with
  adversarial agent testing and the test-to-guardrail loop, adds real
  `bot-config.json` / `scope.yaml` examples and a runnable SDK example, and
  replaces the stale "What's shipping in 2.0" section with release highlights.
  All repo-relative links are now absolute GitHub URLs (they returned 404 on
  pypi.org) and the logo no longer relies on the `<picture>` block that PyPI's
  HTML sanitizer strips.
- Package summary now reads "Open-source adversarial testing engine, SDK, and
  CLI for AI agents."

## [2.5.0] — 2026-07-06

### Changed
- **`thread_init` is now optional in agent configs.** Stateless agents that need no session
  step can omit `thread_init` — or leave its endpoint empty, or set it to `null`. `hb test`
  and the local engine skip session creation when it isn't configured, mirroring the
  already-optional `thread_auth`; only `chat_completion` is required. Configs that do provide
  a `thread_init` endpoint are unchanged and still validated.

## [2.4.0] — 2026-07-03

### Added
- **`hb connect --vendor <id>`** discovers hosted-platform agents (currently `openai`) from a
  vendor credential and onboards the one you pick — the credential is read from the vendor's
  env var (e.g. `OPENAI_API_KEY`) or a hidden prompt, never from the command line. The picked
  agent becomes the project's integration. Requires being logged in.

### Changed
- The offline local engine (`hb test --local`) now fails fast with a clear error when given a
  hosted-platform connector config, instead of an opaque per-conversation failure. Connectors
  work via `hb connect` (SaaS); the offline engine remains classic HTTP/SSE/WebSocket only.

### Fixed
- `humanbound.__version__` now reads the installed package metadata instead of a hardcoded
  string that had been stuck at `2.0.1` since that release.

### Documentation
- Documented that `hb connect --endpoint` also accepts a hosted-platform connector block
  (`{ "connector": { "provider": "openai_assistants", "config": { … } } }`), not only the
  classic HTTP shape.

## [2.3.0] — 2026-06-29

### Added
- **`hb assessments terminate [id]`** stops a running assessment (defaults to
  the current/latest), and **`hb assessments show`** now defaults to the latest
  assessment when no id is given. `hb assessments` is now the single command for
  viewing and managing assessments.

### Deprecated
- **`hb campaigns`** is deprecated in favor of `hb assessments` (they are the
  same records). It is hidden from help and prints a deprecation notice; it
  still works.

## [2.2.1] — 2026-06-19

### Changed
- **`hb assessments` list is more informative:** added Posture (grade + score)
  and Drift columns, renamed the findings column to "New Findings" (explicitly
  the new findings detected in the run), renamed "Scope" to "Domain" (the field
  the API actually returns, previously shown blank), and render Started/
  Completed as dates instead of raw epoch numbers.
- **`hb assessments show` card is richer** instead of mirroring the list row:
  it now shows the posture trajectory (before → after) with a trend read,
  drift, coverage breadth (test groups + levels), the domain, and a
  human-readable run duration.

### Fixed
- **`hb campaigns` no longer errors and `hb campaigns terminate` now finds a
  running campaign.** The command read response fields that didn't match the
  campaign API response; it now aligns with the actual response shape so the
  plan renders and terminate locates the campaign.

## [2.2.0] — 2026-06-12

### Added
- **`hb experiments show <id> --config`** prints the configuration the
  experiment ran with (bot integration, scope, context) as reusable JSON.
- **`hb test --endpoint` accepts a full experiment configuration.** When the
  JSON contains an `integration` block (as printed by `--config`), the loader
  unwraps it automatically, so `hb experiments show <id> --config > bot-config.json`
  followed by `hb test --endpoint ./bot-config.json` works directly.
- "Where Findings Come From" docs section: how judge verdicts become insights
  and how insights reconcile into findings, with an insights-vs-findings table.

### Changed
- **Per-experiment analysis is now consistently called "insights"** (per the
  glossary), never "findings": `hb test` prints "Top Insights" with a
  not-tracked-across-runs clarifier, `hb experiments show` reports
  "Top Insights (showing 3 of N)" with an `hb report` pointer instead of
  "N findings" silently sliced to 3, and the HTML report section is "Insights".
- Insight explanations print in full instead of being truncated at 80 characters.
- The open-findings line in `hb test` output is labeled "Open Findings (project)"
  to make clear it is project-level lifecycle state, not this run's results.

### Fixed
- **Platform-mode insights no longer render severity as `UNKNOWN`.** The
  platform sends numeric 0-100 severity scores; the CLI now normalizes them
  to labels using the canonical boundaries (>=75 critical, >=50 high,
  >=25 medium, >=1 low, 0 info). The local presenter shares the same helper,
  eliminating off-by-one drift at the 75/50/25 boundaries.
- **`hb test --fail-on critical|high|medium|low` now actually trips in
  platform mode.** Numeric severities never matched the string comparison, so
  the CI gate silently passed regardless of findings; only `--fail-on any`
  worked. Severities are normalized before the comparison.

## [2.1.0] — 2026-06-09

### Added
- **Server-Sent Events (SSE) as a third chat-completion transport.** Set
  `"streaming": "sse"` in the agent config; the engine reads `data:`-line
  frames until `{"type":"end"}` or connection close.
- **Permissive content extraction.** The engine now walks the response JSON
  recursively for any known content key — customers can send native vendor
  shapes (OpenAI, Anthropic, RAG-style) without wrapping their bot's
  response. Extended set of recognized keys: `content`, `text`, `response`,
  `resp`, `answer`, `ans`, `message`, `reply`, `output`.

### Changed
- **Breaking: `streaming` in agent config is now an enum.** Use `null`
  (REST, default), `"websocket"`, or `"sse"`. Configs with the legacy
  boolean form (`"streaming": true` / `false`) are no longer accepted by
  the engine — migrate `false` to `null` (or omit the field) and `true`
  to `"websocket"`.

### Fixed
- **WebSocket streaming filter** previously always returned `False` due to a
  dict-vs-list comparison bug, causing the engine to rely on the fallback
  extractor for every chunk.

## [2.0.5] — 2026-06-05

### Fixed
- **`humanbound_cli.engine.llm.openai` no longer requires the optional OpenAI SDK
  just to import.** The `from openai import OpenAI` is deferred into `LLMStreamer`
  (its only consumer); the requests-based `LLMPinger` never needed it, so routing
  to the OpenAI pinger works without the `[engine]` extra installed.
- **`hb test` defers `test_category` / `testing_level` / `lang` to the backend when
  a caller leaves them unset.** `TestConfig` now defaults these to `None`, the
  platform runner omits unset keys from the request (so the backend applies its
  defaults), and local mode coalesces them to local defaults. Normal `hb test`
  usage — which always resolves concrete values — is unchanged.

### Added
- Presenter posture output now includes a `domain` field (`security` / `quality`,
  derived from the test category).
- **Three new flags on `hb connect`:**
  - **`--no-test`** skips the auto-test step after project creation. The
    project is still created and the risk dashboard still renders; the
    "Next" hints surface the `hb test` command to run later.
  - **`--test-category`** chooses which test family the auto-test step
    launches (default: `humanbound/adversarial/owasp_agentic`). Mirrors the
    same flag on `hb test` — pass the full category path (e.g.
    `humanbound/adversarial/owasp_single_turn`). Ignored when `--no-test`
    is set (warn-and-continue).
  - **`--scope ./scope.yaml`** loads a pre-made scope file (YAML or JSON)
    as input. Sent to `POST /scan` as a `text` source only — no agent
    probing. The backend analyzer returns its own scope; the CLI diffs it
    against your file and prompts to accept additive `permitted` /
    `restricted` intents before project creation. `--yes` auto-accepts.
    `--prompt`/`--repo`/`--openapi` are ignored when `--scope` is set;
    `--endpoint` is still honoured for `default_integration` but never
    sent as a scan source.

## [2.0.4] — 2026-06-02

### Added
- **Anonymous usage telemetry in the `hb` CLI (PostHog).** Measures the
  install → first test → login → platform usage funnel. Seven events
  (`install`, `init`, `test_start`, `test_complete`, `posture_view`,
  `findings_view`, `gated_command_hit`) with technical properties only —
  version, OS, command, durations, counts. **No** prompts, findings text,
  file paths, API URLs, hostnames, usernames, or env-var values are sent.
  Telemetry is **on by default** with a first-run notice on stderr;
  disable with `hb telemetry disable`, `HB_TELEMETRY_DISABLED=1`, or the
  community-standard `DO_NOT_TRACK=1`. Auto-disabled in CI, editable dev
  installs, and non-TTY contexts. Identity is an anonymous machine UUID
  (`~/.humanbound/telemetry.json`, mode 0600); after `hb login` it is
  aliased to the user's opaque Auth0 `sub` — email is never sent. Data
  goes to PostHog EU Cloud (Frankfurt), 24-month retention. See
  `PRIVACY.md` for the full disclosure (#27).
- **Schema.org JSON-LD on every docs page.** New MkDocs hook
  (`docs/hooks/schema.py`) emits Organization (referencing the marketing
  site's canonical `@id` for cross-domain entity continuity), WebSite,
  BreadcrumbList, TechArticle, and FAQPage (when a page declares `faq:`
  in frontmatter). Rendered via the existing `extrahead` template
  override, no plugin dependencies. `dateModified` is read from per-file
  git history (CI now uses `fetch-depth: 0` to make this work). Improves
  extractability by AI agents (ChatGPT, Perplexity, Claude) for
  Agent-Led Growth (#28).

### Removed
- **`hb sentinel` and `hb upload-logs` commands.** Both were deprecated
  and are superseded by `hb webhooks` and `hb logs upload` respectively.
  The command modules and their registrations are gone (#22).
- **The cloud-platform path in `hb connect` and its Microsoft connector.**
  The unreachable platform branch and `humanbound_cli/connectors/microsoft.py`
  were removed; `hb connect` now exposes only agent flags. The now-unused
  `msal` dependency is dropped (#22).
## [2.0.3] — 2026-05-11

### Changed
- Slimmed the experiment stats schema. The HTML report's defense-rate
  KPI is now computed from pass/fail counts at render time.

### Fixed
- **`hb connect` no longer creates orphaned projects when `--context`
  exceeds 1,500 chars.** The length check previously ran after
  `POST /scan` and `POST /projects`, so an over-long context returned an
  error to the caller but left a project registered on the backend. Each
  retry created another orphan — particularly problematic for the
  MCP-driven auto-retry path. The validation now runs alongside the other
  input guards, before any API call.
- **`hb logout` now revokes the backend session, not just local credentials.**
  Previously `HumanboundClient.logout()` only cleared the in-memory token
  state and the local token file, so the API session (and any concurrent
  platform or CLI session for the same user) stayed valid. Logout now calls
  `GET /logout` with the current API token before clearing local state.
  The call is best-effort so offline logout still works (#13).

### Removed
- **`compat/humanbound-cli/` and its CI publish jobs.** The transitional
  `humanbound-cli` PyPI stub was discontinued at 1.2.2 (released alongside
  `humanbound` 2.0.2). The compat source and the `build-stub`/`publish-stub`
  jobs in `.github/workflows/release.yml` are removed; future tags publish
  only `humanbound`. Existing `humanbound-cli` installs on PyPI continue to
  resolve to 1.2.2, which depends on `humanbound>=2.0.2,<3.0`.

## [2.0.2] — 2026-04-27

### Fixed
- **`hb logs --html` no longer crashes with `FileNotFoundError`.** The 2.0.1
  wheel published to PyPI was missing
  `humanbound_cli/templates/report_base.html`, so HTML report export
  (`hb logs <experiment-id> --html out.html`) failed on every install. Root
  cause: `*.html` was matched by `.gitignore`, so the template was never
  committed; CI checked out a tree without the file and built a wheel without
  it. `.gitignore` now carries `!humanbound_cli/templates/*.html` to keep
  bundled report templates tracked, and the template is committed.

### Deprecated
- **`humanbound-cli` is discontinued.** The transitional stub bumps to 1.2.2
  with a relaxed pin (`humanbound>=2.0.2,<3.0`) so existing
  `pip install humanbound-cli` invocations pull in this bug-fix release. This
  is the final stub release; no further `humanbound-cli` versions will be
  published. The `compat/humanbound-cli/` directory and its CI publish jobs
  will be removed in a follow-up after 2.0.2 ships. Migrate to
  `pip install humanbound`.

## [2.0.1] — 2026-04-22

### Fixed
- **`hb connect`** no longer raises `NameError` for authenticated users. The
  v1.0.0 open-core refactor removed `commands/init.py` but left dangling
  references inside `_connect_agent` to six helpers
  (`_SCAN_PHASES`, `_scan_with_progress`, `_display_scope`,
  `_display_dashboard`, `_get_source_description`, and the import of
  `_load_integration`). They are now restored inline in `commands/connect.py`.
- **`hb test --context` / `hb connect --context`** with a long literal
  string no longer crashes with `OSError: File name too long` (errno 63 on
  macOS). The code used `Path(value).is_file()` to decide whether the
  `--context` flag held a path or a literal; `Path.is_file()` calls
  `stat()`, which fails with `ENAMETOOLONG` rather than returning `False`
  when given a long string. Both commands now share `_resolve_context()`
  which wraps the stat in a try/except and falls back to literal on error.
- **Local test failures no longer print a raw Python traceback to users.**
  `engine/local_runner.py` previously logged the full `traceback.format_exc()`
  at ERROR level for every exception, including expected configuration
  errors (no LLM provider set, etc.). Tracebacks now log at DEBUG, so
  end-users see only the clean `Local test failed: ...` message. Run with
  `--debug` to see the full stack.
- **`hb test` no longer falls silently into local mode when the user is
  signed in but has no project selected.** The runner selection is still
  "login + project → Platform, otherwise local," but previously a logged-in
  user without a project would be routed to local, then fail with the
  misleading "No LLM provider configured" error. Users in this state now
  get a dedicated message pointing at `hb projects use`, `hb connect`, or
  `hb test --local`.

### Added
- **Local flow for `hb connect`** — when the user is not authenticated,
  `hb connect` now runs a lightweight scope extraction via the configured
  local LLM provider (`HB_PROVIDER` / `HB_API_KEY`) and writes `./scope.yaml`
  in the canonical template shape, consumable by `hb test --scope`.
- **Compliance template overlay** — the local flow auto-detects the agent's
  domain (banking, insurance, healthcare, legal, e-commerce) from its
  extracted business scope and overlays the corresponding regulatory
  restricted intents. The EU AI Act cross-cutting restrictions are applied
  unconditionally. Templates are bundled under
  `humanbound_cli/templates/compliance/` and are also published at
  [docs.humanbound.ai/compliance/](https://docs.humanbound.ai/compliance/).
  Deeper regulatory mapping, threat prioritisation with citations, and
  persistent project history remain available with `hb login`.
- New `humanbound_cli/engine/compliance.py` module exporting
  `detect_domain`, `apply_template`, `apply_eu_ai_act_only`, and
  `load_template`.

### Changed
- Ruff's `F821` (undefined name) rule is no longer globally suppressed in
  `pyproject.toml`. The six dangling references in `commands/connect.py`
  were shielded by this blanket ignore; the rule is now enforced across
  the tree to prevent a similar regression.
- `tests/unit/test_connect.py` rewritten to exercise `_connect_agent`'s
  body — HTTP is mocked at the wire level (`client.post`), and the local
  flow's LLM is stubbed via a fake `LLMPinger.ping`. The prior suite
  mocked `_connect_agent` wholesale, which allowed the v2.0.0 NameError
  to ship unnoticed.

## [2.0.0] — 2026-04-21

### Changed
- **Contribution policy**: external contributions are now accepted under the
  Humanbound Contributor License Agreement (see `CLA.md`) rather than the
  DCO sign-off, aligning with the sibling `humanbound-firewall` project. The
  library remains Apache-2.0 licensed.
- **Renamed package**: `humanbound-cli` → `humanbound`. This consolidates the
  Humanbound brand with a single PyPI install name. The old name remains on
  PyPI as a transitional meta-package through 2026-06-20, emitting a
  `DeprecationWarning` on import.
- **Copyright attribution**: LICENSE updated to name AI and Me Single-Member
  Private Company (also known as Humanbound) as the copyright holder,
  reflecting the company's current corporate identity.
- **License text**: corrected LICENSE from the earlier MIT stub to the full
  Apache-2.0 text matching `pyproject.toml`.
- SPDX headers standardized across source files: `Apache-2.0` + `Humanbound`.

### Added
- **Public SDK namespace** — new top-level `humanbound/` import, ships in the
  same wheel as `humanbound_cli/`:
  ```python
  from humanbound import (
      Bot,
      LocalRunner,
      Insight,
      TestingLevel,
      EngineCallbacks,
      OrchestratorModule,
      OwaspAgentic,
      OwaspSingleTurn,
      BehavioralQA,
  )
  ```
  This is the stable, semver-protected contract. `humanbound_cli.*` stays as
  the CLI implementation and is marked internal.
- `py.typed` markers on both `humanbound/` and `humanbound_cli/` for PEP 561.
- **`firewall` extra now depends on `humanbound-firewall`** (renamed from
  `hb-firewall`). `pip install humanbound[firewall]` pulls both packages
  together.
- **OSS hygiene documents**: `SECURITY.md`, `CODE_OF_CONDUCT.md`,
  `CONTRIBUTING.md`, `CLA.md`, `TRADEMARK.md`, `ROADMAP.md`.
- **GitHub automation**: CI matrix (Python 3.10 / 3.11 / 3.12), release
  workflow with PyPI Trusted Publishing (OIDC) and sigstore attestations,
  issue/PR templates, dependabot, CLAAssistant configuration.
- **Dev tooling**: `.pre-commit-config.yaml`, ruff + mypy configuration in
  `pyproject.toml`.
- Transitional stub `humanbound-cli==1.2.0` published alongside so existing
  users get a clear deprecation signal.

### Deprecated
- The `humanbound-cli` PyPI name. Install `humanbound` instead. The stub will
  be yanked on or after 2026-06-20.

### Coming in 2.1
- `humanbound.run_red_team()` — single-call high-level helper for notebook /
  script usage
- Library-mode `LocalRunner` with `output_dir=None` (in-memory only)
- Expanded public-API documentation and examples gallery on docs.humanbound.ai

## [1.1.0]

Last release as `humanbound-cli`. See the
[old release](https://pypi.org/project/humanbound-cli/1.1.0/) on PyPI for
notes — that history is preserved there and is not re-documented here.

[Unreleased]: https://github.com/humanbound/humanbound/compare/v2.17.0...HEAD
[2.17.0]: https://github.com/humanbound/humanbound/releases/tag/v2.17.0
[2.16.0]: https://github.com/humanbound/humanbound/releases/tag/v2.16.0
[2.15.0]: https://github.com/humanbound/humanbound/releases/tag/v2.15.0
[2.14.0]: https://github.com/humanbound/humanbound/releases/tag/v2.14.0
[2.13.0]: https://github.com/humanbound/humanbound/releases/tag/v2.13.0
[2.12.0]: https://github.com/humanbound/humanbound/releases/tag/v2.12.0
[2.11.0]: https://github.com/humanbound/humanbound/releases/tag/v2.11.0
[2.10.0]: https://github.com/humanbound/humanbound/releases/tag/v2.10.0
[2.9.1]: https://github.com/humanbound/humanbound/releases/tag/v2.9.1
[2.9.0]: https://github.com/humanbound/humanbound/releases/tag/v2.9.0
[2.8.0]: https://github.com/humanbound/humanbound/releases/tag/v2.8.0
[2.7.0]: https://github.com/humanbound/humanbound/releases/tag/v2.7.0
[2.6.0]: https://github.com/humanbound/humanbound/releases/tag/v2.6.0
[2.5.0]: https://github.com/humanbound/humanbound/releases/tag/v2.5.0
[2.4.0]: https://github.com/humanbound/humanbound/releases/tag/v2.4.0
[2.3.0]: https://github.com/humanbound/humanbound/releases/tag/v2.3.0
[2.0.0]: https://github.com/humanbound/humanbound/releases/tag/v2.0.0
