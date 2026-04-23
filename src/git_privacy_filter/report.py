"""Render findings to a human-readable stream.

Kept intentionally minimal: one line per finding, editor-friendly
``path:line:col`` prefix, category label in brackets. We print the opf
category but *not* the matched text — re-printing a credential the user just
asked us to block would be a perverse design.
"""

from __future__ import annotations

import sys
from typing import TextIO

from git_privacy_filter.scan import Finding

__all__ = ["render_findings"]


def render_findings(findings: list[Finding], *, out: TextIO | None = None) -> None:
    """Write a report for ``findings`` to ``out`` (stderr by default).

    Silent when ``findings`` is empty — a clean commit should not make noise.
    """
    if not findings:
        return
    stream = out if out is not None else sys.stderr
    paths = {f.path for f in findings}
    print(
        f"git-privacy-filter: blocked — {len(findings)} sensitive span(s) "
        f"across {len(paths)} file(s):",
        file=stream,
    )
    print("", file=stream)
    for f in findings:
        print(
            f"  {f.path}:{f.line_no}:{f.col}  [{f.span.label}]",
            file=stream,
        )
    print("", file=stream)
    print("To proceed:", file=stream)
    print(
        "  - remove the sensitive content, or",
        file=stream,
    )
    print(
        "  - add `# git-privacy-filter: allow` on the line, or",
        file=stream,
    )
    print(
        "  - set an allowlist in `.git-privacy-filter.toml`, or",
        file=stream,
    )
    print(
        "  - as a last resort: `git commit --no-verify` (bypasses ALL hooks).",
        file=stream,
    )
