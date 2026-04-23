"""Tests for the ``doctor`` subcommand's static checks.

These don't import opf or touch the real cache — they patch the two helpers
(:func:`_opf_importable`, :func:`_resolve_checkpoint`) so we can simulate
"installed / not", "model present / not" without needing either. The
``--load-model`` path is similarly patched at :func:`_try_load_model`.
"""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

import pytest

from git_privacy_filter import doctor


def _checkpoint_with_weights(tmp: Path) -> Path:
    ckpt = tmp / "cache"
    (ckpt / "original").mkdir(parents=True)
    (ckpt / "original" / "model.safetensors").write_bytes(b"x" * 10_000_000)
    return ckpt


def test_doctor_reports_missing_opf(tmp_path: Path) -> None:
    out = io.StringIO()
    with (
        patch.object(doctor, "_opf_importable", return_value=False),
        patch.object(doctor, "_resolve_checkpoint", return_value=tmp_path / "absent"),
    ):
        exit_code = doctor.doctor(out=out)
    text = out.getvalue()
    assert exit_code == 1
    assert "opf:    NOT INSTALLED" in text
    assert "uv tool install" in text


def test_doctor_reports_missing_model_cache(tmp_path: Path) -> None:
    out = io.StringIO()
    with (
        patch.object(doctor, "_opf_importable", return_value=True),
        patch.object(doctor, "_resolve_checkpoint", return_value=tmp_path / "absent"),
    ):
        exit_code = doctor.doctor(out=out)
    text = out.getvalue()
    assert exit_code == 1
    assert "model:  NOT CACHED" in text


def test_doctor_is_happy_when_both_opf_and_model_are_present(tmp_path: Path) -> None:
    checkpoint = _checkpoint_with_weights(tmp_path)
    out = io.StringIO()
    with (
        patch.object(doctor, "_opf_importable", return_value=True),
        patch.object(doctor, "_resolve_checkpoint", return_value=checkpoint),
    ):
        exit_code = doctor.doctor(out=out)
    text = out.getvalue()
    assert exit_code == 0
    assert "opf:    installed" in text
    assert "model:  cached at" in text


def test_load_model_flag_exercises_the_real_loader_hook(tmp_path: Path) -> None:
    checkpoint = _checkpoint_with_weights(tmp_path)
    out = io.StringIO()
    with (
        patch.object(doctor, "_opf_importable", return_value=True),
        patch.object(doctor, "_resolve_checkpoint", return_value=checkpoint),
        patch.object(doctor, "_try_load_model", return_value=None) as mock_load,
    ):
        exit_code = doctor.doctor(load_model=True, out=out)
    mock_load.assert_called_once()
    assert exit_code == 0
    assert "loaded successfully" in out.getvalue()


def test_load_model_triggers_loader_even_when_cache_is_missing(
    tmp_path: Path,
) -> None:
    """Regression: `doctor --load-model` on a fresh install must call the
    loader (which triggers opf's lazy download) even though the cache looks
    empty. Previously the call was gated behind `and ok`, and `ok` was set
    to False by the "NOT CACHED" branch above — so the loader never ran and
    the download never happened.
    """
    absent = tmp_path / "absent"
    out = io.StringIO()
    with (
        patch.object(doctor, "_opf_importable", return_value=True),
        patch.object(doctor, "_resolve_checkpoint", return_value=absent),
        patch.object(doctor, "_try_load_model", return_value=None) as mock_load,
    ):
        exit_code = doctor.doctor(load_model=True, out=out)
    mock_load.assert_called_once()
    # Load succeeded (our fake returned None); the missing-cache diagnosis
    # above is superseded by the successful load, so exit 0.
    assert exit_code == 0
    assert "downloading via opf" in out.getvalue()


def test_load_model_failure_is_reported_and_returns_nonzero(tmp_path: Path) -> None:
    checkpoint = _checkpoint_with_weights(tmp_path)
    out = io.StringIO()
    with (
        patch.object(doctor, "_opf_importable", return_value=True),
        patch.object(doctor, "_resolve_checkpoint", return_value=checkpoint),
        patch.object(doctor, "_try_load_model", return_value="out of memory"),
    ):
        exit_code = doctor.doctor(load_model=True, out=out)
    assert exit_code == 1
    assert "FAILED TO LOAD: out of memory" in out.getvalue()


def test_resolve_checkpoint_honors_env_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPF_CHECKPOINT", str(tmp_path / "custom"))
    assert doctor._resolve_checkpoint() == tmp_path / "custom"
