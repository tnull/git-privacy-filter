"""Tests for the finding renderer.

Rendering is intentionally thin, so the tests are too; the goal is to pin
the format editors/CI consumers parse (``path:line:col``) and to pin the
security-relevant choice that we DO NOT print the matched credential text.
"""

from __future__ import annotations

import io

from git_privacy_filter.report import render_findings
from git_privacy_filter.scan import Finding, Span


def _finding(
    path: str,
    line: int,
    col: int,
    label: str,
    text: str = "AKIAIOSFODNN7EXAMPLE",
    placeholder: str = "<SECRET>",
) -> Finding:
    return Finding(
        path=path,
        line_no=line,
        col=col,
        span=Span(label=label, start=0, end=0, text=text, placeholder=placeholder),
    )


def test_empty_findings_produces_no_output() -> None:
    out = io.StringIO()
    render_findings([], out=out)
    assert out.getvalue() == ""


def test_finding_line_follows_editor_friendly_path_line_col_format() -> None:
    out = io.StringIO()
    render_findings([_finding("secrets.env", 3, 7, "secret")], out=out)
    assert "secrets.env:3:7" in out.getvalue()
    assert "[secret]" in out.getvalue()


def test_report_never_prints_the_matched_secret_text() -> None:
    """Regression guard: the whole point is to NOT echo credentials back to
    the user's terminal (and by extension to logs, CI consoles, etc.).
    """
    out = io.StringIO()
    render_findings(
        [
            _finding(
                "k.env",
                1,
                1,
                "secret",
                text="AKIAIOSFODNN7EXAMPLEKEY",
                placeholder="<SECRET>",
            )
        ],
        out=out,
    )
    assert "AKIAIOSFODNN7EXAMPLEKEY" not in out.getvalue()


def test_report_counts_unique_files_correctly() -> None:
    """Three findings across two files show "across 2 file(s)"."""
    out = io.StringIO()
    render_findings(
        [
            _finding("a", 1, 1, "secret"),
            _finding("a", 2, 1, "private_email"),
            _finding("b", 9, 3, "secret"),
        ],
        out=out,
    )
    assert "3 sensitive span(s)" in out.getvalue()
    assert "across 2 file(s)" in out.getvalue()


def test_report_mentions_the_escape_hatches() -> None:
    out = io.StringIO()
    render_findings([_finding("x", 1, 1, "secret")], out=out)
    text = out.getvalue()
    assert "git-privacy-filter: allow" in text
    assert ".git-privacy-filter.toml" in text
    assert "--no-verify" in text
