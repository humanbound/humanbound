# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""Parser for the --capabilities flag value.

Accepted syntax:
    tools=on,memory=off
    tools=true,memory=false
    tools                    (bare key implies on)
    tools=1,memory=0
    all=off,tools=on         (left-to-right merge; all=on/off shorthand)
    document_ingestion=on    (declared-only keys: never set by `all`)
    document_ingestion=pdf,docx   (document formats; on = every format, off = none)
    web_fetch=on             (declared-only: the agent fetches web pages)
"""

from __future__ import annotations

from humanbound_cli.extractors.capabilities import (
    CAPABILITY_KEYS,
    DECLARED_ONLY_KEYS,
    DOCUMENT_FORMATS,
    normalize_document_formats,
)

_TRUE = {"on", "true", "1", "yes"}
_FALSE = {"off", "false", "0", "no"}
_VALID_KEYS = set(CAPABILITY_KEYS) | set(DECLARED_ONLY_KEYS) | {"all"}


def parse_capabilities_spec(spec: str) -> dict[str, bool | list[str]]:
    """Parse a --capabilities value into a dict of {capability: value}.

    Values are booleans, except `document_ingestion`, which is a list of document formats:
    `on` is every format, `off` is `[]`, and `pdf,docx` names formats: a bare format after
    `document_ingestion=<format>` continues that list (formats never clash with capability keys).

    Raises ValueError on unknown keys, unparseable values, or empty spec.
    For 'all=on/off', expands to the four CAPABILITY_KEYS only. Pairs apply
    left-to-right; later pairs override earlier ones.
    """
    if not spec or not spec.strip():
        raise ValueError("--capabilities requires at least one key=value pair")

    result: dict[str, bool | list[str]] = {}
    formats_open = False  # the previous item was document_ingestion=<format> (or a format)

    for raw in spec.split(","):
        item = raw.strip()
        if not item:
            continue
        key, sep, val = item.partition("=")
        key = key.strip().lower()
        val = val.strip().lower() if sep else "on"  # bare key implies on

        if not sep and formats_open and key not in _VALID_KEYS:
            result["document_ingestion"] = normalize_document_formats(
                result["document_ingestion"] + [key]
            )
            continue
        formats_open = False

        if key not in _VALID_KEYS:
            if not sep and key.lstrip(".") in DOCUMENT_FORMATS:
                raise ValueError(
                    f"Document format {key!r} must follow document_ingestion=, "
                    "e.g. document_ingestion=pdf,docx"
                )
            raise ValueError(
                f"Unknown capability: {key!r}. Valid: {', '.join(sorted(_VALID_KEYS))}"
            )

        if key == "document_ingestion":
            if val in _TRUE or val in _FALSE:
                result[key] = normalize_document_formats(val in _TRUE)
            else:
                result[key] = normalize_document_formats([val])
                formats_open = True
            continue

        if val in _TRUE:
            bool_val = True
        elif val in _FALSE:
            bool_val = False
        else:
            raise ValueError(
                f"Unparseable value {val!r} for {key}. "
                f"accepted forms: on/off, true/false, 1/0, yes/no"
            )

        if key == "all":
            for k in CAPABILITY_KEYS:
                result[k] = bool_val
        else:
            result[key] = bool_val

    return result
