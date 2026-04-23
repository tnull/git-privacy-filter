"""Unit tests for the three hook entry points.

These verify the orchestration shape: collect added lines → scan → report →
return 0-or-1. They mock :mod:`gitshell` so they don't need a real git repo,
and use the :func:`fake_opf_redactor` fixture so they don't load opf.
"""

from __future__ import annotations

import io
from unittest.mock import patch

import pytest

from git_privacy_filter import hook
from git_privacy_filter.gitshell import AddedLine

from tests.conftest import FakeOpfRedactor, FakeOpfSpan


def test_run_scan_returns_zero_when_staged_diff_is_clean(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    fake_opf_redactor.spans = []
    with patch(
        "git_privacy_filter.gitshell.staged_added_lines",
        return_value=[AddedLine(path="a", line_no=1, text="clean line")],
    ):
        assert hook.run_scan() == 0


def test_run_scan_returns_one_when_staged_diff_has_any_finding(
    fake_opf_redactor: FakeOpfRedactor,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_opf_redactor.spans = [
        FakeOpfSpan(
            label="secret",
            start=0,
            end=5,
            text="AKIA*",
            placeholder="<SECRET>",
        )
    ]
    with patch(
        "git_privacy_filter.gitshell.staged_added_lines",
        return_value=[AddedLine(path="k.env", line_no=1, text="AKIA*extra")],
    ):
        exit_code = hook.run_scan()
    assert exit_code == 1
    # The report is routed to stderr; confirm the path:line:col made it there.
    assert "k.env:1:1" in capsys.readouterr().err


def test_run_precommit_has_identical_semantics_to_run_scan(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """precommit is scan under a different name until the two ever diverge."""
    fake_opf_redactor.spans = []
    with patch(
        "git_privacy_filter.gitshell.staged_added_lines",
        return_value=[AddedLine(path="a", line_no=1, text="clean")],
    ):
        assert hook.run_precommit() == 0


def test_run_prepush_scans_the_range_from_remote_to_local_sha(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    fake_opf_redactor.spans = []
    stdin = io.StringIO("refs/heads/main abc123 refs/heads/main def456\n")
    with patch(
        "git_privacy_filter.gitshell.pushed_added_lines",
        return_value=[],
    ) as mock_pushed:
        hook.run_prepush(stdin=stdin)
    mock_pushed.assert_called_once_with("def456..abc123")


def test_run_prepush_scans_every_commit_reachable_from_local_when_branch_is_new(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """A zero remote_sha signals a brand-new branch — scan the full history."""
    fake_opf_redactor.spans = []
    stdin = io.StringIO(
        "refs/heads/feature abc123 refs/heads/feature " + "0" * 40 + "\n"
    )
    with patch(
        "git_privacy_filter.gitshell.pushed_added_lines",
        return_value=[],
    ) as mock_pushed:
        hook.run_prepush(stdin=stdin)
    mock_pushed.assert_called_once_with("abc123")


def test_run_prepush_skips_branch_deletions(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """A zero local_sha is a deletion — nothing is being added, skip it."""
    fake_opf_redactor.spans = []
    stdin = io.StringIO("refs/heads/old " + "0" * 40 + " refs/heads/old def456\n")
    with patch(
        "git_privacy_filter.gitshell.pushed_added_lines",
        return_value=[],
    ) as mock_pushed:
        assert hook.run_prepush(stdin=stdin) == 0
    mock_pushed.assert_not_called()
