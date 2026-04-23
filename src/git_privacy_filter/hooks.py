"""Install and uninstall our git hooks in the current repo.

Two guarantees we care about:

1. We never clobber a hook we didn't write. Every script we emit carries a
   :data:`_MAGIC_COMMENT` on its second line; ``install`` refuses to overwrite
   any hook that doesn't carry it, and ``uninstall`` only removes hooks that
   do. That way a user's hand-written pre-commit hook is safe from our tool.
2. We honor ``core.hooksPath``. ``git rev-parse --git-path hooks`` resolves
   that config for us, so users with a shared hooks directory (e.g. via
   ``core.hooksPath``) get our hooks there rather than in the default spot.
"""

from __future__ import annotations

import stat
import subprocess
import sys
from pathlib import Path
from typing import TextIO

__all__ = ["install", "uninstall"]

_MAGIC_COMMENT = "# git-privacy-filter-managed: do not edit"

# git-hook name → our CLI subcommand
_HOOKS_TO_MANAGE: dict[str, str] = {
    "pre-commit": "precommit",
    "pre-push": "prepush",
}


def install(cwd: Path | str | None = None, *, out: TextIO | None = None) -> int:
    """Write pre-commit and pre-push hooks into the current repo.

    Returns 0 on success, 1 if any pre-existing foreign hook would be
    clobbered (those are left untouched; the other hook is still installed).
    """
    stream = out if out is not None else sys.stderr
    hooks_dir = _hooks_dir(cwd)
    hooks_dir.mkdir(parents=True, exist_ok=True)

    foreign_encountered = False
    for hook_name, subcommand in _HOOKS_TO_MANAGE.items():
        path = hooks_dir / hook_name
        if path.exists() and not _is_ours(path):
            print(
                f"git-privacy-filter: refusing to overwrite foreign hook at {path}; "
                "move or remove it and re-run `git-privacy-filter install`.",
                file=stream,
            )
            foreign_encountered = True
            continue
        path.write_text(_hook_script(subcommand))
        _chmod_executable(path)
        print(f"git-privacy-filter: installed {path}", file=stream)
    return 1 if foreign_encountered else 0


def uninstall(cwd: Path | str | None = None, *, out: TextIO | None = None) -> int:
    """Remove hooks we installed. Leaves foreign hooks untouched.

    Always returns 0 — removing a hook we didn't install isn't an error, it
    just means there was nothing to undo.
    """
    stream = out if out is not None else sys.stderr
    hooks_dir = _hooks_dir(cwd)
    for hook_name in _HOOKS_TO_MANAGE:
        path = hooks_dir / hook_name
        if not path.exists() or not _is_ours(path):
            continue
        path.unlink()
        print(f"git-privacy-filter: removed {path}", file=stream)
    return 0


def _hook_script(subcommand: str) -> str:
    # exec preserves stdin, which matters for pre-push (git feeds refs on it).
    return f"""#!/bin/sh
{_MAGIC_COMMENT}
exec git-privacy-filter {subcommand} "$@"
"""


def _is_ours(path: Path) -> bool:
    try:
        content = path.read_text(errors="replace")
    except OSError:
        return False
    return _MAGIC_COMMENT in content


def _chmod_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _hooks_dir(cwd: Path | str | None) -> Path:
    """Resolve the effective hooks dir — respects ``core.hooksPath``."""
    result = subprocess.run(
        ["git", "rev-parse", "--git-path", "hooks"],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )
    path = Path(result.stdout.strip())
    if path.is_absolute():
        return path
    base = Path(cwd) if cwd is not None else Path.cwd()
    return (base / path).resolve()
