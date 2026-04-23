"""Tests for the git diff parser.

Split roughly in two:

1. :func:`parse_unified_diff` is tested against hand-crafted patches so we pin
   parser behavior independently of git's output formatting.
2. :func:`staged_added_lines` and :func:`pushed_added_lines` are tested
   against a real temporary git repo so we catch real formatting drift.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from git_privacy_filter.gitshell import (
    AddedLine,
    parse_unified_diff,
    pushed_added_lines,
    repo_root,
    staged_added_lines,
)


# ---------------------------------------------------------------------------
# parse_unified_diff — pure-string tests
# ---------------------------------------------------------------------------


def test_parser_yields_every_added_line_with_increasing_line_numbers() -> None:
    patch = (
        "diff --git a/secrets.env b/secrets.env\n"
        "new file mode 100644\n"
        "index 0000000..abcdef0\n"
        "--- /dev/null\n"
        "+++ b/secrets.env\n"
        "@@ -0,0 +1,3 @@\n"
        "+AWS_KEY=abc\n"
        "+SAFE=true\n"
        "+EMAIL=a@example.com\n"
    )

    assert list(parse_unified_diff(patch)) == [
        AddedLine(path="secrets.env", line_no=1, text="AWS_KEY=abc"),
        AddedLine(path="secrets.env", line_no=2, text="SAFE=true"),
        AddedLine(path="secrets.env", line_no=3, text="EMAIL=a@example.com"),
    ]


def test_parser_ignores_deletions_and_context() -> None:
    patch = (
        "--- a/config.yaml\n"
        "+++ b/config.yaml\n"
        "@@ -1,3 +1,3 @@\n"
        "-old_key=removed\n"
        "+new_key=kept\n"
        " unchanged_line=context\n"
    )

    assert list(parse_unified_diff(patch)) == [
        AddedLine(path="config.yaml", line_no=1, text="new_key=kept"),
    ]


def test_parser_tracks_line_numbers_across_multiple_hunks() -> None:
    patch = (
        "--- a/file.txt\n"
        "+++ b/file.txt\n"
        "@@ -10,0 +11 @@\n"
        "+inserted-at-11\n"
        "@@ -20,0 +22 @@\n"
        "+inserted-at-22\n"
    )

    assert list(parse_unified_diff(patch)) == [
        AddedLine(path="file.txt", line_no=11, text="inserted-at-11"),
        AddedLine(path="file.txt", line_no=22, text="inserted-at-22"),
    ]


def test_parser_separates_multiple_files_in_one_patch() -> None:
    patch = (
        "+++ b/first.py\n"
        "@@ -0,0 +1 @@\n"
        "+FIRST\n"
        "+++ b/second.py\n"
        "@@ -0,0 +1 @@\n"
        "+SECOND\n"
    )

    assert list(parse_unified_diff(patch)) == [
        AddedLine(path="first.py", line_no=1, text="FIRST"),
        AddedLine(path="second.py", line_no=1, text="SECOND"),
    ]


def test_parser_preserves_content_lines_that_start_with_plus() -> None:
    """A content line like ``+++found`` must not be confused with the header ``+++ b/…``."""
    patch = (
        "+++ b/manifest.txt\n"
        "@@ -0,0 +1 @@\n"
        "++++something\n"  # diff marker '+' + content '+++something'
    )

    assert list(parse_unified_diff(patch)) == [
        AddedLine(path="manifest.txt", line_no=1, text="+++something"),
    ]


def test_parser_handles_empty_added_line() -> None:
    patch = "+++ b/file\n@@ -0,0 +1,2 @@\n+\n+content\n"

    assert list(parse_unified_diff(patch)) == [
        AddedLine(path="file", line_no=1, text=""),
        AddedLine(path="file", line_no=2, text="content"),
    ]


def test_parser_returns_nothing_for_empty_input() -> None:
    assert list(parse_unified_diff("")) == []


# ---------------------------------------------------------------------------
# staged_added_lines / pushed_added_lines — tmp-repo tests
# ---------------------------------------------------------------------------


@pytest.fixture
def tmp_git_repo(tmp_path: Path) -> Path:
    """A fresh git repo seeded with one empty commit."""
    for args in (
        ("init", "-q", "-b", "main"),
        ("config", "user.name", "Test"),
        ("config", "user.email", "t@example.com"),
        ("config", "commit.gpgsign", "false"),
        ("commit", "-q", "--allow-empty", "-m", "init"),
    ):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    return tmp_path


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True)


def test_staged_added_lines_for_a_newly_added_file(tmp_git_repo: Path) -> None:
    (tmp_git_repo / "secrets.env").write_text(
        "AWS_KEY=abc\nSAFE=true\nEMAIL=a@example.com\n"
    )
    _git(tmp_git_repo, "add", "secrets.env")

    assert staged_added_lines(cwd=tmp_git_repo) == [
        AddedLine(path="secrets.env", line_no=1, text="AWS_KEY=abc"),
        AddedLine(path="secrets.env", line_no=2, text="SAFE=true"),
        AddedLine(path="secrets.env", line_no=3, text="EMAIL=a@example.com"),
    ]


def test_staged_added_lines_only_reports_added_lines_in_a_modification(
    tmp_git_repo: Path,
) -> None:
    """Edits to an existing file yield only the new lines, not the old ones."""
    (tmp_git_repo / "app.py").write_text("print(1)\nprint(2)\nprint(3)\n")
    _git(tmp_git_repo, "add", "app.py")
    _git(tmp_git_repo, "commit", "-q", "-m", "seed")

    (tmp_git_repo / "app.py").write_text("print(1)\nprint(2000)\nprint(3)\n")
    _git(tmp_git_repo, "add", "app.py")

    assert staged_added_lines(cwd=tmp_git_repo) == [
        AddedLine(path="app.py", line_no=2, text="print(2000)"),
    ]


def test_staged_added_lines_is_empty_when_nothing_staged(tmp_git_repo: Path) -> None:
    assert staged_added_lines(cwd=tmp_git_repo) == []


def test_pushed_added_lines_walks_every_commit_in_the_range(
    tmp_git_repo: Path,
) -> None:
    """Two sequential commits on a branch show up as their union of added lines."""
    _git(tmp_git_repo, "checkout", "-q", "-b", "feature")

    (tmp_git_repo / "a.txt").write_text("one\n")
    _git(tmp_git_repo, "add", "a.txt")
    _git(tmp_git_repo, "commit", "-q", "-m", "c1")

    (tmp_git_repo / "b.txt").write_text("two\n")
    _git(tmp_git_repo, "add", "b.txt")
    _git(tmp_git_repo, "commit", "-q", "-m", "c2")

    lines = pushed_added_lines("main..feature", cwd=tmp_git_repo)

    assert lines == [
        AddedLine(path="a.txt", line_no=1, text="one"),
        AddedLine(path="b.txt", line_no=1, text="two"),
    ]


def test_repo_root_resolves_to_the_absolute_repo_path(tmp_git_repo: Path) -> None:
    assert repo_root(cwd=tmp_git_repo).resolve() == tmp_git_repo.resolve()
