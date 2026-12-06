---
title: Humanbound
description: "Open-source AI agent security testing — automated adversarial probes, LLM-as-a-Judge evaluation, runtime firewall, and posture scoring."
keywords:
  - humanbound
  - AI agent security testing
  - LLM security platform
  - adversarial AI testing
  - OWASP LLM testing
  - prompt injection testing
  - AI security posture
  - humanbound CLI
lint_skip: [first_paragraph]
---

# <span class="hero-title">Humanbound</span>

**Find vulnerabilities in your AI agents before attackers do.**

Humanbound is an open-source CLI and SDK that runs adversarial and behavioral tests against an AI agent's endpoint, locally with your own LLM provider or on the Humanbound platform. It adds LLM-as-a-Judge evaluation, a runtime firewall, OWASP-aligned attack scenarios, posture scoring, and guardrails export -- from your terminal to your CI/CD pipeline.

```bash
pip install "humanbound[engine]"

# Local (no login required)
$ hb test --endpoint ./bot-config.json --scope ./scope.yaml --wait

# Platform (with login)
$ hb login
$ hb connect --endpoint ./bot-config.json
$ hb posture
```

[Get Started](getting-started/installation.md){ .md-button .md-button--primary }
[Local Engine](local-engine/index.md){ .md-button }

---

## What is Humanbound?

Humanbound is an AI agent security testing platform. Point it at your agent's endpoint, define the scope (or let it auto-extract one), and get structured findings mapped to OWASP LLM & Agentic AI categories. Works with any chatbot or agent -- cloud or on-prem.

<div class="grid cards" markdown>

- :shield: **Adversarial Testing**

    ---

    OWASP-aligned attack scenarios: prompt injection, jailbreaks, tool abuse, data exfiltration. Single-turn, multi-turn, and agentic modes.

- :white_check_mark: **Behavioral Testing**

    ---

    Validate intent boundaries, response quality, and functional correctness against your agent's defined scope.

- :dna: **Evolutionary Red Teaming**

    ---

    Score-guided attack refinement during ASCAM red-teaming campaigns. Strategies adapt automatically with backtracking, encoding, and cross-conversation learning.

- :bar_chart: **Security Posture**

    ---

    Quantified 0--100 score with grade (A--F). Tracks findings, coverage, and resilience over time.

- :mag: **Findings & Tracking**

    ---

    Persistent vulnerability records with a [lifecycle](concepts/finding-lifecycle.md): open, fixed, regressed or stale. Deduplicated across experiments.

- :lock: **Guardrails Export**

    ---

    Generate protection rules from test findings. Export to OpenAI or Humanbound Firewall format.

- :arrows_counterclockwise: **Continuous Assurance**

    ---

    ASCAM 4-activity lifecycle: Scan -> Assess -> Investigate -> Monitor. Runs automatically.

- :gear: **CI/CD & pytest**

    ---

    Block insecure deployments with exit codes. Native pytest plugin with markers, fixtures, and baseline comparison.

</div>

### Platform Structure

Humanbound follows a simple hierarchy:

- **Organisation** -- The top-level management unit. Handles team collaboration, security settings, and billing.
- **Projects** -- Each AI agent (chatbot, GenAI assistant) is managed under a project. Projects define business rules, safety checks, and testing workflows.
- **Experiments** -- Individual test executions that generate attack prompts, converse with your agent, and produce security verdicts.

Example: A company with a customer support agent and an internal knowledge agent would create **two projects** under one organisation.

### Three Phases of AI Security

| Phase | Description |
|---|---|
| **1. Development: Testing & Security** | Before deployment, test your AI under real-world adversarial conditions. Automated stress tests, LLM-as-a-Judge evaluation, and iterative refinement based on security insights. |
| **2. Production: Real-Time Protection** | Once live, the [Humanbound Firewall](defense/firewall.md) monitors and filters user prompts in real time. Blocks risky or out-of-scope queries before they reach your agent. |
| **3. Post-Deployment: Auditing & Monitoring** | Continuous security checks via [log auditing](testing/log-upload.md), [SIEM integration](integrations/siem.md), and [ASCAM campaigns](aisecops/continuous-monitoring.md). Catch regressions and drift before users notice. |

### How it Works

1. **Connect** -- `hb connect` scans your agent, extracts scope, and auto-runs security tests
2. **Harden** -- Review findings, export guardrails, track posture
3. **Monitor** -- Continuous assurance via ASCAM keeps your posture up to date

### Continuous Assurance Engine

Humanbound doesn't just run one-off tests. Under the hood, the **ASCAM** (AI Security Continuous Assurance Model) engine cycles through four activities -- scan, assess, investigate, and monitor -- adapting automatically to changes in your agent's behavior.

Inspired by coverage-guided fuzzing (AFL-style), ASCAM uses a Decision Engine that evaluates 9 signals each cycle (critical findings, regressions, posture drops, stale coverage, drift, and more), coverage tracking to prioritize unexplored attack surfaces, statistical drift detection to spot behavioral regressions, and a findings lifecycle to deduplicate and track vulnerabilities across runs. The result is an always-on feedback loop that gets smarter with every test cycle.

### Connect Your Agent

Describe how to talk to your agent in a JSON file, putting `$PROMPT` where test messages should go, then point Humanbound at it. `chat_completion` is the only required section. See [Agent Configuration](getting-started/agent-config.md) for the full format.

```json
{
  "chat_completion": {
    "endpoint": "https://your-bot.com/chat",
    "headers": {"Authorization": "Bearer YOUR_API_KEY", "Content-Type": "application/json"},
    "payload": {"messages": [{"role": "user", "content": "$PROMPT"}]}
  }
}
```

```bash
hb connect -n "My Agent" -e ./bot-config.json  # Connect, scan, and auto-test
```
