"""Tests for ``.git-privacy-filter.toml`` loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from git_privacy_filter.config import CONFIG_FILENAME, Config, ConfigError, load_config


def _write(path: Path, content: str) -> None:
    path.write_text(content)


def test_missing_config_file_returns_default_empty_config(tmp_path: Path) -> None:
    cfg = load_config(tmp_path)
    assert cfg == Config()
    assert not cfg.path_allowed("tests/fixtures/anything")
    assert cfg.category_enabled("secret")


def test_allowlist_paths_match_globs(tmp_path: Path) -> None:
    _write(
        tmp_path / CONFIG_FILENAME,
        '[allowlist]\npaths = ["tests/fixtures/**", "*.lock"]\n',
    )
    cfg = load_config(tmp_path)
    assert cfg.path_allowed("tests/fixtures/aws_key.env")
    assert cfg.path_allowed("Cargo.lock")
    assert not cfg.path_allowed("src/main.py")


def test_enabled_categories_narrows_what_blocks(tmp_path: Path) -> None:
    _write(
        tmp_path / CONFIG_FILENAME,
        '[categories]\nenabled = ["secret"]\n',
    )
    cfg = load_config(tmp_path)
    assert cfg.category_enabled("secret")
    assert not cfg.category_enabled("private_person")


def test_disabled_categories_excludes_those_from_blocking(tmp_path: Path) -> None:
    _write(
        tmp_path / CONFIG_FILENAME,
        '[categories]\ndisabled = ["private_person", "private_date"]\n',
    )
    cfg = load_config(tmp_path)
    assert cfg.category_enabled("secret")
    assert cfg.category_enabled("private_email")
    assert not cfg.category_enabled("private_person")
    assert not cfg.category_enabled("private_date")


def test_setting_both_enabled_and_disabled_is_a_config_error(tmp_path: Path) -> None:
    _write(
        tmp_path / CONFIG_FILENAME,
        '[categories]\nenabled = ["secret"]\ndisabled = ["private_email"]\n',
    )
    with pytest.raises(ConfigError, match="enabled OR.*disabled"):
        load_config(tmp_path)


def test_unknown_top_level_key_raises(tmp_path: Path) -> None:
    _write(tmp_path / CONFIG_FILENAME, 'typo = "oops"\n')
    with pytest.raises(ConfigError, match="unknown top-level key"):
        load_config(tmp_path)


def test_unknown_key_under_allowlist_raises(tmp_path: Path) -> None:
    _write(
        tmp_path / CONFIG_FILENAME,
        '[allowlist]\npths = ["tests/*"]\n',  # typo: "pths"
    )
    with pytest.raises(ConfigError, match="allowlist"):
        load_config(tmp_path)


def test_malformed_toml_raises_config_error_with_path(tmp_path: Path) -> None:
    _write(tmp_path / CONFIG_FILENAME, "this is = not valid = toml\n")
    with pytest.raises(ConfigError, match=CONFIG_FILENAME):
        load_config(tmp_path)


def test_wrong_type_for_allowlist_paths_raises(tmp_path: Path) -> None:
    _write(tmp_path / CONFIG_FILENAME, '[allowlist]\npaths = "single-string"\n')
    with pytest.raises(ConfigError, match="list of strings"):
        load_config(tmp_path)
