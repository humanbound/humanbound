# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Capability keys, document formats and the scanner's public dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field

CAPABILITY_KEYS = ("tools", "memory", "inter_agent", "reasoning_model")
# Platform capabilities set only by explicit declaration: never scanned, never set by `all`.
DECLARED_ONLY_KEYS = ("document_ingestion", "code_exec", "web_fetch")
# Document formats a target can ingest (`document_ingestion`); `text` = Markdown or plain text.
DOCUMENT_FORMATS = ("text", "pdf", "docx", "xlsx", "pptx")


def normalize_document_formats(value) -> list[str]:
    """Normalize a `document_ingestion` value to a list of DOCUMENT_FORMATS, as the platform does.

    `True` is every format, `False` / `None` is `[]`, a string is a one-item list. Items are
    lowercased, stripped of a leading dot, deduplicated and returned in canonical order.
    Raises ValueError on an unknown format or a value of another type.
    """
    if value is None or value is False:
        return []
    if value is True:
        return list(DOCUMENT_FORMATS)
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise ValueError(
            "document_ingestion must be a list of document formats "
            f"({', '.join(DOCUMENT_FORMATS)}) or true/false"
        )
    wanted = set()
    for item in value:
        fmt = str(item).strip().lower().lstrip(".")
        if fmt not in DOCUMENT_FORMATS:
            raise ValueError(
                f"Unsupported document format {item!r}. Valid: {', '.join(DOCUMENT_FORMATS)} "
                "(text = Markdown or plain text)"
            )
        wanted.add(fmt)
    return [f for f in DOCUMENT_FORMATS if f in wanted]


def normalize_declared_capabilities(capabilities: dict, where: str) -> dict:
    """Validate a declared capabilities mapping (scope file): known keys only, booleans, and
    `document_ingestion` as a format list or boolean (normalized to a list).

    `where` prefixes error messages. Raises ValueError.
    """
    if not isinstance(capabilities, dict):
        raise ValueError(f"{where}: 'capabilities' must be a mapping of name: value")
    valid = CAPABILITY_KEYS + DECLARED_ONLY_KEYS
    unknown = sorted(set(capabilities) - set(valid))
    if unknown:
        raise ValueError(
            f"{where}: unknown capability key(s): {', '.join(unknown)}. Valid: {', '.join(valid)}"
        )
    out = {}
    for key, value in capabilities.items():
        if key == "document_ingestion":
            try:
                out[key] = normalize_document_formats(value)
            except ValueError as e:
                raise ValueError(f"{where}: {e}") from e
        elif isinstance(value, bool):
            out[key] = value
        else:
            raise ValueError(f"{where}: capability value for {key} must be true or false")
    return out


@dataclass
class CapabilityEvidence:
    capability: str
    signal: str
    file: str
    line: int
    snippet: str


@dataclass
class CapabilityScanResult:
    capabilities: dict[str, bool]
    evidence: list[CapabilityEvidence] = field(default_factory=list)
    files_scanned: int = 0
    languages_scanned: dict[str, int] = field(default_factory=dict)
    skipped_files: int = 0
