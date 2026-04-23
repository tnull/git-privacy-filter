"""Tests for inline ``# git-privacy-filter: allow`` markers."""

from __future__ import annotations

from git_privacy_filter.gitshell import AddedLine
from git_privacy_filter.inline import (
    InlineAllowance,
    drop_allowed_findings,
    extract_allowances,
)
from git_privacy_filter.scan import Finding, Span


def _span(label: str = "secret", text: str = "AKIA...") -> Span:
    return Span(label=label, start=0, end=0, text=text, placeholder="<X>")


def _finding(path: str, line: int, label: str = "secret") -> Finding:
    return Finding(path=path, line_no=line, col=1, span=_span(label=label))


def test_bare_allow_marker_yields_an_all_category_allowance() -> None:
    allowances = extract_allowances(
        [
            AddedLine(
                path="app.py",
                line_no=5,
                text="password = 'hunter2'  # git-privacy-filter: allow",
            )
        ]
    )
    assert allowances["app.py"] == [InlineAllowance(line_no=5, categories=frozenset())]


def test_category_scoped_allow_restricts_to_named_labels() -> None:
    allowances = extract_allowances(
        [
            AddedLine(
                path="app.py",
                line_no=5,
                text="# git-privacy-filter: allow secret,private_email",
            )
        ]
    )
    assert allowances["app.py"] == [
        InlineAllowance(
            line_no=5,
            categories=frozenset({"secret", "private_email"}),
        )
    ]


def test_allow_next_line_targets_the_following_line() -> None:
    allowances = extract_allowances(
        [
            AddedLine(
                path="app.py",
                line_no=9,
                text="# git-privacy-filter: allow-next-line",
            ),
            AddedLine(
                path="app.py",
                line_no=10,
                text="email = 'bob@example.com'",
            ),
        ]
    )
    assert allowances["app.py"] == [InlineAllowance(line_no=10, categories=frozenset())]


def test_non_hash_comment_prefix_still_matches() -> None:
    """Rust, Go, Java: //. SQL: --. Shell: #. We match on the token, not the prefix."""
    cases = [
        "// git-privacy-filter: allow",
        "-- git-privacy-filter: allow",
        "; git-privacy-filter: allow",
        "/* git-privacy-filter: allow */",
    ]
    for i, text in enumerate(cases):
        allowances = extract_allowances([AddedLine(path=f"f{i}", line_no=1, text=text)])
        assert allowances[f"f{i}"], f"no allowance parsed from: {text!r}"


def test_line_without_marker_produces_no_allowance() -> None:
    allowances = extract_allowances([AddedLine(path="f", line_no=1, text="plain code")])
    assert allowances["f"] == []


def test_drop_allowed_findings_removes_only_matching_line_and_label() -> None:
    findings = [
        _finding("app.py", line=5, label="secret"),
        _finding("app.py", line=5, label="private_email"),
        _finding("app.py", line=6, label="secret"),
    ]
    allowances = {
        "app.py": [
            # allow only "secret" on line 5; email on line 5 and secret on line 6
            # must still block.
            InlineAllowance(line_no=5, categories=frozenset({"secret"})),
        ]
    }

    kept = drop_allowed_findings(findings, allowances)

    assert [(f.line_no, f.span.label) for f in kept] == [
        (5, "private_email"),
        (6, "secret"),
    ]


def test_bare_allow_drops_all_categories_on_that_line() -> None:
    findings = [
        _finding("f", line=3, label="secret"),
        _finding("f", line=3, label="private_email"),
    ]
    allowances = {"f": [InlineAllowance(line_no=3, categories=frozenset())]}

    assert drop_allowed_findings(findings, allowances) == []


def test_allowance_on_a_different_file_does_not_apply() -> None:
    """Path-scoped: an allowance in ``a.py`` can't silence a finding in ``b.py``."""
    findings = [_finding("b.py", line=1, label="secret")]
    allowances = {"a.py": [InlineAllowance(line_no=1, categories=frozenset())]}

    assert drop_allowed_findings(findings, allowances) == findings
