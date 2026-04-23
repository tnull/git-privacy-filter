"""Unit tests for the opf wrapper.

These never load the real model; the ``fake_opf_redactor`` fixture installs a
recording stand-in and the assertions pin the shape of our adaptation layer
(opf's types → our ``Span``).
"""

from __future__ import annotations

from git_privacy_filter.scan import Span, scan_text

from tests.conftest import FakeOpfRedactor, FakeOpfSpan


def test_scan_text_maps_opf_spans_to_our_span_dataclass(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    fake_opf_redactor.spans = [
        FakeOpfSpan(
            label="secret",
            start=10,
            end=30,
            text="AKIAIOSFODNN7EXAMPLE",
            placeholder="<SECRET>",
        ),
        FakeOpfSpan(
            label="private_email",
            start=40,
            end=55,
            text="a@example.com",
            placeholder="<PRIVATE_EMAIL>",
        ),
    ]

    spans = scan_text("whatever")

    assert spans == [
        Span(
            label="secret",
            start=10,
            end=30,
            text="AKIAIOSFODNN7EXAMPLE",
            placeholder="<SECRET>",
        ),
        Span(
            label="private_email",
            start=40,
            end=55,
            text="a@example.com",
            placeholder="<PRIVATE_EMAIL>",
        ),
    ]


def test_scan_text_returns_empty_list_when_no_spans(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    fake_opf_redactor.spans = []
    assert scan_text("nothing interesting") == []


def test_scan_text_short_circuits_on_empty_input(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """Empty input should never be fed to the model — it's wasted work."""
    assert scan_text("") == []
    assert fake_opf_redactor.calls == []


def test_scan_text_passes_input_to_the_redactor_verbatim(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    scan_text("line one\nline two\n")
    assert fake_opf_redactor.calls == ["line one\nline two\n"]


# ---------------------------------------------------------------------------
# _load_default_redactor — device selection
#
# Regression guards for a CPU-only crash: opf defaults to CUDA on ``OPF()``,
# which calls ``torch._C._cuda_init()`` and raises ``RuntimeError: Found no
# NVIDIA driver`` on machines without one. These tests pin that
# ``_load_default_redactor`` always passes an explicit ``device=`` kwarg so
# the crash can't recur.
# ---------------------------------------------------------------------------


def test_load_default_redactor_picks_cpu_when_no_cuda(
    monkeypatch: "__import__('pytest').MonkeyPatch",
) -> None:
    import sys
    import types

    import git_privacy_filter.scan as scan_mod

    captured: dict[str, object] = {}

    def _fake_OPF(**kwargs: object) -> object:
        captured.update(kwargs)
        return "fake-opf"

    monkeypatch.setitem(sys.modules, "opf", types.SimpleNamespace(OPF=_fake_OPF))
    monkeypatch.setitem(
        sys.modules,
        "torch",
        types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: False)),
    )
    monkeypatch.delenv("GIT_PRIVACY_FILTER_DEVICE", raising=False)

    result = scan_mod._load_default_redactor()

    assert result == "fake-opf"
    assert captured == {"device": "cpu"}


def test_load_default_redactor_picks_cuda_when_available(
    monkeypatch: "__import__('pytest').MonkeyPatch",
) -> None:
    import sys
    import types

    import git_privacy_filter.scan as scan_mod

    captured: dict[str, object] = {}
    monkeypatch.setitem(
        sys.modules,
        "opf",
        types.SimpleNamespace(
            OPF=lambda **kwargs: captured.update(kwargs) or "fake-opf"
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "torch",
        types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: True)),
    )
    monkeypatch.delenv("GIT_PRIVACY_FILTER_DEVICE", raising=False)

    scan_mod._load_default_redactor()

    assert captured == {"device": "cuda"}


def test_load_default_redactor_honors_device_env_var(
    monkeypatch: "__import__('pytest').MonkeyPatch",
) -> None:
    import sys
    import types

    import git_privacy_filter.scan as scan_mod

    captured: dict[str, object] = {}
    monkeypatch.setitem(
        sys.modules,
        "opf",
        types.SimpleNamespace(
            OPF=lambda **kwargs: captured.update(kwargs) or "fake-opf"
        ),
    )
    monkeypatch.setenv("GIT_PRIVACY_FILTER_DEVICE", "mps")

    scan_mod._load_default_redactor()

    assert captured == {"device": "mps"}
