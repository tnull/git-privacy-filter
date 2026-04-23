# git-privacy-filter

A git **pre-commit** and **pre-push** hook that scans what you're about to
commit or push with OpenAI's
[privacy-filter](https://github.com/openai/privacy-filter) (`opf`) model and
blocks the operation when it detects PII or credentials — API keys, tokens,
passwords, emails, addresses, phone numbers, names, dates of birth, account
numbers, and URLs the model considers private.

## Status

Under active development. See the commit history for progress; features land
as separate commits per the plan in the repo's `CLAUDE.md`.

## Quickstart (once implemented)

```bash
# one-time install
uv tool install git+https://github.com/<owner>/git-privacy-filter
git-privacy-filter doctor         # fetches the ~17 GB opf model on first run

# activate in a repo (standalone install path)
cd /path/to/your/repo
git-privacy-filter install
```

Or use it via the [pre-commit framework](https://pre-commit.com):

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/<owner>/git-privacy-filter
    rev: v0.1.0
    hooks:
      - id: git-privacy-filter
      - id: git-privacy-filter-push
```

## License

Apache-2.0 (matches the upstream opf code and model weights).
