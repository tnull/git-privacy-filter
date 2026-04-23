"""Tests for hook install / uninstall.

These run against real tmp git repos — the logic is tightly coupled to
``git rev-parse`` and to on-disk file permissions, so mocking subprocess out
would remove the part that actually goes wrong in practice.
"""

from __future__ import annotations

import io
import stat
import subprocess
from pathlib import Path

import pytest

from git_privacy_filter.hooks import install, uninstall

_MAGIC = "# git-privacy-filter-managed"


@pytest.fixture
def tmp_git_repo(tmp_path: Path) -> Path:
    for args in (
        ("init", "-q", "-b", "main"),
        ("config", "user.name", "Test"),
        ("config", "user.email", "t@example.com"),
    ):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    return tmp_path


def test_install_creates_both_hooks_marked_executable_with_our_magic_comment(
    tmp_git_repo: Path,
) -> None:
    assert install(cwd=tmp_git_repo) == 0

    hooks = tmp_git_repo / ".git" / "hooks"
    for name in ("pre-commit", "pre-push"):
        path = hooks / name
        content = path.read_text()
        assert _MAGIC in content
        assert f"git-privacy-filter {name.replace('-', '')}" in content
        assert path.stat().st_mode & stat.S_IXUSR
        assert path.stat().st_mode & stat.S_IXGRP
        assert path.stat().st_mode & stat.S_IXOTH


def test_install_is_idempotent_when_our_own_hooks_already_exist(
    tmp_git_repo: Path,
) -> None:
    assert install(cwd=tmp_git_repo) == 0
    assert install(cwd=tmp_git_repo) == 0


def test_install_refuses_to_overwrite_a_foreign_pre_commit_hook(
    tmp_git_repo: Path,
) -> None:
    hooks = tmp_git_repo / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    foreign = hooks / "pre-commit"
    foreign.write_text("#!/bin/sh\necho foreign\n")

    out = io.StringIO()
    exit_code = install(cwd=tmp_git_repo, out=out)

    assert exit_code == 1
    assert "refusing to overwrite foreign hook" in out.getvalue()
    assert foreign.read_text() == "#!/bin/sh\necho foreign\n"
    # The OTHER hook (pre-push) still gets installed — partial install is
    # better than all-or-nothing when the user hits this mid-rollout.
    assert (hooks / "pre-push").read_text().startswith("#!/bin/sh\n" + _MAGIC)


def test_uninstall_removes_hooks_we_installed(tmp_git_repo: Path) -> None:
    install(cwd=tmp_git_repo)
    assert uninstall(cwd=tmp_git_repo) == 0
    hooks = tmp_git_repo / ".git" / "hooks"
    assert not (hooks / "pre-commit").exists()
    assert not (hooks / "pre-push").exists()


def test_uninstall_leaves_foreign_hooks_untouched(tmp_git_repo: Path) -> None:
    hooks = tmp_git_repo / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    foreign = hooks / "pre-commit"
    foreign.write_text("#!/bin/sh\necho foreign\n")

    assert uninstall(cwd=tmp_git_repo) == 0
    assert foreign.read_text() == "#!/bin/sh\necho foreign\n"


def test_uninstall_is_a_noop_when_nothing_is_installed(
    tmp_git_repo: Path,
) -> None:
    assert uninstall(cwd=tmp_git_repo) == 0


def test_install_respects_core_hooks_path_override(tmp_git_repo: Path) -> None:
    """If the repo has core.hooksPath set, our hook goes there — not into
    .git/hooks. Users relying on a shared hooks dir expect this.
    """
    custom = tmp_git_repo / "shared-hooks"
    custom.mkdir()
    subprocess.run(
        ["git", "config", "core.hooksPath", str(custom)],
        cwd=tmp_git_repo,
        check=True,
    )

    install(cwd=tmp_git_repo)

    assert (custom / "pre-commit").is_file()
    assert (custom / "pre-push").is_file()
    # ...and not the default path:
    assert not (tmp_git_repo / ".git" / "hooks" / "pre-commit").exists()
