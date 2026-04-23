"""End-to-end integration tests — tier 2.

"Integration" here means: a real temp git repo, a real staged diff, the real
filter pipeline, a real config file — and a *fake* opf model so we don't pay
the 3 GB download or a multi-second load on every CI run. The fake flags
whatever substrings the test asks it to.

What these tests catch that the unit suite doesn't:

* git subprocess invocation actually works in a fresh repo
* ``.git-privacy-filter.toml`` loading works from the real repo root
* inline markers match against real ``git diff`` output (-U0 -- path)
* ``main(["precommit"])`` / ``main(["prepush"])`` wire the whole thing
  together end-to-end through the CLI layer
"""

from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path

import pytest

from git_privacy_filter.cli import main

from tests.conftest import FakeOpfRedactor, FakeOpfSpan


# --------------------------------------------------------------------------
# fixtures
# --------------------------------------------------------------------------


@pytest.fixture
def integration_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fresh git repo, seeded with one empty commit, chdir'd into."""
    for args in (
        ("init", "-q", "-b", "main"),
        ("config", "user.name", "Integration Test"),
        ("config", "user.email", "it@example.com"),
        ("config", "commit.gpgsign", "false"),
        ("commit", "-q", "--allow-empty", "-m", "init"),
    ):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _flag_substrings(*needles: str, label: str = "secret"):
    """Fake-redactor behavior: flag the first needle found in the text."""

    def _redact(text: str) -> list[FakeOpfSpan]:
        for needle in needles:
            idx = text.find(needle)
            if idx != -1:
                return [
                    FakeOpfSpan(
                        label=label,
                        start=idx,
                        end=idx + len(needle),
                        text=needle,
                        placeholder=f"<{label.upper()}>",
                    )
                ]
        return []

    return _redact


# --------------------------------------------------------------------------
# precommit
# --------------------------------------------------------------------------


def test_precommit_blocks_when_staged_file_contains_a_flagged_pattern(
    integration_repo: Path,
    fake_opf_redactor: FakeOpfRedactor,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_opf_redactor.redact_fn = _flag_substrings("AKIAFAKE")

    (integration_repo / "secrets.env").write_text("SAFE=true\nAWS_KEY=AKIAFAKE1234\n")
    _git(integration_repo, "add", "secrets.env")

    exit_code = main(["precommit"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "secrets.env:2" in captured.err
    assert "[secret]" in captured.err


def test_precommit_exits_zero_on_clean_staged_diff(
    integration_repo: Path, fake_opf_redactor: FakeOpfRedactor
) -> None:
    fake_opf_redactor.redact_fn = _flag_substrings("AKIAFAKE")
    (integration_repo / "clean.txt").write_text("nothing interesting here\n")
    _git(integration_repo, "add", "clean.txt")

    assert main(["precommit"]) == 0


def test_precommit_respects_allowlist_path_in_repo_config(
    integration_repo: Path, fake_opf_redactor: FakeOpfRedactor
) -> None:
    """A file matched by [allowlist].paths skips the scanner entirely."""
    # opf *would* flag this, but the path is allowlisted.
    fake_opf_redactor.redact_fn = _flag_substrings("AKIA")

    (integration_repo / ".git-privacy-filter.toml").write_text(
        '[allowlist]\npaths = ["tests/fixtures/**"]\n'
    )
    _git(integration_repo, "add", ".git-privacy-filter.toml")
    _git(integration_repo, "commit", "-q", "-m", "add config")

    fixture_dir = integration_repo / "tests" / "fixtures"
    fixture_dir.mkdir(parents=True)
    (fixture_dir / "fake_key.env").write_text("AKIA1234567890\n")
    _git(integration_repo, "add", "tests/fixtures/fake_key.env")

    assert main(["precommit"]) == 0


def test_precommit_respects_inline_allow_marker_on_matching_line(
    integration_repo: Path, fake_opf_redactor: FakeOpfRedactor
) -> None:
    fake_opf_redactor.redact_fn = _flag_substrings("AKIAFAKE")
    (integration_repo / "config.py").write_text(
        "TOKEN = 'AKIAFAKE1234'  # git-privacy-filter: allow\n"
    )
    _git(integration_repo, "add", "config.py")

    assert main(["precommit"]) == 0


def test_precommit_respects_category_scoped_inline_marker(
    integration_repo: Path, fake_opf_redactor: FakeOpfRedactor
) -> None:
    """`allow secret` silences only secret findings; email on same line blocks."""
    fake_opf_redactor.redact_fn = _flag_substrings(
        "AKIAFAKE", "bob@example.com", label="secret"
    )

    # One call returns two spans — simulate that with a custom fn.
    def _both(text: str) -> list[FakeOpfSpan]:
        if "AKIAFAKE" in text and "bob@example.com" in text:
            return [
                FakeOpfSpan(
                    label="secret",
                    start=text.index("AKIAFAKE"),
                    end=text.index("AKIAFAKE") + 8,
                    text="AKIAFAKE",
                    placeholder="<SECRET>",
                ),
                FakeOpfSpan(
                    label="private_email",
                    start=text.index("bob@example.com"),
                    end=text.index("bob@example.com") + 15,
                    text="bob@example.com",
                    placeholder="<PRIVATE_EMAIL>",
                ),
            ]
        return []

    fake_opf_redactor.redact_fn = _both
    (integration_repo / "config.py").write_text(
        "EMAIL_AND_KEY = ('bob@example.com', 'AKIAFAKE')"
        "  # git-privacy-filter: allow secret\n"
    )
    _git(integration_repo, "add", "config.py")

    # private_email on the same line was NOT allowed — exit 1.
    assert main(["precommit"]) == 1


# --------------------------------------------------------------------------
# prepush
# --------------------------------------------------------------------------


def test_prepush_blocks_when_range_contains_a_committed_secret(
    integration_repo: Path,
    fake_opf_redactor: FakeOpfRedactor,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_opf_redactor.redact_fn = _flag_substrings("AKIAFAKE")

    _git(integration_repo, "checkout", "-q", "-b", "feature")
    (integration_repo / "secrets.env").write_text("AWS_KEY=AKIAFAKE1234\n")
    _git(integration_repo, "add", "secrets.env")
    _git(integration_repo, "commit", "-q", "-m", "seed secret")

    local_sha = _git(integration_repo, "rev-parse", "HEAD")
    remote_sha = _git(integration_repo, "rev-parse", "main")

    stdin_content = f"refs/heads/feature {local_sha} refs/heads/feature {remote_sha}\n"
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_content))

    exit_code = main(["prepush"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "secrets.env:1" in captured.err


def test_prepush_exits_zero_when_no_refs_given(
    integration_repo: Path,
    fake_opf_redactor: FakeOpfRedactor,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty stdin — nothing being pushed — should succeed silently."""
    fake_opf_redactor.redact_fn = _flag_substrings("AKIA")
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    assert main(["prepush"]) == 0


# --------------------------------------------------------------------------
# install + uninstall (end-to-end via the CLI)
# --------------------------------------------------------------------------


def test_install_and_uninstall_round_trip(integration_repo: Path) -> None:
    assert main(["install"]) == 0
    hooks = integration_repo / ".git" / "hooks"
    assert (hooks / "pre-commit").is_file()
    assert (hooks / "pre-push").is_file()

    assert main(["uninstall"]) == 0
    assert not (hooks / "pre-commit").exists()
    assert not (hooks / "pre-push").exists()


def test_installed_hook_invokes_our_binary_on_real_git_commit(
    integration_repo: Path,
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """The installed shell wrapper must actually invoke our binary.

    We assert this by looking at the wrapper's content — firing a real
    subprocess to exec the wrapper would require the git-privacy-filter
    binary to be on PATH, which the tmp env may not have; the wrapper
    contents are the contract and are sufficient to pin.
    """
    main(["install"])
    pc = (integration_repo / ".git" / "hooks" / "pre-commit").read_text()
    pp = (integration_repo / ".git" / "hooks" / "pre-push").read_text()
    assert "exec git-privacy-filter precommit" in pc
    assert "exec git-privacy-filter prepush" in pp


