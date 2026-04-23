"""Thin wrapper around OpenAI's ``opf`` model.

We keep the interface narrow — just ``scan_text(text) -> list[Span]`` — and
hide opf's concrete types behind our own :class:`Span` dataclass. That keeps
downstream modules independent of opf's (still-evolving) API and gives tests
a trivial seam: :func:`set_redactor` swaps in a fake so the unit suite never
has to load the real ~17 GB model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = ["Span", "scan_text", "get_redactor", "set_redactor"]


@dataclass(frozen=True, slots=True)
class Span:
    """A single detected privacy-sensitive span in some input text.

    Offsets are UTF-8 byte indices into the input, matching opf's convention.
    """

    label: str
    start: int
    end: int
    text: str
    placeholder: str


_redactor: Any = None


def _load_default_redactor() -> Any:
    """Instantiate the real ``opf.OPF`` singleton.

    Imported lazily so ``import git_privacy_filter.scan`` stays cheap — in
    particular, so tests and the CLI's ``--help`` don't pay for pulling in
    torch + opf's tokenizer.
    """
    from opf import OPF  # local import: torch is heavy

    return OPF()


def get_redactor() -> Any:
    """Return the active redactor, lazily loading opf on first access."""
    global _redactor
    if _redactor is None:
        _redactor = _load_default_redactor()
    return _redactor


def set_redactor(redactor: Any) -> None:
    """Install a specific redactor (or ``None`` to clear the cache).

    Tests pass a fake that returns deterministic spans so they don't need
    the real model. Production code never calls this.
    """
    global _redactor
    _redactor = redactor


def scan_text(text: str) -> list[Span]:
    """Run the detector over ``text`` and return the detected spans.

    An empty list means the detector found nothing. Order follows opf's own
    output order (left-to-right in the input).
    """
    if not text:
        return []
    result = get_redactor().redact(text)
    return [
        Span(
            label=s.label,
            start=s.start,
            end=s.end,
            text=s.text,
            placeholder=s.placeholder,
        )
        for s in result.detected_spans
    ]
