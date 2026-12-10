# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Deploy the Sentinel stack and resolve the stable signing secret.

Deployment is an incremental ARM deployment of the vendored template, so
re-runs converge rather than duplicate. The webhook signing secret is
generated once and then read back from Key Vault on every re-run — the
webhook API cannot rotate it, so a fresh secret would silently break the pipe.
"""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import requests

from .assets_loader import load_arm_template

# Key Vault secret name the connector reads the platform HMAC secret from
# (see humanbound-siem-integration key-vault.bicep).
WEBHOOK_SECRET_NAME = "webhook-secret"
# Stable deployment name so re-runs target the same deployment.
DEPLOYMENT_NAME = "humanbound-siem"
# The connector Key Vault is named kvhb<uniqueString> by the template.
_VAULT_PREFIX = "kvhb"
# Built-in "Key Vault Secrets User" role — lets the operator read back the
# signing secret on re-run / verify.
_KV_SECRETS_USER_ROLE_ID = "4633458b-17de-408a-b874-0445c86b69e6"

# Deployments go through the Resource Manager REST API with the credential's
# token: the Azure SDK split the deployments operation group out of the
# resources client across versions, so REST keeps this version-independent and
# needs no local `az`.
_ARM_BASE = "https://management.azure.com"
_ARM_SCOPE = "https://management.azure.com/.default"
_DEPLOYMENTS_API_VERSION = "2021-04-01"
_DEPLOY_POLL_INTERVAL_S = 15
_TERMINAL_OK = {"Succeeded"}
_TERMINAL_FAIL = {"Failed", "Canceled"}


def _arm_token(cred: Any) -> str:
    return cred.get_token(_ARM_SCOPE).token


def _deployment_url(sub: str, rg: str) -> str:
    return (
        f"{_ARM_BASE}/subscriptions/{sub}/resourcegroups/{rg}"
        f"/providers/Microsoft.Resources/deployments/{DEPLOYMENT_NAME}"
    )


def _get_deployment(cred: Any, sub: str, rg: str) -> dict | None:
    """GET the named deployment, or None if it does not exist (404)."""
    resp = requests.get(
        _deployment_url(sub, rg),
        params={"api-version": _DEPLOYMENTS_API_VERSION},
        headers={"Authorization": f"Bearer {_arm_token(cred)}"},
        timeout=60,
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


@dataclass
class DeployOutputs:
    """Resolved outputs of a successful deployment."""

    connector_url: str
    hbscan_url: str
    dashboard_url: str
    workspace_name: str
    vault_name: str
    # Function App + its private package blob, for the run-from-package upload.
    function_name: str = ""
    storage_account: str = ""
    package_container: str = ""
    package_blob_name: str = ""


def _resource_client(cred: Any, subscription_id: str) -> Any:
    from azure.mgmt.resource.resources import ResourceManagementClient

    return ResourceManagementClient(cred, subscription_id)


def ensure_resource_group(cred: Any, sub: str, rg: str, location: str) -> None:
    """Create the resource group if it does not already exist.

    An existing resource group is left untouched (it may be the operator's own,
    holding unrelated resources), so uninstall can stay resource-scoped.
    """
    client = _resource_client(cred, sub)
    if not client.resource_groups.check_existence(rg):
        client.resource_groups.create_or_update(rg, {"location": location})


def _read_vault_secret(cred: Any, vault_name: str, name: str) -> str | None:
    from azure.keyvault.secrets import SecretClient

    client = SecretClient(f"https://{vault_name}.vault.azure.net", cred)
    return client.get_secret(name).value


def resolve_signing_secret(cred: Any, sub: str, rg: str, vault_name: str | None) -> str:
    """Return the webhook signing secret, reusing the stored one when present.

    On a re-run against an existing install, the current secret is read back
    from Key Vault and reused. On a fresh install (no vault, or no secret yet),
    a new 32-byte (64 hex char) secret is generated.
    """
    if vault_name:
        try:
            existing = _read_vault_secret(cred, vault_name, WEBHOOK_SECRET_NAME)
            if existing:
                return existing
        except Exception:
            # Vault or secret not readable yet — fall through and generate.
            pass
    return secrets.token_hex(32)


def grant_operator_vault_access(
    cred: Any, sub: str, rg: str, vault_name: str, principal_id: str
) -> bool:
    """Grant the deploying principal Key Vault Secrets User on the connector vault.

    Lets the operator read the signing secret back on re-run / ``verify``.
    Idempotent: an already-existing assignment is treated as success. Returns
    True if the role is in place, False if the grant could not be made.
    """
    import uuid

    from azure.core.exceptions import ResourceExistsError
    from azure.mgmt.authorization import AuthorizationManagementClient

    client = AuthorizationManagementClient(cred, sub)
    scope = (
        f"/subscriptions/{sub}/resourceGroups/{rg}/providers/Microsoft.KeyVault/vaults/{vault_name}"
    )
    role_definition_id = (
        f"/subscriptions/{sub}/providers/Microsoft.Authorization"
        f"/roleDefinitions/{_KV_SECRETS_USER_ROLE_ID}"
    )
    try:
        client.role_assignments.create(
            scope,
            str(uuid.uuid4()),
            {
                "role_definition_id": role_definition_id,
                "principal_id": principal_id,
                "principal_type": "User",
            },
        )
        return True
    except ResourceExistsError:
        return True  # already assigned
    except Exception:
        return False


def find_existing_vault_name(cred: Any, sub: str, rg: str) -> str | None:
    """Return the connector Key Vault name in the resource group, if any.

    Lets a re-run discover the ARM-computed vault name so the signing secret
    can be read back and reused.
    """
    client = _resource_client(cred, sub)
    if not client.resource_groups.check_existence(rg):
        return None
    for res in client.resources.list_by_resource_group(
        rg, filter="resourceType eq 'Microsoft.KeyVault/vaults'"
    ):
        if res.name and res.name.startswith(_VAULT_PREFIX):
            return res.name
    return None


def _dashboard_url(sub: str, rg: str, workspace_name: str) -> str:
    """Portal deep link to the workspace's Sentinel workbooks (the CISO dashboard)."""
    return (
        "https://portal.azure.com/#@/resource/subscriptions/"
        f"{sub}/resourceGroups/{rg}/providers/Microsoft.OperationalInsights/"
        f"workspaces/{workspace_name}/Workbooks"
    )


def _deployment_outputs(deployment: dict | None) -> dict:
    props = (deployment or {}).get("properties") or {}
    return {key: entry.get("value") for key, entry in (props.get("outputs") or {}).items()}


def deploy(
    cred: Any,
    sub: str,
    rg: str,
    params: dict,
    log: Callable[[str], None] | None = None,
) -> DeployOutputs:
    """Run the incremental ARM deployment (REST) and map its outputs.

    PUTs the deployment, then polls its provisioning state to completion,
    reporting each poll through ``log`` when given.
    """
    emit = log or (lambda _m: None)
    body = {
        "properties": {
            "mode": "Incremental",
            "template": load_arm_template(),
            "parameters": {key: {"value": value} for key, value in params.items()},
        }
    }
    emit(f"submitting ARM deployment '{DEPLOYMENT_NAME}' (incremental) to {rg}")
    put = requests.put(
        _deployment_url(sub, rg),
        params={"api-version": _DEPLOYMENTS_API_VERSION},
        headers={
            "Authorization": f"Bearer {_arm_token(cred)}",
            "Content-Type": "application/json",
        },
        json=body,
        timeout=120,
    )
    put.raise_for_status()
    emit(f"deployment accepted (HTTP {put.status_code}); polling provisioning state")

    started = time.monotonic()
    while True:
        deployment = _get_deployment(cred, sub, rg) or {}
        state = (deployment.get("properties") or {}).get("provisioningState", "")
        elapsed = int(time.monotonic() - started)
        if state in _TERMINAL_OK:
            emit(f"deployment Succeeded after {elapsed}s")
            break
        if state in _TERMINAL_FAIL:
            error = (deployment.get("properties") or {}).get("error")
            raise RuntimeError(f"ARM deployment {state}: {error}")
        emit(f"  provisioning state: {state or 'Accepted'} ({elapsed}s elapsed)")
        time.sleep(_DEPLOY_POLL_INTERVAL_S)

    outputs = _deployment_outputs(deployment)
    workspace_name = outputs.get("workspaceName") or params.get("workspaceName", "")
    return DeployOutputs(
        connector_url=outputs.get("connectorUrl", ""),
        hbscan_url=outputs.get("connectorHbScanUrl", ""),
        dashboard_url=_dashboard_url(sub, rg, workspace_name),
        workspace_name=workspace_name,
        vault_name=outputs.get("keyVaultName", ""),
        function_name=outputs.get("connectorFunctionName", ""),
        storage_account=outputs.get("connectorStorageAccount", ""),
        package_container=outputs.get("connectorPackageContainer", ""),
        package_blob_name=outputs.get("connectorPackageBlobName", ""),
    )


def read_deployment_outputs(cred: Any, sub: str, rg: str) -> dict:
    """Return the named deployment's output values, or ``{}`` if none exists.

    Lets verify and uninstall rediscover the connector URL / workspace of an
    existing install without re-deploying.
    """
    return _deployment_outputs(_get_deployment(cred, sub, rg))


def deployed_resource_ids(cred: Any, sub: str, rg: str) -> list[str]:
    """Return the resource ids the named deployment created, for a scoped teardown."""
    deployment = _get_deployment(cred, sub, rg)
    props = (deployment or {}).get("properties") or {}
    resources = props.get("outputResources") or []
    return [r["id"] for r in resources if r.get("id")]
