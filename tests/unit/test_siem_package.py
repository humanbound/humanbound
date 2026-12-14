"""Unit tests for the connector run-from-package helpers."""

import hashlib
from unittest.mock import MagicMock, patch

import pytest

from humanbound_cli.siem.azure import package as pkg

PKG = "humanbound_cli.siem.azure.package"


def _cred():
    c = MagicMock()
    c.get_token.return_value = MagicMock(token="tok")
    return c


def test_fetch_and_verify_returns_bytes_on_match():
    data = b"connector-zip-bytes"
    digest = hashlib.sha256(data).hexdigest()
    resp = MagicMock(content=data)
    resp.raise_for_status = MagicMock()
    with patch(f"{PKG}.requests.get", return_value=resp):
        out = pkg.fetch_and_verify_package("https://x/connector.zip", digest)
    assert out == data


def test_fetch_and_verify_raises_on_mismatch():
    resp = MagicMock(content=b"tampered")
    resp.raise_for_status = MagicMock()
    with patch(f"{PKG}.requests.get", return_value=resp):
        with pytest.raises(pkg.PackageIntegrityError):
            pkg.fetch_and_verify_package("https://x/connector.zip", "00" * 32)


def test_fetch_package_returns_bytes_unverified():
    resp = MagicMock(content=b"any-bytes")
    resp.raise_for_status = MagicMock()
    with patch(f"{PKG}.requests.get", return_value=resp):
        assert pkg.fetch_package("https://mirror/connector.zip") == b"any-bytes"


def test_compute_sha256_matches_hashlib():
    data = b"connector-zip-bytes"
    assert pkg.compute_sha256(data) == hashlib.sha256(data).hexdigest()


def test_upload_package_uses_shared_key_and_correct_url():
    # listKeys (POST) returns an account key; the blob PUT must be SharedKey-signed.
    keys_resp = MagicMock()
    keys_resp.raise_for_status = MagicMock()
    keys_resp.json.return_value = {"keys": [{"value": "aGVsbG8="}]}  # base64("hello")
    put_resp = MagicMock()
    put_resp.raise_for_status = MagicMock()
    with (
        patch(f"{PKG}.requests.post", return_value=keys_resp) as post,
        patch(f"{PKG}.requests.put", return_value=put_resp) as put,
    ):
        pkg.upload_package(_cred(), "sub", "rg", "stacct", "app-package", "connector.zip", b"zip")
    # listKeys hit on the storage account
    assert "storageAccounts/stacct/listKeys" in post.call_args.args[0]
    # blob PUT to the right URL with BlockBlob + SharedKey auth
    url = put.call_args.args[0]
    assert url == "https://stacct.blob.core.windows.net/app-package/connector.zip"
    headers = put.call_args.kwargs["headers"]
    assert headers["x-ms-blob-type"] == "BlockBlob"
    assert headers["Authorization"].startswith("SharedKey stacct:")
    assert put.call_args.kwargs["data"] == b"zip"


def test_restart_function_posts_to_restart_endpoint():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    with patch(f"{PKG}.requests.post", return_value=resp) as post:
        pkg.restart_function(_cred(), "sub", "rg", "func-x")
    assert post.call_args.args[0].endswith("Microsoft.Web/sites/func-x/restart")
