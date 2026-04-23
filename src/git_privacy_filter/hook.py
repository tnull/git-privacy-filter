"""End-to-end orchestration: gather changes, scan, report, return exit code.

The three entry points here (:func:`run_scan`, :func:`run_precommit`,
:func:`run_prepush`) all follow the same shape — collect added lines, feed
them to :func:`scan.scan_added_lines`, render the report, and exit ``1`` if
there are findings. They differ only in where the added lines come from
(staged diff vs push range).
"""

from __future__ import annotations

import sys
from typing import TextIO

from git_privacy_filter import gitshell, scan
from git_privacy_filter.report import render_findings

__all__ = ["run_scan", "run_precommit", "run_prepush"]

_ZERO_SHA = "0" * 40  # git pre-push sentinel for "no existing remote ref"


def run_scan() -> int:
    """Scan currently staged changes and report; exit 1 on any findings."""
    findings = scan.scan_added_lines(gitshell.staged_added_lines())
    render_findings(findings)
    return 1 if findings else 0


def run_precommit() -> int:
    """Pre-commit hook entrypoint — identical semantics to :func:`run_scan`."""
    return run_scan()


def run_prepush(stdin: TextIO | None = None) -> int:
    """Pre-push hook entrypoint.

    Git feeds one line per ref being pushed on stdin, formatted as::

        <local_ref> <local_sha> <remote_ref> <remote_sha>

    A ``remote_sha`` of 40 zeros means the branch is new on the remote; we
    then scan every commit reachable from ``local_sha``. Otherwise we scan
    the range ``remote_sha..local_sha`` — the exact set of commits that this
    push would introduce.
    """
    stream = stdin if stdin is not None else sys.stdin
    findings: list[scan.Finding] = []
    for raw in stream:
        parts = raw.split()
        if len(parts) < 4:
            continue
        _, local_sha, _, remote_sha = parts[:4]
        if local_sha == _ZERO_SHA:
            # Branch deletion push — nothing being added, nothing to scan.
            continue
        range_spec = (
            local_sha if remote_sha == _ZERO_SHA else f"{remote_sha}..{local_sha}"
        )
        findings.extend(scan.scan_added_lines(gitshell.pushed_added_lines(range_spec)))
    render_findings(findings)
    return 1 if findings else 0
