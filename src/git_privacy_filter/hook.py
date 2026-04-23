"""End-to-end orchestration: gather changes, scan, filter, report.

All three entry points follow the same pipeline:

    added lines ─→ (1) drop allowlisted paths
                 ─→ (2) run detector
                 ─→ (3) drop disabled categories
                 ─→ (4) drop inline-allowed findings
                 ─→ render + exit code

Stage 1 is before the detector so we don't pay the ML cost on files we'd
just discard anyway. Stages 3 and 4 are after because they depend on what
the detector actually returned.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TextIO

from git_privacy_filter import config as config_mod
from git_privacy_filter import gitshell, inline, scan
from git_privacy_filter.gitshell import AddedLine
from git_privacy_filter.report import render_findings
from git_privacy_filter.scan import Finding

__all__ = ["run_scan", "run_precommit", "run_prepush"]

_ZERO_SHA = "0" * 40  # git pre-push sentinel for "no existing remote ref"


def run_scan() -> int:
    """Scan currently staged changes and report; exit 1 on any findings."""
    added = gitshell.staged_added_lines()
    findings = _scan_and_filter(added, repo_root=gitshell.repo_root())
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
    repo_root = gitshell.repo_root()
    findings: list[Finding] = []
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
        added = gitshell.pushed_added_lines(range_spec)
        findings.extend(_scan_and_filter(added, repo_root=repo_root))
    render_findings(findings)
    return 1 if findings else 0


def _scan_and_filter(added: list[AddedLine], *, repo_root: Path) -> list[Finding]:
    """Apply the full filter pipeline (stages 1-4) to a bundle of added lines."""
    cfg = config_mod.load_config(repo_root)

    # (1) Path allowlist — drop allowlisted files before paying the ML cost.
    added = [ln for ln in added if not cfg.path_allowed(ln.path)]

    # (2) Detector.
    findings = scan.scan_added_lines(added)

    # (3) Category enable/disable.
    findings = [f for f in findings if cfg.category_enabled(f.span.label)]

    # (4) Inline markers — parsed from the same added lines the detector saw.
    allowances = inline.extract_allowances(added)
    findings = inline.drop_allowed_findings(findings, allowances)

    return findings
