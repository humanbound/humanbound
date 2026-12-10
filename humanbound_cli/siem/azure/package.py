# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Fetch, verify, and install the connector run-from-package.

The connector code ships as a pinned public release. The CLI:

  1. downloads it,
  2. verifies its sha256 (aborting before any Azure write on mismatch),
  3. uploads it to the install's OWN private storage blob, and
  4. restarts the Function App, which reads the package via its managed identity.

Nothing is fetched from a public URL at runtime — the Function App only ever
reads the tenant's own private blob. Storage upload uses the Storage REST API
with the account key (Shared Key auth) to stay consistent with deployer.py's
SDK-free, ``az``-free REST approach.
"""

import base64
import hashlib
import hmac
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import requests

_ARM_BASE = "https://management.azure.com"
_ARM_SCOPE = "https://management.azure.com/.default"
_STORAGE_API_VERSION = "2023-05-01"
_BLOB_API_VERSION = "2021-08-06"
_WEB_API_VERSION = "2023-12-01"

_Log = Callable[[str], None] | None


class PackageIntegrityError(RuntimeError):
    """The downloaded package did not match the pinned sha256."""


def fetch_package(url: str, *, timeout: int = 120) -> bytes:
    """Download a connector package (no verification). Follows redirects
    (GitHub release assets 302 to a CDN host)."""
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.content


def compute_sha256(data: bytes) -> str:
    """Return the hex sha256 of a package."""
    return hashlib.sha256(data).hexdigest()


def fetch_and_verify_package(url: str, expected_sha256: str, *, timeout: int = 120) -> bytes:
    """Download a package and verify its sha256 against a known-good hash.

    Raises PackageIntegrityError on mismatch so the caller can abort before
    creating any Azure resources.
    """
    data = fetch_package(url, timeout=timeout)
    actual = compute_sha256(data)
    if not hmac.compare_digest(actual.lower(), expected_sha256.lower()):
        raise PackageIntegrityError(
            f"connector package sha256 mismatch: expected {expected_sha256}, got {actual}"
        )
    return data


def _arm_token(cred: Any) -> str:
    return cred.get_token(_ARM_SCOPE).token


def _storage_account_key(cred: Any, sub: str, rg: str, account: str) -> str:
    resp = requests.post(
        f"{_ARM_BASE}/subscriptions/{sub}/resourceGroups/{rg}/providers/"
        f"Microsoft.Storage/storageAccounts/{account}/listKeys",
        params={"api-version": _STORAGE_API_VERSION},
        headers={"Authorization": f"Bearer {_arm_token(cred)}"},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["keys"][0]["value"]


def _shared_key_authorization(
    account: str,
    key_b64: str,
    canonicalized_headers: str,
    canonicalized_resource: str,
    *,
    content_length: int,
    content_type: str,
) -> str:
    """Build a SharedKey Authorization header for a PUT BlockBlob request.

    StringToSign follows the Blob service Shared Key scheme: the HTTP verb, the
    standard headers (Content-Length numeric when non-zero, else empty), the
    canonicalized x-ms-* headers, and the canonicalized resource.
    """
    string_to_sign = "\n".join(
        [
            "PUT",
            "",  # Content-Encoding
            "",  # Content-Language
            str(content_length),  # Content-Length (numeric; blob is non-empty)
            "",  # Content-MD5
            content_type,  # Content-Type
            "",  # Date (we use x-ms-date instead)
            "",  # If-Modified-Since
            "",  # If-Match
            "",  # If-None-Match
            "",  # If-Unmodified-Since
            "",  # Range
            canonicalized_headers + canonicalized_resource,
        ]
    )
    signature = base64.b64encode(
        hmac.new(base64.b64decode(key_b64), string_to_sign.encode("utf-8"), hashlib.sha256).digest()
    ).decode("ascii")
    return f"SharedKey {account}:{signature}"


def upload_package(
    cred: Any,
    sub: str,
    rg: str,
    account: str,
    container: str,
    blob_name: str,
    data: bytes,
    *,
    log: _Log = None,
) -> None:
    """Upload the verified package to the private container as a block blob."""
    key = _storage_account_key(cred, sub, rg, account)
    now = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    content_type = "application/zip"
    canonicalized_headers = (
        f"x-ms-blob-type:BlockBlob\nx-ms-date:{now}\nx-ms-version:{_BLOB_API_VERSION}\n"
    )
    canonicalized_resource = f"/{account}/{container}/{blob_name}"
    authorization = _shared_key_authorization(
        account,
        key,
        canonicalized_headers,
        canonicalized_resource,
        content_length=len(data),
        content_type=content_type,
    )
    url = f"https://{account}.blob.core.windows.net/{container}/{blob_name}"
    if log:
        log(f"uploading {len(data) // 1024} KiB to {container}/{blob_name}")
    resp = requests.put(
        url,
        headers={
            "Authorization": authorization,
            "x-ms-date": now,
            "x-ms-version": _BLOB_API_VERSION,
            "x-ms-blob-type": "BlockBlob",
            "Content-Type": content_type,
            "Content-Length": str(len(data)),
        },
        data=data,
        timeout=300,
    )
    resp.raise_for_status()


def restart_function(cred: Any, sub: str, rg: str, function_name: str, *, log: _Log = None) -> None:
    """Restart the Function App so it picks up the newly uploaded package."""
    if log:
        log(f"restarting {function_name}")
    resp = requests.post(
        f"{_ARM_BASE}/subscriptions/{sub}/resourceGroups/{rg}/providers/"
        f"Microsoft.Web/sites/{function_name}/restart",
        params={"api-version": _WEB_API_VERSION, "softRestart": "false"},
        headers={"Authorization": f"Bearer {_arm_token(cred)}"},
        timeout=120,
    )
    resp.raise_for_status()
