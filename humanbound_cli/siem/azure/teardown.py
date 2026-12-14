# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Resource-scoped uninstall of a Humanbound Sentinel install.

Deletes only the resources the named deployment created, removes the platform
webhook, and revokes the install API key. A pre-existing resource group is
never deleted — the operator may keep unrelated resources in it.
"""

from collections.abc import Callable
from typing import Any

import requests

from .deployer import deployed_resource_ids, read_deployment_outputs
from .wiring import INSTALL_API_KEY_NAME, revoke_install_api_key

_ARM_BASE = "https://management.azure.com"


def _resource_client(cred: Any, subscription_id: str) -> Any:
    from azure.mgmt.resource.resources import ResourceManagementClient

    return ResourceManagementClient(cred, subscription_id)


def _latest_api_version(client: Any, resource_id: str) -> str:
    """Resolve the latest API version for a resource id's type."""
    tail = resource_id.split("/providers/")[-1].split("/")
    namespace, resource_type = tail[0], tail[1]
    provider = client.providers.get(namespace)
    for entry in provider.resource_types:
        if entry.resource_type == resource_type and entry.api_versions:
            return entry.api_versions[0]
    raise ValueError(f"No API version found for {namespace}/{resource_type}")


def _delete_resource(cred: Any, client: Any, resource_id: str) -> None:
    """Delete a resource by id via ARM REST (version-independent)."""
    api_version = _latest_api_version(client, resource_id)
    token = cred.get_token("https://management.azure.com/.default").token
    resp = requests.delete(
        f"{_ARM_BASE}{resource_id}",
        params={"api-version": api_version},
        headers={"Authorization": f"Bearer {token}"},
        timeout=120,
    )
    if resp.status_code not in (200, 202, 204, 404):
        resp.raise_for_status()


def _remove_webhook(client: Any, connector_url: str) -> None:
    result = client.get(f"organisations/{client.organisation_id}/webhooks", include_org=False)
    webhooks = result.get("data", []) if isinstance(result, dict) else (result or [])
    for webhook in webhooks:
        if webhook.get("url") == connector_url:
            client.delete_webhook(webhook.get("id"))


def _revoke_install_keys(client: Any) -> None:
    result = client.list_api_keys()
    keys = result.get("data", result) if isinstance(result, dict) else result
    if isinstance(keys, dict):
        keys = [keys]
    for key in keys or []:
        if key.get("name") == INSTALL_API_KEY_NAME:
            revoke_install_api_key(client, key.get("id"))


def uninstall(
    cred: Any, sub: str, rg: str, client: Any, log: Callable[[str], None] | None = None
) -> None:
    """Remove the Humanbound Sentinel install (Azure resources + Humanbound side).

    Scoped to the named deployment's resources; the resource group is preserved.
    Reports each action through ``log`` when given.
    """
    emit = log or (lambda _m: None)
    outputs = read_deployment_outputs(cred, sub, rg)
    connector_url = outputs.get("connectorUrl", "")
    if connector_url:
        _remove_webhook(client, connector_url)
        emit(f"removed webhook(s) pointing at {connector_url}")
    _revoke_install_keys(client)
    emit("revoked the install API key(s)")

    resource_client = _resource_client(cred, sub)
    ids = deployed_resource_ids(cred, sub, rg)
    emit(f"deleting {len(ids)} resource(s) created by the deployment")
    for resource_id in ids:
        _delete_resource(cred, resource_client, resource_id)
        emit(f"  deleted {resource_id.rsplit('/', 1)[-1]}")
