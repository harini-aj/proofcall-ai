import pytest

from src.security.pii_redactor import redact_pii


@pytest.mark.parametrize(
    "phone_number",
    [
        "212-555-0123",
        "(212) 555-0123",
        "+1 (212) 555-0123",
        "212.555.0123",
        "212 555 0123",
    ],
)
def test_redacts_phone_number_formats(phone_number):
    assert redact_pii(phone_number) == "[REDACTED_PHONE]"


@pytest.mark.parametrize(
    "email_address",
    [
        "agent@example.com",
        "first.last+tag@example.co.uk",
        "agent_2@support.example.org",
    ],
)
def test_redacts_email_formats(email_address):
    assert redact_pii(email_address) == "[REDACTED_EMAIL]"


@pytest.mark.parametrize(
    "ssn",
    [
        "123-45-6789",
        "123 45 6789",
    ],
)
def test_redacts_ssn_formats(ssn):
    assert redact_pii(ssn) == "[REDACTED_SSN]"


@pytest.mark.parametrize(
    "credit_card",
    [
        "4111 1111 1111 1111",
        "4111-1111-1111-1111",
        "4111111111111111",
    ],
)
def test_redacts_credit_card_formats(credit_card):
    assert redact_pii(credit_card) == "[REDACTED_CREDIT_CARD]"


def test_redacts_pii_embedded_in_conversation_text():
    conversation = (
        "Customer: My phone is (212) 555-0123 and my email is agent@example.com. "
        "My SSN is 123 45 6789, and my card is 4111-1111-1111-1111."
    )

    assert redact_pii(conversation) == (
        "Customer: My phone is [REDACTED_PHONE] and my email is [REDACTED_EMAIL]. "
        "My SSN is [REDACTED_SSN], and my card is [REDACTED_CREDIT_CARD]."
    )
