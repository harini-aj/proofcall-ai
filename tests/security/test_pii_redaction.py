import re

import pytest

from src.security import pii_redactor


@pytest.mark.parametrize(
    ("value", "placeholder"),
    [
        ("123-45-6789", "[REDACTED_SSN]"),
        ("4111 1111 1111 1111", "[REDACTED_CREDIT_CARD]"),
        ("agent@example.com", "[REDACTED_EMAIL]"),
        ("+1 (212) 555-0123", "[REDACTED_PHONE]"),
    ],
)
def test_redact_pii_replaces_each_supported_type(value, placeholder):
    assert pii_redactor.redact_pii(f"Contact: {value}") == f"Contact: {placeholder}"


def test_redact_pii_replaces_multiple_values_right_to_left():
    text = "Call 212-555-0123 or email help@example.com; SSN 123-45-6789."

    assert pii_redactor.redact_pii(text) == (
        "Call [REDACTED_PHONE] or email [REDACTED_EMAIL]; "
        "SSN [REDACTED_SSN]."
    )


def test_redact_pii_preserves_text_without_pii():
    text = "Please call our support team to discuss your recent order."

    assert pii_redactor.redact_pii(text) == text


def test_redact_pii_keeps_match_with_earlier_start_when_ranges_overlap(monkeypatch):
    monkeypatch.setattr(
        pii_redactor,
        "PII_PATTERNS",
        [
            (re.compile(r"abcdef"), "SSN"),
            (re.compile(r"cdefgh"), "EMAIL"),
        ],
    )

    assert pii_redactor.redact_pii("abcdefghi") == "[REDACTED_SSN]ghi"
