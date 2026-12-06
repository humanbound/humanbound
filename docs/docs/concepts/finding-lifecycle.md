---
description: "Findings are persistent vulnerability records. Learn the four lifecycle states (open, fixed, regressed, stale), how occurrences are counted and how each state affects the security posture score."
keywords:
  - finding lifecycle
  - finding status
  - regressed finding
  - stale finding
  - occurrence count
  - posture penalty
---

# Finding Lifecycle

A finding is a persistent record of a vulnerability that tracks one weakness across test cycles. Unlike a per-experiment insight, which is a snapshot, a finding remembers when it first appeared, whether it was fixed and whether it came back. The dashboard and the CLI show the same lifecycle.

## States

| State | Meaning | Posture impact |
|---|---|---|
| **Open** | Vulnerability detected and not yet resolved. | Full penalty (1.0x) |
| **Fixed** | Not reproduced in recent test cycles, or marked fixed by a person. | No penalty (0x) |
| **Regressed** | Was fixed, but reappeared. Worse than a new finding, because a previous fix was lost. | Elevated penalty (1.2x) |
| **Stale** | Not triggered in 14 or more consecutive days of testing. It may still exist, but current test strategies have not reached it. | Reduced penalty (0.5x) |

## How states change

The lifecycle is automatic. When monitoring runs a new test cycle:

- Findings seen again remain **open**.
- Findings not seen become **stale** after 14 days.
- Stale findings that reappear become **regressed**.
- A person can mark a finding **fixed**, and confirm the claim with a regression retest.

## Occurrence count

A finding's occurrence count goes up once per experiment in which its threat class reappears. It answers "how many test cycles has this survived?", not "how many conversations failed?".

## Where to see them

- Dashboard: the project's **Findings** tab. See [Findings](/docs/platform/results/findings).
- CLI: `hb findings`. See [Findings](../aisecops/findings.md) for retests, delegation and webhooks.
