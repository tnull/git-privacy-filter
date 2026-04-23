"""Shell out to ``git`` and parse unified diffs.

Only added-line content matters to the scanner — pre-existing context and
deleted lines are uninteresting because they either already exist in history
or are leaving it. We use ``-U0`` so the output contains *only* the added (or
deleted) lines of each hunk, which keeps the text we feed opf scoped to what
the commit actually introduces.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

__all__ = [
    "AddedLine",
    "parse_unified_diff",
    "staged_added_lines",
    "pushed_added_lines",
    "repo_root",
]


@dataclass(frozen=True, slots=True)
class AddedLine:
    """One line newly introduced by the current diff.

    ``line_no`` is 1-based and refers to the post-change file. ``text`` is
    the line content without the diff's leading ``+`` marker and without a
    trailing newline.
    """

    path: str
    line_no: int
    text: str


# Matches the ``@@ -L[,n] +M[,k] @@`` hunk header; captures M (the starting
# line in the post-change file). Shorthand ``+M`` without ``,k`` is valid and
# means "1 line", which we don't need to record since we only track the
# starting line number and increment per ``+`` we emit.
_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def parse_unified_diff(patch: str) -> Iterator[AddedLine]:
    """Walk a unified-diff body and yield each added line.

    Robust against interleaved ``diff --git`` / ``index`` / binary-files lines
    (those are simply ignored). Deletions, context, and metadata never yield.
    """
    current_path: str | None = None
    new_line_no = 0

    for raw in patch.splitlines():
        if raw.startswith("+++ "):
            current_path = _strip_diff_prefix(raw[4:])
            continue
        if raw.startswith("--- "):
            continue
        if raw.startswith("@@"):
            match = _HUNK_HEADER_RE.match(raw)
            if match is None:
                continue
            new_line_no = int(match.group(1))
            continue
        if raw.startswith("+"):
            yield AddedLine(
                path=current_path or "<unknown>",
                line_no=new_line_no,
                text=raw[1:],
            )
            new_line_no += 1


def staged_added_lines(cwd: Path | str | None = None) -> list[AddedLine]:
    """Added lines in the current staged diff (``git diff --cached``)."""
    patch = _run_git(
        ["diff", "--cached", "-U0", "--diff-filter=ACMR", "--no-color"],
        cwd=cwd,
    )
    return list(parse_unified_diff(patch))


def pushed_added_lines(
    range_spec: str, cwd: Path | str | None = None
) -> list[AddedLine]:
    """Added lines across every commit in ``range_spec`` (e.g. ``origin/main..HEAD``)."""
    patch = _run_git(
        [
            "log",
            "-p",
            "--reverse",
            "-U0",
            "--diff-filter=ACMR",
            "--no-color",
            range_spec,
        ],
        cwd=cwd,
    )
    return list(parse_unified_diff(patch))


def repo_root(cwd: Path | str | None = None) -> Path:
    """Absolute path to the current repo's top-level directory."""
    out = _run_git(["rev-parse", "--show-toplevel"], cwd=cwd).strip()
    return Path(out)


def _run_git(args: Iterable[str], cwd: Path | str | None) -> str:
    """Invoke git with the given args and return stdout as a string."""
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def _strip_diff_prefix(path: str) -> str:
    """Drop git's ``a/`` / ``b/`` prefix from a diff header path.

    ``/dev/null`` is passed through unchanged — callers that care about
    "really exists" should compare against ``"/dev/null"``.
    """
    if path.startswith(("a/", "b/")):
        return path[2:]
    return path
