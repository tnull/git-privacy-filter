"""Parse inline allow-markers and apply them to findings.

Users annotate lines they've deliberately chosen to let through with::

    some_secret_looking_thing  # git-privacy-filter: allow
    other_secret  # git-privacy-filter: allow secret,private_email
    # git-privacy-filter: allow-next-line private_email
    bob@example.com

The comment prefix (``#``, ``//``, ``--``, ``;``, ``/*``) doesn't matter —
we match on the ``git-privacy-filter:`` token itself, not on the comment
syntax — so the marker works in Python, Go, Rust, SQL, shell, etc.

An optional comma-separated category list narrows the allowance (``allow
secret`` lets secrets through but still blocks emails on that line). No
category list means "allow all categories on that line".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from git_privacy_filter.gitshell import AddedLine
from git_privacy_filter.scan import Finding

__all__ = [
    "InlineAllowance",
    "drop_allowed_findings",
    "extract_allowances",
]


@dataclass(frozen=True)
class InlineAllowance:
    """One inline marker, already resolved to the line it applies to.

    An empty ``categories`` frozenset means "any category"; a non-empty one
    restricts the allowance to the listed labels.
    """

    line_no: int
    categories: frozenset[str]


_MARKER_RE = re.compile(
    r"git-privacy-filter:\s*(?P<variant>allow-next-line|allow)"
    r"(?:\s+(?P<cats>[\w,\s_]+))?",
)


def extract_allowances(
    lines: list[AddedLine],
) -> dict[str, list[InlineAllowance]]:
    """Scan every added line for markers; return them grouped by file path."""
    grouped: dict[str, list[AddedLine]] = {}
    for ln in lines:
        grouped.setdefault(ln.path, []).append(ln)

    out: dict[str, list[InlineAllowance]] = {}
    for path, file_lines in grouped.items():
        out[path] = []
        for ln in file_lines:
            parsed = _parse_marker(ln.text)
            if parsed is None:
                continue
            variant, categories = parsed
            target_line = ln.line_no + 1 if variant == "allow-next-line" else ln.line_no
            out[path].append(
                InlineAllowance(line_no=target_line, categories=categories)
            )
    return out


def drop_allowed_findings(
    findings: list[Finding], allowances: dict[str, list[InlineAllowance]]
) -> list[Finding]:
    """Filter ``findings``, dropping any whose (path, line_no, label) is allowed."""
    return [f for f in findings if not _is_allowed(f, allowances.get(f.path, []))]


def _is_allowed(finding: Finding, allowances: list[InlineAllowance]) -> bool:
    for a in allowances:
        if a.line_no != finding.line_no:
            continue
        if not a.categories:  # empty frozenset → "all categories"
            return True
        if finding.span.label in a.categories:
            return True
    return False


def _parse_marker(
    text: str,
) -> tuple[Literal["allow", "allow-next-line"], frozenset[str]] | None:
    match = _MARKER_RE.search(text)
    if match is None:
        return None
    variant = match.group("variant")
    raw_cats = match.group("cats") or ""
    cats = frozenset(c.strip() for c in raw_cats.split(",") if c.strip())
    # mypy literal narrowing
    assert variant in ("allow", "allow-next-line")
    return variant, cats  # type: ignore[return-value]
