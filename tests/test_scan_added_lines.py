"""Tests for :func:`git_privacy_filter.scan.scan_added_lines` — the offset
mapper that takes :class:`AddedLine` tuples from the git diff, runs the
detector against them, and maps byte offsets back to ``(file, line, col)``.
"""

from __future__ import annotations

from git_privacy_filter.gitshell import AddedLine
from git_privacy_filter.scan import Finding, Span, scan_added_lines

from tests.conftest import FakeOpfRedactor, FakeOpfSpan


def test_empty_input_returns_no_findings(fake_opf_redactor: FakeOpfRedactor) -> None:
    assert scan_added_lines([]) == []


def test_offset_maps_to_the_first_line_when_span_is_in_first_line(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """A span at offset 4-9 in "AKIAsecret..." falls in the first added line."""
    fake_opf_redactor.spans = [
        FakeOpfSpan(
            label="secret",
            start=4,
            end=9,
            text="secre",
            placeholder="<SECRET>",
        ),
    ]

    findings = scan_added_lines(
        [
            AddedLine(path="k.env", line_no=1, text="AKIAsecretABC"),
            AddedLine(path="k.env", line_no=2, text="unrelated"),
        ]
    )

    assert findings == [
        Finding(
            path="k.env",
            line_no=1,
            col=5,  # 4 (char offset) + 1 (1-indexed col)
            span=Span(
                label="secret",
                start=4,
                end=9,
                text="secre",
                placeholder="<SECRET>",
            ),
        )
    ]


def test_offset_maps_to_the_second_line_when_span_crosses_line_boundary(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """Blob is "first\\nhunter2\\n": byte 6 lands in line 2, col 1."""
    fake_opf_redactor.spans = [
        FakeOpfSpan(
            label="secret",
            start=6,
            end=13,
            text="hunter2",
            placeholder="<SECRET>",
        ),
    ]

    findings = scan_added_lines(
        [
            AddedLine(path="c.env", line_no=10, text="first"),
            AddedLine(path="c.env", line_no=11, text="hunter2"),
        ]
    )

    assert findings[0].line_no == 11
    assert findings[0].col == 1


def test_line_number_reflects_original_git_line_not_blob_position(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """If the git diff reports line numbers 100 and 200, findings must use
    those, not 1 and 2 from the local blob we feed opf.
    """
    fake_opf_redactor.spans = [
        FakeOpfSpan(label="secret", start=0, end=3, text="AKI", placeholder="<SECRET>"),
    ]

    findings = scan_added_lines(
        [
            AddedLine(path="f", line_no=100, text="AKIA..."),
            AddedLine(path="f", line_no=200, text="safe"),
        ]
    )

    assert findings[0].line_no == 100


def test_each_file_gets_its_own_redactor_call(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """Two files → two calls; spans from one don't bleed into the other."""
    calls: list[str] = []

    def _redact(text: str) -> list[FakeOpfSpan]:
        calls.append(text)
        # Only return spans for file "a.env"; "b.env" comes back clean.
        if text == "AKIAsecret":
            return [
                FakeOpfSpan(
                    label="secret",
                    start=0,
                    end=10,
                    text="AKIAsecret",
                    placeholder="<SECRET>",
                )
            ]
        return []

    fake_opf_redactor.redact_fn = _redact

    findings = scan_added_lines(
        [
            AddedLine(path="a.env", line_no=1, text="AKIAsecret"),
            AddedLine(path="b.env", line_no=1, text="safe content"),
        ]
    )

    assert len(calls) == 2  # one per file
    assert [f.path for f in findings] == ["a.env"]


def test_lines_are_joined_with_newline_not_concatenated_flat(
    fake_opf_redactor: FakeOpfRedactor,
) -> None:
    """If we joined lines without a separator, offsets would be wrong.
    ``"first"`` + ``"hunter2"`` = 12 chars, so offset 5 would be "hunter2"'s
    first char — but with "\\n" separator, offset 5 is the newline, and
    "hunter2" starts at offset 6. This test pins that.
    """
    fake_opf_redactor.redact_fn = lambda text: (
        [
            FakeOpfSpan(
                label="secret",
                start=6,
                end=13,
                text="hunter2",
                placeholder="<SECRET>",
            )
        ]
        if text == "first\nhunter2"
        else []
    )

    findings = scan_added_lines(
        [
            AddedLine(path="f", line_no=1, text="first"),
            AddedLine(path="f", line_no=2, text="hunter2"),
        ]
    )

    assert len(findings) == 1
    assert findings[0].span.text == "hunter2"
