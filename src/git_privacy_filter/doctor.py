"""Preflight check — tells the user what's wrong before the first real hook.

``doctor`` has two modes:

* **Fast (default)** — verify that ``opf`` is importable and the model cache
  directory looks populated. No imports of heavyweight deps; completes in
  milliseconds.
* **``--load-model``** — additionally instantiate :class:`opf.OPF`, which
  pulls in torch, tokenizers, and reads the safetensors file. Use this to
  warm caches ahead of a first real run, or to diagnose a "the hook is
  slow / crashes" report.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TextIO

__all__ = ["doctor"]

_DEFAULT_CHECKPOINT = Path.home() / ".opf" / "privacy_filter"
_EXPECTED_WEIGHTS = "original/model.safetensors"

_INSTALL_HINT = (
    "  Install opf with one of:\n"
    "    uv tool install git+https://github.com/openai/privacy-filter\n"
    "    pipx install git+https://github.com/openai/privacy-filter\n"
    "    pip install git+https://github.com/openai/privacy-filter"
)


def doctor(*, load_model: bool = False, out: TextIO | None = None) -> int:
    """Report on opf / model readiness. Return 0 when everything is good."""
    stream = out if out is not None else sys.stdout
    ok = True

    if not _opf_importable():
        print("opf:    NOT INSTALLED", file=stream)
        print(_INSTALL_HINT, file=stream)
        ok = False
    else:
        print("opf:    installed", file=stream)

    checkpoint = _resolve_checkpoint()
    if (checkpoint / _EXPECTED_WEIGHTS).is_file():
        size_gb = _directory_size(checkpoint) / 1_000_000_000
        print(
            f"model:  cached at {checkpoint} ({size_gb:.1f} GB)",
            file=stream,
        )
    else:
        print("model:  NOT CACHED", file=stream)
        print(
            f"  Expected: {checkpoint / _EXPECTED_WEIGHTS}\n"
            f"  Download on first use is ~3 GB (model weights only).",
            file=stream,
        )
        ok = False

    # --load-model is the user's signal to *also* trigger opf's lazy download
    # when the cache is empty; gate it on opf being importable, not on the
    # checkpoint already existing, so running `doctor --load-model` on a fresh
    # machine actually downloads the weights instead of just reporting
    # "NOT CACHED" and doing nothing.
    if load_model and _opf_importable():
        print("", file=stream)
        cache_missing = not (checkpoint / _EXPECTED_WEIGHTS).is_file()
        if cache_missing:
            print(
                "Model not cached; downloading via opf (~2.8 GB, "
                "first-run only)...",
                file=stream,
            )
        else:
            print("Loading the model (this may take a few seconds)...", file=stream)
        error = _try_load_model()
        if error is None:
            print("model:  loaded successfully", file=stream)
            # A successful load with a previously-empty cache means opf's own
            # download path ran — the checkpoint now exists, so promote ok
            # back to True.
            if cache_missing:
                ok = True
        else:
            print(f"model:  FAILED TO LOAD: {error}", file=stream)
            ok = False

    return 0 if ok else 1


def _opf_importable() -> bool:
    """True if ``import opf`` would succeed without actually running it."""
    return importlib.util.find_spec("opf") is not None


def _resolve_checkpoint() -> Path:
    """Honor ``$OPF_CHECKPOINT`` when set, else fall back to opf's default."""
    import os

    override = os.environ.get("OPF_CHECKPOINT")
    return Path(override) if override else _DEFAULT_CHECKPOINT


def _directory_size(path: Path) -> int:
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            total += p.stat().st_size
    return total


def _try_load_model() -> str | None:
    """Return None on success, or the error message on failure."""
    try:
        from opf import OPF  # noqa: PLC0415 — heavy import, intentionally deferred

        OPF()
    except Exception as e:  # noqa: BLE001 — we surface any failure to the user
        return str(e)
    return None
