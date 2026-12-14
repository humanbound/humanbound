"""Unit tests for Azure context resolution + RBAC preflight."""

from unittest.mock import MagicMock, patch

import pytest

from humanbound_cli.siem.azure import azure_ctx
from humanbound_cli.siem.azure.azure_ctx import AzureContextError

CTX = "humanbound_cli.siem.azure.azure_ctx"


def test_resolve_subscription_explicit_passthrough():
    # An explicit subscription id is trusted and never triggers a lookup.
    with patch(f"{CTX}._list_subscriptions") as mock_list:
        result = azure_ctx.resolve_subscription(MagicMock(), "sub-explicit")
    assert result == "sub-explicit"
    mock_list.assert_not_called()


def test_resolve_subscription_single_auto():
    with patch(
        f"{CTX}._list_subscriptions",
        return_value=[{"subscriptionId": "sub-1", "displayName": "Only", "state": "Enabled"}],
    ):
        assert azure_ctx.resolve_subscription(MagicMock(), None) == "sub-1"


def test_resolve_subscription_multiple_requires_explicit():
    subs = [
        {"subscriptionId": "sub-1", "displayName": "A", "state": "Enabled"},
        {"subscriptionId": "sub-2", "displayName": "B", "state": "Enabled"},
    ]
    with patch(f"{CTX}._list_subscriptions", return_value=subs):
        with pytest.raises(AzureContextError):
            azure_ctx.resolve_subscription(MagicMock(), None)


def test_resolve_subscription_none_found_raises():
    with patch(f"{CTX}._list_subscriptions", return_value=[]):
        with pytest.raises(AzureContextError):
            azure_ctx.resolve_subscription(MagicMock(), None)


def test_preflight_reports_missing_roles():
    with patch(f"{CTX}._held_role_names", return_value={"Contributor"}):
        missing = azure_ctx.preflight_rbac(MagicMock(), "sub-1", "rg-1")
    assert missing == ["User Access Administrator"]


def test_preflight_ok_when_both_roles_present():
    with patch(
        f"{CTX}._held_role_names",
        return_value={"Contributor", "User Access Administrator"},
    ):
        assert azure_ctx.preflight_rbac(MagicMock(), "sub-1", "rg-1") == []


def test_preflight_ok_when_owner():
    with patch(f"{CTX}._held_role_names", return_value={"Owner"}):
        assert azure_ctx.preflight_rbac(MagicMock(), "sub-1", "rg-1") == []
