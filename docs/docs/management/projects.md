---
description: "Projects represent AI agents under test — each carries scope, capability declarations, configuration, and the history of every experiment that ran against it."
keywords:
  - projects
  - hb projects command
  - AI agent projects
  - project status
  - active project
  - project management
  - project report
---

# Projects

A Humanbound project represents one AI agent under test — its scope definition, endpoint configuration, and the full history of experiments, findings, and posture scores produced against it. The `hb projects` commands list and switch between projects, show project details and current status (running experiments, posture grade, monitoring state), update name or description, generate HTML reports, and delete a project along with all its associated experiments, logs, and findings.

## List Projects

```bash
hb projects list
```

## Set Active Project

```bash
hb projects use <id>
```

## Show Project Details

```bash
# Show current project
hb projects show

# Show specific project
hb projects show <id>

# Alternative: show active project
hb projects current
```

## Update Project

```bash
# Update current project
hb projects update --name "New Name"

# Update specific project
hb projects update <id> --description "Updated description"

# Set the agent's capability surface
hb projects update --capabilities tools=on,memory=off
hb projects update --capabilities all=off,tools=on,reasoning_model=on
hb projects update --capabilities document_ingestion=pdf,docx,code_exec=on
hb projects update --capabilities web_fetch=on
```

### `--capabilities` flag

Declares which agentic features the project uses, so the platform can target the
right test categories. Accepts comma-separated `key=value` pairs.

- **Keys:** `tools`, `memory`, `inter_agent`, `reasoning_model`, plus the shorthand
  `all` which sets those four in one step.
- **Declared-only keys:** `document_ingestion` (the agent reads documents; needed by
  the [indirect prompt injection test](../getting-started/agent-config.md#documents-platform)),
  `code_exec` (the agent can run code), and `web_fetch` (the agent fetches web pages;
  needed by the [web content injection test](../getting-started/agent-config.md#web-pages-platform)).
  Set them by name; `all` never sets them.
- **Document formats:** `document_ingestion` takes the formats the agent reads:
  `text`, `pdf`, `docx`, `xlsx`, `pptx` (`text` is Markdown or plain text), e.g.
  `document_ingestion=pdf,docx`. The formats after `document_ingestion=` belong to it
  until the next `key=value` pair. `on` declares every format, `off` none. In a scope
  file, `document_ingestion` takes a list (`[pdf, docx]`) or `true` / `false`.
- **Values:** `on` / `off`, `true` / `false`, `1` / `0`, `yes` / `no` (case-insensitive).
  Bare keys (e.g. `tools`) imply `on`.
- **Order matters:** pairs apply left-to-right, so `all=off,tools=on` resets the set
  and then enables `tools`.

Updating capabilities archives the project's existing datasets (so the test coverage
plan is regenerated). A confirm prompt is shown unless `--yes` / `-y` is passed.

## Delete Project

```bash
# Delete with confirmation
hb projects delete <id>

# Skip confirmation
hb projects delete <id> --force
```

## Project Status

Check if anything is running on the project — experiments, campaigns, monitoring state.

```bash
# One-shot status check
hb projects status

# Watch mode — polls every 3 minutes until idle
hb projects status -w
```

Shows: active/idle state, running experiments, posture grade, monitoring status, active campaign.

## Generate Project Report

```bash
# Generate HTML report (opens in browser by default)
hb projects report

# Save to file
hb projects report -o report.html

# Save without opening browser
hb projects report -o report.html --no-open
```

!!! warning "Warning"
    Deleting a project will also delete all associated experiments, logs, and findings. This action cannot be undone.
