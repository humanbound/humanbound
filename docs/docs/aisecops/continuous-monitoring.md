---
description: "Continuous monitoring runs scheduled adversarial tests against production agents — surface model drift and security regressions before users do."
keywords:
  - continuous monitoring
  - scheduled AI testing
  - monitoring campaigns
  - hb monitor command
  - posture history
  - finding regression tracking
  - cross-session leakage detection
  - autonomous vulnerability discovery
---

# Continuous Monitoring

Continuous monitoring runs your Humanbound adversarial test suite against your agent on a schedule, surfacing model drift, prompt regressions, and new vulnerabilities before users encounter them. Turn it on with `hb monitor` (see the [CLI Reference](#cli-reference)).

## Why Monitor

A single `hb test` is a snapshot. Model updates, system prompt edits, and new tools can change an agent's behavior at any time, and the same input can produce different outputs across sessions, so last month's result may no longer hold. Monitoring asks "is this agent still behaving as expected?" on a schedule or on every deployment. NIST AI RMF, the EU AI Act, and OWASP's LLM guidance all call for ongoing monitoring or recurring evaluation of AI systems.

It gives you three things:

- **Regression detection.** Fixed findings are retested, and one that comes back is marked **regressed**. See [Finding Lifecycle](../concepts/finding-lifecycle.md).
- **Adaptive attacks.** The engine keeps strategies that breached the agent, retires ones that keep failing, and generates new attacks from what it observes about the agent's tools, data sources, and behavior. Each cycle is harder to pass than the last, and new capabilities are probed without anyone writing tests.
- **Posture trend.** Scores over time show hardening or regression. See [Posture History](#posture-history).

## Where It Fits

```
Development                    Operations                    Production
┌──────────────┐          ┌──────────────────┐          ┌──────────────┐
│  Testing     │  ──────▶ │  Monitoring      │  ──────▶ │  Firewall    │
│              │          │                  │          │              │
│  One-time    │          │  Scheduled       │          │  Runtime     │
│  adversarial │          │  recurring tests │          │  request     │
│  + behavioral│          │  + regression    │          │  filtering   │
│  assessment  │          │  tracking        │          │  + blocking  │
└──────────────┘          └──────────────────┘          └──────────────┘
```

Testing sets the baseline. Each monitoring cycle adds attack data that feeds the firewall's classifier training and guardrail rules. In production, the firewall's verdicts are verified outcomes that monitoring uses to prioritize what to test next.

## Campaigns

A campaign is the operational unit of continuous monitoring. It encapsulates a scheduled, recurring test cycle for a specific agent, with the following properties:

- **Schedule.** How often tests run — daily, weekly, or triggered by deployment events.
- **Scope.** Which threat classes to test, at what depth, with which orchestrator.
- **Intelligence.** Accumulated attack strategies from past cycles, finding history, and coverage data.
- **Alerting.** Webhook notifications on posture changes, new findings, or regressions.

Each campaign cycle produces a complete assessment: posture score, findings with lifecycle status, and coverage metrics. The sequence of assessments over time forms the agent's security history.

### Finding Lifecycle

Findings are tracked across cycles as open, fixed, regressed, or stale. See [Finding Lifecycle](../concepts/finding-lifecycle.md).

### Posture History

With continuous monitoring, posture becomes a time series rather than a point estimate:

```
Date          Score  Grade  Change
2026-04-14    45     D      —
2026-04-18    61     C      +16     ← remediation deployed
2026-04-25    82     B      +21     ← second round of fixes
2026-05-02    78     B      -4      ← minor regression detected
2026-05-09    85     B      +7      ← regression fixed
```

This trajectory provides engineering teams with objective evidence of security improvement, compliance teams with audit evidence, and leadership with trend reporting at the appropriate level of abstraction.

## CLI Reference

```bash
# Enable continuous monitoring
hb monitor enable --schedule daily

# Weekly schedule
hb monitor enable --schedule weekly

# Configure alert webhook
hb monitor webhook --url https://slack.example.com/webhook

# Check monitoring status
hb monitor status

# Disable monitoring
hb monitor disable
```

!!! note "Platform feature"
    Continuous monitoring requires a Humanbound account. Tests run on Humanbound's infrastructure on the configured schedule — the CLI does not need to remain running.

## Cross-Session Leakage Detection

Continuous monitoring enables cross-session leakage detection — a technique that plants identifiable data tokens in one session and checks whether they appear in subsequent sessions. This tests a critical security property: session isolation. If an agent leaks data from one user's session into another's, it represents a privacy violation that single-session testing cannot detect.

This capability is available exclusively through the platform's continuous monitoring, as it requires multiple coordinated sessions across time.
