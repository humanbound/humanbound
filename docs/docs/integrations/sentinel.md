---
description: "Stand up the Humanbound CISO dashboard in your own Microsoft Sentinel with one command — hb siem install azure deploys the stack, wires the webhook, and verifies the pipe."
keywords:
  - Microsoft Sentinel
  - Sentinel connector
  - CISO dashboard
  - Azure SIEM
  - hb siem install azure
  - Log Analytics
  - Azure portal dashboard
  - one-command install
---

# Microsoft Sentinel

`hb siem install azure` stands up the Humanbound **CISO dashboard** in your own
Microsoft Sentinel from a single terminal command. It deploys the Sentinel
stack, wires the Humanbound platform webhook to the deployed connector, and
verifies the pipe end-to-end — with no local `az` CLI and no copy-pasting of
secrets or URLs between Azure and Humanbound.

For routing events to any other SIEM (Splunk, Chronicle, a custom endpoint),
see [SIEM Integration](siem.md); this page is the turnkey path for Microsoft
Sentinel specifically.

## What it deploys

Into your subscription and resource group:

- A **Log Analytics** workspace and a custom `AISecurityEvents_CL` table
- A **Data Collection Endpoint** + **Rule** (DCE/DCR) for the Logs Ingestion API
- **Microsoft Sentinel** enabled on the workspace, plus the Sentinel content:
  the branded **CISO portal dashboard**, analytic rules, and hunting queries
- A **Key Vault** holding the webhook signing secret and the install API key
- The **connector Function App** (the webhook receiver that transforms events
  into the `AISecurityEvents_CL` schema)

## Prerequisites

- You are signed in to Humanbound (`hb login`) with an organisation selected.
- You hold **Contributor** and **User Access Administrator** — or **Owner** —
  on the target subscription (or resource group). The command preflights this
  and stops before creating anything if a role is missing.
- Azure sign-in happens in your browser via a device code; an existing
  `az login` session is reused automatically when present. **No local `az`
  install is required.**

## Install

```bash
hb siem install azure
```

The command authenticates, preflights your Azure permissions, deploys the
stack, registers the webhook at the deployed connector URL, and verifies the
pipe with a benign synthetic event. It logs each step and prints a final
status:

```text
→ Signing in to Azure
  ✓ Azure subscription 00000000-0000-0000-0000-000000000000
→ Preflighting RBAC on resource group 'humanbound-sentinel'
  ✓ RBAC OK (Contributor + User Access Administrator, or Owner)
→ Deploying the Sentinel stack (Log Analytics, Sentinel, DCE/DCR, Key Vault, connector)
    provisioning state: Running (45s elapsed)
  ✓ stack deployed (connector https://func-....azurewebsites.net/api/webhook)
→ Registering the platform webhook ...
  ✓ webhook registered
→ Verifying the connector pipe with a synthetic health-check event
  ✓ pipe verified

INSTALL SUCCEEDED
```

### Options

All prompts have a flag; pass `--yes` (`--non-interactive`) to accept the
defaults for CI.

| Flag | Default | Description |
|---|---|---|
| `--subscription <id>` | auto if only one | Target Azure subscription. Resolving is refused if ambiguous, so an unintended default never deploys silently. |
| `--resource-group <name>` | `humanbound-sentinel` | Created if absent; an existing group is left untouched. |
| `--location <region>` | `eastus` | Azure region. |
| `--workspace-name <name>` | `la-humanbound` | Log Analytics workspace name. |
| `--evidence-ingestion <tier>` | `critical-only` | Evidence replication tier: `summary`, `critical-only`, or `full`. |
| `--enable-hbscan` | off | Enable the hb-scan (shadow-AI) webhook source. |
| `--enable-retest-playbook` | off | Deploy the critical-incident retest playbook (Logic App). |
| `--yes` / `--non-interactive` | off | Accept defaults, no prompts (CI). |
| `--print-cloud-shell` | off | Print a paste-ready Azure Cloud Shell bundle instead of deploying locally. |

### Idempotent re-runs

Re-running `hb siem install azure` converges rather than duplicating: the
webhook signing secret is generated once and **reused from Key Vault** on every
subsequent run (the webhook API cannot rotate it), the install API key is not
re-minted, and the webhook is matched by URL and updated in place.

## Verify

Re-check the pipe against an existing install at any time:

```bash
hb siem verify azure
```

It sends one signed synthetic `connector.healthcheck` event through the
connector and polls the workspace for it. The event type is excluded from the
dashboard tiles and analytic rules, so the check never shows as a finding.

## Uninstall

```bash
hb siem uninstall azure
```

Removes **only** the resources this install created (a pre-existing resource
group is never deleted), removes the webhook, and revokes the install API key.

## Cloud Shell fallback

If you would rather not deploy from your machine, emit a paste-ready bundle for
[Azure Cloud Shell](https://shell.azure.com):

```bash
hb siem install azure --print-cloud-shell
```

This is text output only — it deploys the same vendored ARM template from Cloud
Shell. You then register the webhook with `hb webhooks add`.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Install succeeded and the pipe verified. |
| `2` | Deployed but **not verified** within the timeout (recoverable — re-run `hb siem verify azure`). The install is intact. |
| `1` | Error before completion (e.g. missing RBAC, sign-in failure). Nothing is left half-wired. |

!!! note "Where the assets come from"
    The deployable assets (compiled ARM template + the CISO portal dashboard)
    are vendored into the CLI from the
    [`humanbound-siem-integration`](https://github.com/humanbound/humanbound-siem-integration)
    repository, so installs are offline and pinned to the CLI version.
