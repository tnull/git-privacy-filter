"""Smoke tests for the CLI dispatch layer.

Verifies the subcommand surface without touching opf. Each stub is expected
to print ``unimplemented: <name>`` on stderr and exit 0 for now; these
assertions will tighten as the real implementations land.
"""

from __future__ import annotations

import argparse

import pytest

from git_privacy_filter.cli import build_parser, main

SUBCOMMANDS = ("scan", "precommit", "prepush", "install", "uninstall", "doctor")


def test_parser_exposes_all_subcommands() -> None:
    parser = build_parser()
    subparsers_action = next(
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    )
    assert set(subparsers_action.choices) == set(SUBCOMMANDS)


@pytest.mark.parametrize("cmd", SUBCOMMANDS)
def test_each_subcommand_is_a_stub_returning_zero(
    cmd: str, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = main([cmd])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert f"unimplemented: {cmd}" in captured.err


def test_no_subcommand_errors_out() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main([])
    # argparse exits 2 when required args are missing.
    assert excinfo.value.code == 2
