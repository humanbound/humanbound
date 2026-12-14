# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Cloud Shell print fallback.

For an operator who would rather not deploy from their own machine (or who
declined the device-code sign-in), render a paste-ready bash bundle that
deploys the same vendored ARM template from Azure Cloud Shell. This is text
output only — no local deployment, no browser wizard.
"""

import json

from .assets_loader import load_arm_template
from .wiring import SIEM_EVENT_TYPES

_TEMPLATE_FILENAME = "humanbound-sentinel.json"


def _bool(value) -> str:
    return "true" if value else "false"


def render_cloud_shell(params: dict) -> str:
    """Return a bash bundle that deploys the stack from Azure Cloud Shell."""
    template = json.dumps(load_arm_template(), indent=2)
    rg = params["resource_group"]
    location = params["location"]

    deploy_params = " ".join(
        [
            f"workspaceName={params['workspace_name']}",
            f"location={location}",
            f"evidenceIngestion={params['evidence_ingestion']}",
            f"enableHbScanSource={_bool(params.get('enable_hbscan'))}",
            f"enableRetestPlaybook={_bool(params.get('enable_retest_playbook'))}",
            f"organisationId={params.get('organisation_id', '')}",
        ]
    )
    events = ",".join(SIEM_EVENT_TYPES)

    return f"""\
# Humanbound Sentinel — Azure Cloud Shell install
# Paste this whole block into Azure Cloud Shell (Bash). It deploys the same
# stack `hb siem install azure` would deploy locally.
#
# The template generates a webhook signing secret. After the deployment,
# register the Humanbound webhook at the connector URL from the outputs:
#   hb webhooks add --url <connectorUrl> --events {events}
# using the generated secret (read it from the connector Key Vault).
set -euo pipefail

cat > {_TEMPLATE_FILENAME} <<'HUMANBOUND_ARM'
{template}
HUMANBOUND_ARM

az group create --name {rg} --location {location}

az deployment group create \\
  --resource-group {rg} \\
  --template-file {_TEMPLATE_FILENAME} \\
  --parameters {deploy_params}
"""
