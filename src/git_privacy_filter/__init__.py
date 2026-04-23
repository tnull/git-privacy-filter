"""git-privacy-filter: opf-powered git hooks for PII / credential detection."""

from __future__ import annotations

import sys

from git_privacy_filter.cli import main as _cli_main

__all__ = ["main"]


def main() -> None:
    """Console-script entry point.

    The ``git-privacy-filter`` console script (see ``[project.scripts]`` in
    ``pyproject.toml``) calls this. Console scripts discard return values, so
    we explicitly ``sys.exit`` with the CLI's intended exit code.
    """
    sys.exit(_cli_main())
