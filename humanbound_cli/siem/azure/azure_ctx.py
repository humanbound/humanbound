# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Azure authentication, subscription resolution, and RBAC preflight.

Authentication uses a browser device-code flow (``azure-identity``) so the
operator needs no locally installed ``az`` CLI. Subscription discovery and
role checks talk to Azure Resource Manager directly.
"""

from typing import Any

import jwt
import requests
from rich.console import Console

console = Console()

ARM_BASE = "https://management.azure.com"
ARM_SCOPE = "https://management.azure.com/.default"
_SUBSCRIPTIONS_API_VERSION = "2022-12-01"

# Roles required to deploy the stack and the connector's managed-identity role
# assignments. "Owner" implies both, so it satisfies the preflight on its own.
REQUIRED_ROLES = ("Contributor", "User Access Administrator")
_OWNER_ROLE = "Owner"


class AzureContextError(Exception):
    """Raised when Azure context cannot be resolved (auth, subscription, RBAC)."""


def get_credential(tenant_id: str | None = None) -> Any:
    """Return a device-code credential for Azure Resource Manager.

    The user is shown a URL and a one-time code to complete sign-in in their
    browser; no ``az`` CLI or stored Azure credentials are required. The token
    is cached in the OS-encrypted store so later runs (e.g. ``verify``) and
    re-runs reuse it silently instead of prompting again.
    """
    from azure.identity import (
        AzureCliCredential,
        ChainedTokenCredential,
        DeviceCodeCredential,
        TokenCachePersistenceOptions,
    )

    def _prompt(verification_uri: str, user_code: str, _expires_on: Any) -> None:
        console.print(
            "\n[bold]Azure sign-in required.[/bold] "
            f"Open [cyan]{verification_uri}[/cyan] and enter code "
            f"[bold yellow]{user_code}[/bold yellow]\n"
        )

    kwargs: dict[str, Any] = {
        "prompt_callback": _prompt,
        "cache_persistence_options": TokenCachePersistenceOptions(name="humanbound-siem"),
    }
    if tenant_id:
        kwargs["tenant_id"] = tenant_id
    device_code = DeviceCodeCredential(**kwargs)
    # Reuse an existing `az login` session when present (no prompt); fall back to
    # the device-code flow so a local `az` CLI is never a hard requirement.
    return ChainedTokenCredential(AzureCliCredential(), device_code)


def _arm_token(cred: Any) -> str:
    """Fetch an ARM bearer token from the credential."""
    return cred.get_token(ARM_SCOPE).token


def _list_subscriptions(cred: Any) -> list[dict]:
    """List the enabled subscriptions the credential can see (ARM REST)."""
    token = _arm_token(cred)
    resp = requests.get(
        f"{ARM_BASE}/subscriptions",
        params={"api-version": _SUBSCRIPTIONS_API_VERSION},
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    resp.raise_for_status()
    subs = resp.json().get("value", [])
    return [s for s in subs if s.get("state", "Enabled") == "Enabled"]


def resolve_subscription(cred: Any, subscription_id: str | None) -> str:
    """Resolve the target subscription id.

    An explicit id is trusted as-is. Otherwise the enabled subscriptions are
    listed: exactly one is auto-selected; zero or more than one raises, so an
    ambiguous default never silently deploys to the wrong subscription.
    """
    if subscription_id:
        return subscription_id

    subs = _list_subscriptions(cred)
    if not subs:
        raise AzureContextError("No enabled Azure subscriptions found for this account.")
    if len(subs) > 1:
        names = ", ".join(f"{s.get('displayName', '?')} ({s['subscriptionId']})" for s in subs)
        raise AzureContextError(
            f"Multiple subscriptions available; pass --subscription to choose one. Found: {names}"
        )
    return subs[0]["subscriptionId"]


def _principal_object_id(cred: Any) -> str:
    """Return the signed-in principal's object id from the ARM token claims."""
    claims = jwt.decode(_arm_token(cred), options={"verify_signature": False})
    oid = claims.get("oid") or claims.get("sub")
    if not oid:
        raise AzureContextError("Could not determine the signed-in principal's id.")
    return oid


def principal_object_id(cred: Any) -> str:
    """Public: the signed-in principal's Azure AD object id."""
    return _principal_object_id(cred)


def _held_role_names(cred: Any, subscription_id: str, resource_group: str) -> set[str]:
    """Return the role names the principal holds over the target resource group.

    Includes assignments inherited from the subscription scope.
    """
    from azure.mgmt.authorization import AuthorizationManagementClient

    oid = _principal_object_id(cred)
    client = AuthorizationManagementClient(cred, subscription_id)

    sub_scope = f"/subscriptions/{subscription_id}"
    rg_scope = f"{sub_scope}/resourceGroups/{resource_group}"

    names: set[str] = set()
    for assignment in client.role_assignments.list_for_subscription(
        filter=f"principalId eq '{oid}'"
    ):
        scope = getattr(assignment, "scope", None)
        # Count only assignments at the subscription or at/above the target RG.
        if not scope or not rg_scope.startswith(scope):
            continue
        role_def = client.role_definitions.get_by_id(assignment.role_definition_id)
        if role_def and role_def.role_name:
            names.add(role_def.role_name)
    return names


def preflight_rbac(cred: Any, subscription_id: str, resource_group: str) -> list[str]:
    """Return the names of the required roles the operator is missing.

    Empty means the operator can deploy. "Owner" satisfies every requirement.
    """
    held = _held_role_names(cred, subscription_id, resource_group)
    if _OWNER_ROLE in held:
        return []
    return [role for role in REQUIRED_ROLES if role not in held]
