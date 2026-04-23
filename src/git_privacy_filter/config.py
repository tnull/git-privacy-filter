"""Load and apply ``.git-privacy-filter.toml`` configuration.

The config file is optional; when absent, defaults apply (nothing allowlisted,
all categories enabled). When present, it lets a repo exclude paths (e.g.
``tests/fixtures/**``) and/or restrict which opf categories are treated as
blocking.

File schema::

    [allowlist]
    paths = ["tests/fixtures/**", "**/*.lock"]

    [categories]
    # Exactly one of these may be set. Omitting both means "all enabled".
    enabled = ["secret", "private_email"]   # only these block
    disabled = ["private_person"]           # everything except these blocks

Bad TOML or unknown keys raise :class:`ConfigError` rather than silently
reverting to defaults — a misspelled ``allowlist_paths`` that quietly
disables every filter would be the worst kind of bug.
"""

from __future__ import annotations

import fnmatch
import tomllib
from dataclasses import dataclass
from pathlib import Path

__all__ = ["Config", "ConfigError", "load_config"]

CONFIG_FILENAME = ".git-privacy-filter.toml"

_VALID_TOP_LEVEL = {"allowlist", "categories"}
_VALID_ALLOWLIST_KEYS = {"paths"}
_VALID_CATEGORY_KEYS = {"enabled", "disabled"}


class ConfigError(Exception):
    """Raised on malformed configuration — fail loudly rather than silently
    reverting to defaults that could disable the detector."""


@dataclass(frozen=True)
class Config:
    allowlist_paths: tuple[str, ...] = ()
    enabled_categories: frozenset[str] | None = None

    def path_allowed(self, path: str) -> bool:
        """Return True if ``path`` matches any allowlist glob."""
        return any(fnmatch.fnmatch(path, pat) for pat in self.allowlist_paths)

    def category_enabled(self, label: str) -> bool:
        """Return True if ``label`` is among the enabled categories."""
        if self.enabled_categories is None:
            return True
        return label in self.enabled_categories


def load_config(repo_root: Path | str) -> Config:
    """Load ``.git-privacy-filter.toml`` from ``repo_root``.

    Returns the default :class:`Config` if the file doesn't exist. Raises
    :class:`ConfigError` for unknown keys or type-mismatched values.
    """
    path = Path(repo_root) / CONFIG_FILENAME
    if not path.is_file():
        return Config()
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from e
    return _build_config(data, source=path)


def _build_config(data: dict[str, object], *, source: Path) -> Config:
    extras = set(data) - _VALID_TOP_LEVEL
    if extras:
        raise ConfigError(
            f"{source}: unknown top-level key(s) {sorted(extras)!r}; "
            f"expected any of {sorted(_VALID_TOP_LEVEL)!r}"
        )

    allowlist_paths: tuple[str, ...] = ()
    raw_allowlist = data.get("allowlist")
    if raw_allowlist is not None:
        if not isinstance(raw_allowlist, dict):
            raise ConfigError(f"{source}: [allowlist] must be a table")
        extras = set(raw_allowlist) - _VALID_ALLOWLIST_KEYS
        if extras:
            raise ConfigError(
                f"{source}: unknown key(s) under [allowlist]: {sorted(extras)!r}"
            )
        paths = raw_allowlist.get("paths", [])
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            raise ConfigError(f"{source}: allowlist.paths must be a list of strings")
        allowlist_paths = tuple(paths)

    enabled_categories: frozenset[str] | None = None
    raw_categories = data.get("categories")
    if raw_categories is not None:
        if not isinstance(raw_categories, dict):
            raise ConfigError(f"{source}: [categories] must be a table")
        extras = set(raw_categories) - _VALID_CATEGORY_KEYS
        if extras:
            raise ConfigError(
                f"{source}: unknown key(s) under [categories]: {sorted(extras)!r}"
            )
        enabled = raw_categories.get("enabled")
        disabled = raw_categories.get("disabled")
        if enabled is not None and disabled is not None:
            raise ConfigError(
                f"{source}: set [categories].enabled OR [categories].disabled, not both"
            )
        if enabled is not None:
            if not isinstance(enabled, list) or not all(
                isinstance(c, str) for c in enabled
            ):
                raise ConfigError(
                    f"{source}: categories.enabled must be a list of strings"
                )
            enabled_categories = frozenset(enabled)
        elif disabled is not None:
            if not isinstance(disabled, list) or not all(
                isinstance(c, str) for c in disabled
            ):
                raise ConfigError(
                    f"{source}: categories.disabled must be a list of strings"
                )
            enabled_categories = _ALL_CATEGORIES - frozenset(disabled)

    return Config(
        allowlist_paths=allowlist_paths,
        enabled_categories=enabled_categories,
    )


# Known categories from the opf model (8 total). The user's config may
# reference any of these; we don't reject unknown labels in `enabled` because
# opf may grow new ones.
_ALL_CATEGORIES: frozenset[str] = frozenset(
    {
        "account_number",
        "private_address",
        "private_date",
        "private_email",
        "private_person",
        "private_phone",
        "private_url",
        "secret",
    }
)
