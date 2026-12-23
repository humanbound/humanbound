# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2024-2026 Humanbound
"""--capabilities flag parser."""

import pytest

from humanbound_cli.commands._capabilities_flag import parse_capabilities_spec

# ---- value forms ----


@pytest.mark.parametrize(
    "value,expected",
    [
        ("on", True),
        ("ON", True),
        ("true", True),
        ("True", True),
        ("1", True),
        ("yes", True),
        ("YES", True),
        ("off", False),
        ("OFF", False),
        ("false", False),
        ("False", False),
        ("0", False),
        ("no", False),
        ("NO", False),
    ],
)
def test_value_forms(value, expected):
    assert parse_capabilities_spec(f"tools={value}") == {"tools": expected}


def test_bare_key_implies_on():
    assert parse_capabilities_spec("tools") == {"tools": True}


# ---- multi-key, last-wins ----


def test_multiple_keys():
    assert parse_capabilities_spec("tools=on,memory=off") == {"tools": True, "memory": False}


def test_duplicate_key_last_wins():
    assert parse_capabilities_spec("tools=on,tools=off") == {"tools": False}


def test_declared_only_keys_are_accepted_by_name():
    assert parse_capabilities_spec("document_ingestion=on,code_exec") == {
        "document_ingestion": ["text", "pdf", "docx", "xlsx", "pptx"],
        "code_exec": True,
    }


@pytest.mark.parametrize(
    "spec,expected",
    [
        ("document_ingestion=off", []),
        ("document_ingestion", ["text", "pdf", "docx", "xlsx", "pptx"]),
        ("document_ingestion=docx,PDF", ["pdf", "docx"]),
        ("document_ingestion=.pdf,pdf", ["pdf"]),
        ("document_ingestion=text", ["text"]),
        ("document_ingestion=pdf, docx ,", ["pdf", "docx"]),
    ],
)
def test_document_ingestion_takes_formats(spec, expected):
    assert parse_capabilities_spec(spec) == {"document_ingestion": expected}


def test_document_formats_end_at_the_next_key():
    assert parse_capabilities_spec("tools,document_ingestion=pdf,docx,code_exec=on,memory") == {
        "tools": True,
        "document_ingestion": ["pdf", "docx"],
        "code_exec": True,
        "memory": True,
    }


def test_web_fetch_is_a_declared_only_flag():
    assert parse_capabilities_spec("web_fetch=on") == {"web_fetch": True}
    assert parse_capabilities_spec("web_fetch") == {"web_fetch": True}
    assert parse_capabilities_spec("web_fetch=off") == {"web_fetch": False}
    assert "web_fetch" not in parse_capabilities_spec("all=on")


def test_later_document_ingestion_replaces_the_formats():
    assert parse_capabilities_spec("document_ingestion=pdf,docx,document_ingestion=xlsx") == {
        "document_ingestion": ["xlsx"]
    }


@pytest.mark.parametrize("spec", ["document_ingestion=pdf,csv", "document_ingestion=csv"])
def test_document_ingestion_unknown_format_raises(spec):
    with pytest.raises(ValueError, match="Unsupported document format 'csv'"):
        parse_capabilities_spec(spec)


@pytest.mark.parametrize("spec", ["pdf", "tools,pdf", "document_ingestion=on,pdf"])
def test_format_without_document_ingestion_raises(spec):
    with pytest.raises(ValueError, match="must follow document_ingestion="):
        parse_capabilities_spec(spec)


# ---- all=on/off shorthand + left-to-right ----


def test_all_on_sets_all_four():
    # Declared-only keys (document_ingestion, code_exec, web_fetch) are never set by `all`.
    assert parse_capabilities_spec("all=on") == {
        "tools": True,
        "memory": True,
        "inter_agent": True,
        "reasoning_model": True,
    }


def test_all_off_sets_all_four_false():
    assert parse_capabilities_spec("all=off") == {
        "tools": False,
        "memory": False,
        "inter_agent": False,
        "reasoning_model": False,
    }


def test_all_off_then_specific_on_left_to_right():
    assert parse_capabilities_spec("all=off,tools=on") == {
        "tools": True,
        "memory": False,
        "inter_agent": False,
        "reasoning_model": False,
    }


def test_specific_on_then_all_off_left_to_right():
    assert parse_capabilities_spec("tools=on,all=off") == {
        "tools": False,
        "memory": False,
        "inter_agent": False,
        "reasoning_model": False,
    }


# ---- error cases ----


def test_unknown_key_raises():
    with pytest.raises(ValueError, match="Unknown capability"):
        parse_capabilities_spec("tols=on")


def test_unparseable_value_raises():
    with pytest.raises(ValueError, match="accepted forms"):
        parse_capabilities_spec("tools=maybe")


def test_empty_spec_raises():
    with pytest.raises(ValueError, match="at least one"):
        parse_capabilities_spec("")


def test_whitespace_only_raises():
    with pytest.raises(ValueError, match="at least one"):
        parse_capabilities_spec("   ")
