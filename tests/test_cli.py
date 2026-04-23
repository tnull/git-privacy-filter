"""Smoke tests for the CLI dispatch layer.

Verifies the subcommand surface and that each one either routes to the
correct implementation (scan/precommit/prepush) or prints the expected stub
(install/uninstall/doctor, until they're implemented in later commits).
"""

from __future__ import annotations

import argparse
from typing import Callable
from unittest.mock import patch

import pytest

from git_privacy_filter.cli import build_parser, main

SUBCOMMANDS = ("scan", "precommit", "prepush", "install", "uninstall", "doctor")
WIRED_SUBCOMMANDS: tuple[tuple[str, str], ...] = (
    ("scan", "git_privacy_filter.hook.run_scan"),
    ("precommit", "git_privacy_filter.hook.run_precommit"),
    ("prepush", "git_privacy_filter.hook.run_prepush"),
    ("install", "git_privacy_filter.hooks.install"),
    ("uninstall", "git_privacy_filter.hooks.uninstall"),
    ("doctor", "git_privacy_filter.doctor.doctor"),
)


def test_parser_exposes_all_subcommands() -> None:
    parser = build_parser()
    subparsers_action = next(
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    )
    assert set(subparsers_action.choices) == set(SUBCOMMANDS)


@pytest.mark.parametrize("cmd,target", WIRED_SUBCOMMANDS)
def test_wired_subcommand_dispatches_to_hook_module(
    cmd: str,
    target: str,
) -> None:
    """Dispatch-only test: the CLI must call the right hook entry point and
    propagate its return value. Behavior of the hook is covered elsewhere.
    """
    called: list[Callable[..., int]] = []

    def _fake(*args: object, **kwargs: object) -> int:
        called.append(_fake)
        return 42

    with patch(target, _fake):
        exit_code = main([cmd])
    assert exit_code == 42
    assert len(called) == 1


def test_no_subcommand_errors_out() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main([])
    # argparse exits 2 when required args are missing.
    assert excinfo.value.code == 2


def test_prepush_accepts_gits_positional_remote_name_and_url() -> None:
    """Regression: git invokes the pre-push hook as
    `<hook> <remote-name> <remote-url>`, feeding the per-ref info on stdin.
    Our subparser must accept those two positionals or argparse rejects the
    whole push with exit code 2 before hook.run_prepush() even runs.
    """
    called_with: list[object] = []

    def _fake(*args: object, **kwargs: object) -> int:
        called_with.append((args, kwargs))
        return 0

    with patch("git_privacy_filter.hook.run_prepush", _fake):
        exit_code = main(
            ["prepush", "origin", "git@github.com:tnull/git-privacy-filter.git"]
        )
    assert exit_code == 0
    assert len(called_with) == 1
