"""Command-line interface for git-privacy-filter.

Subcommand dispatch is here; the subcommands themselves are implemented in
their own modules and wired in as implementations land. For now each one
prints `unimplemented: <name>` on stderr and exits 0 — enough to prove the
dispatch shape without committing to behavior we haven't built yet.
"""

from __future__ import annotations

import argparse
import sys


def _cmd_scan(_args: argparse.Namespace) -> int:
    from git_privacy_filter.hook import run_scan

    return run_scan()


def _cmd_precommit(_args: argparse.Namespace) -> int:
    from git_privacy_filter.hook import run_precommit

    return run_precommit()


def _cmd_prepush(_args: argparse.Namespace) -> int:
    from git_privacy_filter.hook import run_prepush

    return run_prepush()


def _cmd_install(_args: argparse.Namespace) -> int:
    from git_privacy_filter.hooks import install

    return install()


def _cmd_uninstall(_args: argparse.Namespace) -> int:
    from git_privacy_filter.hooks import uninstall

    return uninstall()


def _cmd_doctor(_args: argparse.Namespace) -> int:
    print("unimplemented: doctor", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="git-privacy-filter",
        description=(
            "Detect PII and credentials in staged git changes using "
            "OpenAI's privacy-filter (opf) model."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser(
        "scan",
        help="Scan the current staged diff and report findings.",
    )
    p.set_defaults(func=_cmd_scan)

    p = sub.add_parser(
        "precommit",
        help="Pre-commit hook entrypoint: scan staged changes, exit non-zero on findings.",
    )
    p.set_defaults(func=_cmd_precommit)

    p = sub.add_parser(
        "prepush",
        help="Pre-push hook entrypoint: scan commits about to be pushed.",
    )
    p.set_defaults(func=_cmd_prepush)

    p = sub.add_parser(
        "install",
        help="Install the pre-commit and pre-push hooks into the current repo.",
    )
    p.set_defaults(func=_cmd_install)

    p = sub.add_parser(
        "uninstall",
        help="Remove our hooks from the current repo. Foreign hooks are left alone.",
    )
    p.set_defaults(func=_cmd_uninstall)

    p = sub.add_parser(
        "doctor",
        help="Preflight check: verify opf is installed and the model is cached.",
    )
    p.set_defaults(func=_cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
