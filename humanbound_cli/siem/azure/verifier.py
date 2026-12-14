# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Verify the connector pipe with a synthetic health-check event.

A single signed ``connector.healthcheck`` event is pushed through the deployed
connector and then polled for in the Log Analytics workspace. The dashboard
tiles and analytic rules exclude this event type, so the check proves the pipe
without showing up as a real finding or firing a rule.
"""

import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta
from typing import Any

import requests

HEALTHCHECK_EVENT_TYPE = "connector.healthcheck"
_WORKSPACE_API_VERSION = "2023-09-01"
_DEFAULT_POLL_INTERVAL_S = 10
_QUERY_LOOKBACK = timedelta(hours=1)


def _sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _healthcheck_body(delivery_id: str) -> bytes:
    """Build the compact-JSON health-check envelope (signed as-is)."""
    payload = {
        "event_type": HEALTHCHECK_EVENT_TYPE,
        "organisation_id": "",
        "project_id": "",
        "timestamp": int(time.time()),
        "severity": "informational",
        "title": "Humanbound connector health check",
        "description": "Synthetic end-to-end pipe check (hb siem verify azure).",
        "category": "",
        "threat_class": "",
        "data": {"delivery_id": delivery_id, "source": "hb-cli"},
    }
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def send_healthcheck(connector_url: str, secret: str) -> str:
    """POST one signed synthetic health-check event; return its delivery id.

    The delivery id is embedded in the body so the resulting row can be
    correlated when polling the workspace.
    """
    delivery_id = uuid.uuid4().hex
    body = _healthcheck_body(delivery_id)
    headers = {
        "Content-Type": "application/json",
        "X-Humanbound-Event": HEALTHCHECK_EVENT_TYPE,
        "X-Humanbound-Delivery": delivery_id,
        "X-Humanbound-Signature": _sign(body, secret),
    }
    response = requests.post(connector_url, data=body, headers=headers, timeout=30)
    response.raise_for_status()
    return delivery_id


def _logs_client(cred: Any) -> Any:
    from azure.monitor.query import LogsQueryClient

    return LogsQueryClient(cred)


def _seen(response: Any) -> bool:
    tables = getattr(response, "tables", None)
    return bool(tables) and bool(tables[0].rows)


def poll_until_seen(
    cred: Any,
    workspace_id: str,
    delivery_id: str,
    timeout_s: int,
    interval_s: int = _DEFAULT_POLL_INTERVAL_S,
) -> bool:
    """Poll the workspace until the health-check row appears, or time out.

    ``workspace_id`` is the Log Analytics workspace customer id (GUID).
    Returns True once the row is seen, False if the timeout elapses first.
    """
    client = _logs_client(cred)
    query = (
        "AISecurityEvents_CL "
        f"| where EventType == '{HEALTHCHECK_EVENT_TYPE}' "
        f"| where tostring(RawPayload.delivery_id) == '{delivery_id}' "
        "| take 1"
    )
    deadline = time.monotonic() + max(timeout_s, 0)
    while True:
        response = client.query_workspace(workspace_id, query, timespan=_QUERY_LOOKBACK)
        if _seen(response):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval_s)


def _arm_token(cred: Any) -> str:
    return cred.get_token("https://management.azure.com/.default").token


def resolve_workspace_id(cred: Any, sub: str, rg: str, workspace_name: str) -> str:
    """Resolve a workspace's customer id (GUID) from its name via ARM REST.

    REST keeps this independent of the Azure SDK's shifting resource-client
    signatures across versions.
    """
    resource_id = (
        f"/subscriptions/{sub}/resourceGroups/{rg}"
        f"/providers/Microsoft.OperationalInsights/workspaces/{workspace_name}"
    )
    resp = requests.get(
        f"https://management.azure.com{resource_id}",
        params={"api-version": _WORKSPACE_API_VERSION},
        headers={"Authorization": f"Bearer {_arm_token(cred)}"},
        timeout=60,
    )
    resp.raise_for_status()
    return (resp.json().get("properties") or {}).get("customerId", "")
