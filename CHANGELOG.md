# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] — 2026-04-23

Initial release. A git **pre-commit** and **pre-push** hook backed by
OpenAI's [privacy-filter](https://github.com/openai/privacy-filter) (`opf`)
1.5 B-parameter sparse-MoE classifier — blocks commits and pushes when the
added content contains any of the eight categories opf detects
(`secret`, `private_email`, `private_person`, `private_phone`,
`private_address`, `private_url`, `private_date`, `account_number`).

### Added

- **CLI (`git-privacy-filter`)** with six subcommands:
  - `scan` — scan the current staged diff and print findings without
    blocking any git operation.
  - `precommit` / `prepush` — hook entry points. `prepush` follows git's
    stdin protocol (`<local_ref> <local_sha> <remote_ref> <remote_sha>`),
    including correct handling of zero-sha new branches and branch
    deletions.
  - `install` / `uninstall` — standalone install path that writes
    shell wrappers into the repo's hooks directory (respects
    `core.hooksPath`). A magic comment on the second line lets
    `uninstall` safely remove *only* our hooks, never clobbering
    foreign ones.
  - `doctor` — preflight check that reports whether `opf` is importable
    and whether the model weights are on disk; `--load-model` additionally
    instantiates OPF to warm caches / diagnose load failures.
- **pre-commit-framework integration** via `.pre-commit-hooks.yaml`
  exposing `git-privacy-filter` (pre-commit stage) and
  `git-privacy-filter-push` (pre-push stage).
- **Configuration** via `.git-privacy-filter.toml` at the repo root:
  - `[allowlist].paths` — glob patterns to skip before the scanner
    runs (useful for `tests/fixtures/**`, lockfiles, vendored code).
  - `[categories].enabled` / `[categories].disabled` — restrict which
    of the eight opf categories trigger a block. Malformed config is a
    hard error rather than a silent revert-to-defaults.
- **Inline allow markers** — `# git-privacy-filter: allow` and
  `# git-privacy-filter: allow-next-line`, with an optional
  comma-separated category list (`allow secret,private_email`). Any
  comment prefix is supported (`#`, `//`, `--`, `;`, `/*`) so the same
  marker works in Python, Go, Rust, SQL, shell, HTML, etc.
- **Three escape hatches** for false positives: path allowlist,
  inline markers, and the built-in `git commit --no-verify`.
- **Device auto-detection** — `torch.cuda.is_available()` picks CUDA
  when a driver is present, CPU otherwise. `GIT_PRIVACY_FILTER_DEVICE`
  env var overrides if auto-detect picks wrong.
- **CPU-only torch by default** via `[tool.uv.sources].torch` routed
  through `https://download.pytorch.org/whl/cpu`. Cuts ~3.7 GB of
  transitive NVIDIA CUDA libraries compared with the default PyPI
  `torch` on Linux. GPU users opt in by installing from the CUDA
  wheel index.
- **GitHub Actions CI**:
  - `ci.yml` — runs lint (`ruff check` + `ruff format --check`) and
    the mocked-opf test suite on every push and PR, matrixed across
    Python 3.11 / 3.12 / 3.13.
  - `real-model.yml` — nightly (03:00 UTC) and workflow-dispatchable;
    loads the real opf model and runs the tier-3 detection suite.
    Model weights are cached (key tied to the pinned opf git SHA) so
    we only pay the ~3 GB download once per opf bump.
- **Tests — 97 total across three tiers**:
  - Tier 1 (unit, mocked opf) — parser, config, inline markers,
    report rendering, CLI dispatch, offset mapping.
  - Tier 2 (integration, mocked opf) — end-to-end against real temp
    git repos with real `git diff` output.
  - Tier 3 (real-model, opt-in via `pytest -m real_model`) —
    13 credential/PII fixtures plus a clean-prose negative case,
    assert opf's actual detection behavior.
- **Dual Apache-2.0 OR MIT licensing** — `LICENSE-APACHE` and
  `LICENSE-MIT`, PEP 639 SPDX expression in `pyproject.toml`. Matches
  the Rust ecosystem convention used by `rust-lang/rust` and
  `lightningdevkit/*`.

### Known limitations

- **~10 s cold-start per commit.** The model is loaded fresh in every
  hook invocation. A warm-daemon mode to amortize across commits is
  the most impactful UX fix on the roadmap.
- **No binary-file or size filtering.** A 5 MB minified JS blob or a
  PNG that somehow makes it through git-diff parsing gets fed to opf;
  content-type sniffing + a per-file size cap is planned.
- **UTF-8 input only.** Other encodings may corrupt opf's offset
  reporting.
- **No JSON/SARIF output format.** CI consumers that want to parse
  findings programmatically have to scrape stderr text for now.
- **`opf` is a direct-URL dependency.** PyPI rejects uploads whose
  published metadata contains direct-URL references, so until
  OpenAI publishes `opf` to PyPI we can't cleanly publish
  `git-privacy-filter` there either. Workaround planned: make `opf`
  an optional extra and document the manual install step.
- **Pre-push hook for brand-new branches** scans every commit
  reachable from the local sha (since there's no remote ref to diff
  against). For long-lived forks pushed for the first time this can
  mean a lot of content; use the path allowlist or `--no-verify` as
  needed.

[Unreleased]: https://github.com/tnull/git-privacy-filter/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/tnull/git-privacy-filter/releases/tag/v0.1.0
