# CLAUDE.md — git-privacy-filter

Notes for future agents working in this repo.

## What this project is

A Python CLI (`git-privacy-filter`) that installs as a git pre-commit /
pre-push hook. It reads the staged diff / push range, feeds added content to
OpenAI's [privacy-filter](https://github.com/openai/privacy-filter) (`opf`)
model, and exits non-zero when a `secret`, `private_*`, or `account_number`
span is detected. Shipped as Python — not Rust — because `opf` is Python-only
today and the library API lets us keep the ~1.5 B-param model loaded across
many files in a single hook invocation.

## Tooling

- **Project + dep manager:** `uv`. Always use `uv add` / `uv sync` / `uv run`
  — never raw `pip` in this repo.
- **Python:** `>=3.11` (for stdlib `tomllib`; upstream `opf` floors at 3.10).
- **Lint + format:** `ruff` (single-tool stack). Run `uv run ruff check` and
  `uv run ruff format` before committing.
- **Tests:** `pytest` via `uv run pytest`. See the three tiers below.

## Test tiers

| tier | marker                | cost        | opf real?   | run when                       |
|------|-----------------------|-------------|-------------|--------------------------------|
| 1    | (none / default)      | seconds     | mocked      | every commit, every CI run     |
| 2    | `integration`         | seconds     | mocked      | every CI run                   |
| 3    | `real_model`          | tens of sec | **real**    | nightly CI, opt-in local runs  |

Tier 3 requires the `opf` model (~2.8 GB; `original/*` variant only) to be
available at `~/.opf/privacy_filter/`. Skip it during fast dev loops with
`uv run pytest -m "not real_model"`.

## Commit conventions

- Subject: imperative, what + why, not how (see the user's global CLAUDE.md).
- Trailer: `Co-Authored-By: HAL 9000` (no email), replacing any default
  Claude/AI attribution. This is a standing directive from the user.
- Fixup commits are `f - <parent-subject>` and target the most recent
  non-fixup commit above them — positional, not by subject match.

## Pinning `opf`

The upstream model + code are pinned to a specific commit SHA in
`pyproject.toml` (under `[tool.uv.sources].opf`). Bump with
`uv lock --upgrade-package opf`. The nightly `real-model.yml` workflow
uses the SHA as part of its model cache key, so a bump triggers a
single fresh download.

## License

Dual-licensed under Apache-2.0 OR MIT. `pyproject.toml` declares both
via PEP 639 (`license = "Apache-2.0 OR MIT"` + `license-files = [...]`);
see `LICENSE-APACHE` and `LICENSE-MIT` for the full texts. Contributions
are accepted under the same dual licensing per the README's
"Contribution" section.
