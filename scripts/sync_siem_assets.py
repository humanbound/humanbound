#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Sync the vendored Azure SIEM assets from humanbound-siem-integration.

The integration repo is the single source of truth for the deployable assets.
This script compiles its Bicep to ARM and copies the CISO portal dashboard
into the CLI package, so the committed assets stay reproducible and pinned to
the CLI version. Run it from CI (or by hand) whenever the integration repo
changes.

Usage:
    python scripts/sync_siem_assets.py [--integration-repo PATH]

The integration repo defaults to $HUMANBOUND_SIEM_INTEGRATION_REPO, else a
sibling checkout at ../humanbound-siem-integration.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PKG_ASSETS = Path(__file__).resolve().parent.parent / "humanbound_cli" / "siem" / "azure" / "assets"
BICEP_RELATIVE = Path("sentinel/infrastructure/main.bicep")
DASHBOARD_RELATIVE = Path("sentinel/sentinel-content/dashboard.json")


def _default_integration_repo() -> Path:
    env = os.environ.get("HUMANBOUND_SIEM_INTEGRATION_REPO")
    if env:
        return Path(env).expanduser()
    return Path(__file__).resolve().parent.parent.parent / "humanbound-siem-integration"


def sync(integration_repo: Path) -> None:
    bicep = integration_repo / BICEP_RELATIVE
    dashboard = integration_repo / DASHBOARD_RELATIVE
    if not bicep.is_file():
        raise SystemExit(f"Bicep template not found: {bicep}")
    if not dashboard.is_file():
        raise SystemExit(f"Dashboard not found: {dashboard}")

    arm_out = PKG_ASSETS / "arm" / "main.json"
    arm_out.parent.mkdir(parents=True, exist_ok=True)

    print(f"Compiling {bicep} -> {arm_out}")
    subprocess.run(
        ["az", "bicep", "build", "--file", str(bicep), "--outfile", str(arm_out)],
        check=True,
    )
    # Validate the compiled output parses.
    json.loads(arm_out.read_text(encoding="utf-8"))

    dashboard_out = PKG_ASSETS / "dashboard.json"
    print(f"Copying {dashboard} -> {dashboard_out}")
    shutil.copyfile(dashboard, dashboard_out)
    json.loads(dashboard_out.read_text(encoding="utf-8"))

    print("SIEM assets synced.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--integration-repo",
        type=Path,
        default=_default_integration_repo(),
        help="Path to the humanbound-siem-integration checkout.",
    )
    args = parser.parse_args(argv)
    sync(args.integration_repo.expanduser())
    return 0


if __name__ == "__main__":
    sys.exit(main())
