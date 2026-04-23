"""Tier-3 tests — load the actual opf model and verify detection.

Opt-in: skipped unless ``pytest -m real_model`` is passed. Requires opf to
be installed (``uv sync``) and the model to be downloaded into
``~/.opf/privacy_filter`` (see ``git-privacy-filter doctor`` for a preflight).

These tests pin the *behavioral contract* — "opf flags an AWS access key as
``secret``" — so an upstream model update that regresses a category shows
up here rather than as a silent false-negative at hook runtime.

Each fixture uses patterns that are obviously fake to humans and that
established secret scanners (GitHub's, for one) recognize as test/example
credentials — see the comment at the top of each fixture.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from git_privacy_filter import scan
from git_privacy_filter.scan import scan_text

pytestmark = pytest.mark.real_model

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "real_model"


@pytest.fixture(scope="module")
def real_opf_redactor() -> Iterator[None]:
    """Load the real opf model once per module and install it as the singleton.

    Skips (rather than fails) when opf isn't installed or the model can't
    load — this way developers who haven't run ``uv sync`` yet get a clear
    skip reason instead of a confusing ImportError.
    """
    try:
        from opf import OPF
    except ImportError as e:
        pytest.skip(f"opf not installed ({e}); run `uv sync`")
    try:
        # Force CPU so the suite runs on developer laptops and CI without a GPU.
        # When $GIT_PRIVACY_FILTER_TEST_DEVICE is set (e.g. to "cuda"), honor that.
        import os

        device = os.environ.get("GIT_PRIVACY_FILTER_TEST_DEVICE", "cpu")
        redactor = OPF(device=device)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"opf model failed to load: {e}")
    scan.set_redactor(redactor)
    try:
        yield
    finally:
        scan.set_redactor(None)


@pytest.mark.parametrize(
    "fixture_file,acceptable_labels",
    [
        # Each credential fixture lists the labels we're happy to see. A
        # webhook URL is ALSO a URL, so opf classifying it as `private_url`
        # instead of `secret` still gives the blocking behavior we want —
        # the assertion reflects that rather than pretending the model has
        # a hard rule.
        ("aws_key.env", {"secret"}),
        ("github_pat.txt", {"secret"}),
        ("stripe_key.py", {"secret"}),
        ("slack_webhook.yaml", {"secret", "private_url"}),
        ("db_url.env", {"secret", "private_url"}),
        ("private_key.pem", {"secret"}),
        ("bearer_header.sh", {"secret"}),
        ("openai_key.env", {"secret"}),
        # PII — one category each, no ambiguity worth allowing
        ("email_in_csv.csv", {"private_email"}),
        ("phone_in_vcard.vcf", {"private_phone"}),
        ("name_in_readme.md", {"private_person"}),
        ("address_in_invoice.txt", {"private_address"}),
        ("dob_in_form.json", {"private_date"}),
    ],
)
def test_real_model_flags_expected_category(
    real_opf_redactor: None,
    fixture_file: str,
    acceptable_labels: set[str],
) -> None:
    """The fixture must produce at least one span whose label is in the
    acceptable set.

    Parametrized so each fixture shows up as its own test result: if opf's
    handling of (say) Slack webhooks regresses, we see a single red test
    naming that fixture, not a monolithic "real-model tests failed".
    """
    text = (FIXTURE_DIR / fixture_file).read_text()
    spans = scan_text(text)
    labels = {s.label for s in spans}
    overlap = labels & acceptable_labels
    assert overlap, (
        f"expected opf to flag {fixture_file} with any of "
        f"{sorted(acceptable_labels)!r}; got labels: {sorted(labels)}"
    )


def test_real_model_returns_no_spans_on_clean_prose(
    real_opf_redactor: None,
) -> None:
    """Sanity check the other direction — plain code comments and Lorem Ipsum
    shouldn't trigger any category. Catches over-firing regressions like the
    model flagging every capitalized word as a name.
    """
    text = (FIXTURE_DIR / "clean_prose.txt").read_text()
    spans = scan_text(text)
    assert spans == [], (
        f"expected clean prose to have no spans, got: "
        f"{[(s.label, s.text) for s in spans]}"
    )
