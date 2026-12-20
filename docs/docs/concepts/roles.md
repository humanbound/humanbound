---
description: "Every organisation member has one role: Owner, Admin, Developer or Expert. See what each role can do in the Humanbound dashboard and the hb CLI."
keywords:
  - team roles
  - owner admin developer expert
  - organisation permissions
  - external auditor role
  - member access
---

# Roles and Permissions

Every member of a Humanbound organisation has exactly one role, which decides what they can see and do across projects, tests, providers and billing. Roles work the same way in the dashboard and the CLI.

| Role | What they can do |
|---|---|
| **Owner** | Full control: projects, members, billing and all operations. |
| **Admin** | Manage projects and members, run tests and view results. No billing. |
| **Developer** | Create projects, run tests, view results and manage providers. |
| **Expert** | View projects and results and annotate findings. No write access to projects or tests. |

The **Expert** role is designed for external security consultants or auditors who need to review findings without changing projects or running tests.

## Managing members

- Dashboard: the **Team** tab of the organisation settings. See [Team and roles](/docs/platform/organisation/team-and-roles).
- CLI: `hb members`. See [Team & Collaboration](../management/collaboration.md).
