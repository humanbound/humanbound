# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Load the vendored Azure deployment assets.

The compiled ARM template and the CISO dashboard (an Azure portal dashboard)
are vendored into the package from the ``humanbound-siem-integration``
repository — the single source of truth — by ``scripts/sync_siem_assets.py``.
Installs are therefore offline and pinned to the CLI version; nothing is
fetched at runtime.
"""

import json
from functools import lru_cache
from importlib import resources
from typing import Any

_ASSETS_PACKAGE = "humanbound_cli.siem.azure"


def _read_asset(*parts: str) -> Any:
    """Read and parse a JSON asset shipped inside the package."""
    resource = resources.files(_ASSETS_PACKAGE).joinpath("assets", *parts)
    return json.loads(resource.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_arm_template() -> dict:
    """Return the compiled ARM deployment template as a dict."""
    return _read_asset("arm", "main.json")


def arm_parameter_names() -> set[str]:
    """Return the set of parameter names the ARM template accepts."""
    return set(load_arm_template().get("parameters", {}).keys())


@lru_cache(maxsize=1)
def load_dashboard() -> dict:
    """Return the CISO dashboard (Azure portal dashboard) definition as a dict."""
    return _read_asset("dashboard.json")


@lru_cache(maxsize=1)
def load_package_pin() -> dict:
    """Return the pinned connector run-from-package descriptor.

    ``{version, url, sha256}`` — the public release the CLI downloads, verifies
    by sha256, and uploads to the install's own private blob. Pinned to the CLI
    version so an install is reproducible and tamper-evident.
    """
    return _read_asset("package.json")
