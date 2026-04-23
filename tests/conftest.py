"""Shared pytest fixtures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator

import pytest

from git_privacy_filter import scan


@dataclass
class FakeOpfSpan:
    """Stand-in for an ``opf`` detected-span object.

    The real type is internal to opf; we only rely on the documented attribute
    names, so the fake just exposes those directly.
    """

    label: str
    start: int
    end: int
    text: str
    placeholder: str


@dataclass
class FakeOpfResult:
    detected_spans: list[FakeOpfSpan]


@dataclass
class FakeOpfRedactor:
    """Records inputs and returns the spans it was constructed with.

    Useful for pinning our adaptation layer: if the mapping from opf's
    ``RedactionResult`` to our :class:`~git_privacy_filter.scan.Span`
    silently loses a field, a test using this fake catches it.
    """

    spans: list[FakeOpfSpan]
    calls: list[str] = field(default_factory=list)

    def redact(self, text: str) -> FakeOpfResult:
        self.calls.append(text)
        return FakeOpfResult(detected_spans=list(self.spans))


@pytest.fixture
def fake_opf_redactor() -> Iterator[FakeOpfRedactor]:
    """Install a recording fake redactor for the duration of a test.

    Tests mutate the returned fake's ``spans`` list (or replace it) to
    control what the scanner "finds"; cleanup resets the module cache so
    no test leaks state into the next.
    """
    fake = FakeOpfRedactor(spans=[])
    scan.set_redactor(fake)
    try:
        yield fake
    finally:
        scan.set_redactor(None)
