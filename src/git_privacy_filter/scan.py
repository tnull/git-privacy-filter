"""Thin wrapper around OpenAI's ``opf`` model.

We keep the interface narrow — just ``scan_text(text) -> list[Span]`` — and
hide opf's concrete types behind our own :class:`Span` dataclass. That keeps
downstream modules independent of opf's (still-evolving) API and gives tests
a trivial seam: :func:`set_redactor` swaps in a fake so the unit suite never
has to load the real ~17 GB model.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from typing import Any

from git_privacy_filter.gitshell import AddedLine

__all__ = [
    "Finding",
    "Span",
    "get_redactor",
    "scan_added_lines",
    "scan_text",
    "set_redactor",
]


@dataclass(frozen=True, slots=True)
class Span:
    """A single detected privacy-sensitive span in some input text.

    ``start``/``end`` are character offsets into the input string — matching
    Python's native string indexing, which is what opf returns. For pure-ASCII
    content (the common case for code and config files), characters and bytes
    coincide.
    """

    label: str
    start: int
    end: int
    text: str
    placeholder: str


@dataclass(frozen=True, slots=True)
class Finding:
    """A :class:`Span` attributed back to the file and line it came from."""

    path: str
    line_no: int
    col: int
    span: Span


_redactor: Any = None


def _load_default_redactor() -> Any:
    """Instantiate the real ``opf.OPF`` singleton.

    Imported lazily so ``import git_privacy_filter.scan`` stays cheap — in
    particular, so tests and the CLI's ``--help`` don't pay for pulling in
    torch + opf's tokenizer.

    Device selection: opf's own default triggers a full CUDA init on
    ``OPF()``, which crashes on CPU-only boxes (no driver). We pick the
    device ourselves: honor ``$GIT_PRIVACY_FILTER_DEVICE`` if set, else use
    CUDA only when ``torch.cuda.is_available()`` returns True (that call is
    safe on machines without a driver — it returns False without raising).
    """
    import os

    from opf import OPF  # local import: torch is heavy

    device = os.environ.get("GIT_PRIVACY_FILTER_DEVICE")
    if device is None:
        import torch

        device = "cuda" if torch.cuda.is_available() else "cpu"
    return OPF(device=device)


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


def scan_added_lines(lines: list[AddedLine]) -> list[Finding]:
    """Scan every added line and return findings tagged with ``path:line:col``.

    Lines are grouped by path so each file produces one call to the detector
    (cheaper than one call per line, and also gives opf more context). Per
    file, the added lines are joined with ``\\n`` into a single blob; the
    resulting span offsets are then mapped back to the originating
    :class:`AddedLine` via a per-file line-start table, so a detection in the
    third added line points at that line's original ``line_no``, not at the
    byte offset within the joined blob.
    """
    findings: list[Finding] = []
    for path, file_lines in _group_by_path(lines).items():
        blob, line_starts = _join_with_line_starts(file_lines)
        for span in scan_text(blob):
            idx = bisect.bisect_right(line_starts, span.start) - 1
            line = file_lines[max(idx, 0)]
            col = span.start - line_starts[max(idx, 0)] + 1
            findings.append(
                Finding(path=path, line_no=line.line_no, col=col, span=span)
            )
    return findings


def _group_by_path(lines: list[AddedLine]) -> dict[str, list[AddedLine]]:
    """Preserve first-seen order so the output is deterministic per-test."""
    grouped: dict[str, list[AddedLine]] = {}
    for ln in lines:
        grouped.setdefault(ln.path, []).append(ln)
    return grouped


def _join_with_line_starts(
    file_lines: list[AddedLine],
) -> tuple[str, list[int]]:
    """Return the joined blob and the character offset where each line starts."""
    parts: list[str] = []
    starts: list[int] = []
    cursor = 0
    for ln in file_lines:
        starts.append(cursor)
        parts.append(ln.text)
        cursor += len(ln.text) + 1  # +1 for the "\n" join
    return "\n".join(parts), starts
