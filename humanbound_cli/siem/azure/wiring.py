# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Humanbound-side wiring: the install API key and the webhook upsert.

The CLI is authoritative for webhook registration (the connector's own
self-registration is disabled), so these helpers mint a dedicated long-lived
install API key and create-or-update the single webhook pointed at the
deployed connector.
"""

from typing import Any

# The platform events the CISO dashboard tiles and analytic rules query
# (shadowai.found arrives via the hb-scan source, not the platform webhook).
SIEM_EVENT_TYPES: list[str] = [
    "finding.created",
    "finding.regressed",
    "posture.grade_changed",
    "drift.detected",
    "campaign.completed",
    "ascam.phase_changed",
    "firewall.verdict",
    "policy.applied",
    "policy.reverted",
]

INSTALL_API_KEY_NAME = "Humanbound Sentinel SIEM install"
WEBHOOK_NAME = "Humanbound → Microsoft Sentinel"


def mint_install_api_key(client: Any) -> tuple[str, str]:
    """Mint a long-lived install API key for the connector + retest playbook.

    Returns ``(key_id, key_value)``. The value is shown by the API only once;
    it is stored in Key Vault by the deployment, never printed by the CLI. The
    key is scoped to the install organisation for least privilege.
    """
    organisations = [client.organisation_id] if client.organisation_id else None
    response = client.create_api_key(
        name=INSTALL_API_KEY_NAME, scope="write", organisations=organisations
    )
    key_id = response.get("id", "")
    key_value = response.get("key") or response.get("api_key") or ""
    return key_id, key_value


def revoke_install_api_key(client: Any, key_id: str) -> None:
    """Revoke the install API key (used by uninstall)."""
    client.delete_api_key(key_id)


def _list_webhooks(client: Any) -> list[dict]:
    result = client.get(f"organisations/{client.organisation_id}/webhooks", include_org=False)
    if isinstance(result, dict):
        return result.get("data", [])
    return result or []


def upsert_webhook(client: Any, url: str, secret: str, event_types: list[str]) -> str:
    """Create-or-update the single webhook pointed at the connector URL.

    Existing webhooks are listed and matched on ``url``; a match is updated in
    place so a re-run never creates a duplicate. Returns the webhook id.
    """
    desired = {
        "url": url,
        "secret": secret,
        "name": WEBHOOK_NAME,
        "event_types": list(event_types),
        "is_active": True,
    }

    for webhook in _list_webhooks(client):
        if webhook.get("url") == url:
            webhook_id = webhook.get("id")
            client.put(
                f"organisations/{client.organisation_id}/webhooks/{webhook_id}",
                data=desired,
                include_org=False,
            )
            return webhook_id

    created = client.create_webhook(
        url=url,
        secret=secret,
        name=WEBHOOK_NAME,
        event_types=list(event_types),
    )
    return created.get("id", "")
