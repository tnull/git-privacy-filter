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
