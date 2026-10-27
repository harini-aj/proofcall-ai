"""Detect and redact common personally identifiable information."""

import re


PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?<!\d)\d{3}(?:[- ]?\d{2})(?:[- ]?\d{4})(?!\d)"),
        "SSN",
    ),
    (
        re.compile(
            r"(?<!\d)(?:\d{13,19}|"
            r"\d{4}(?:[ -]\d{4}){2}[ -]\d{1,3}|"
            r"\d{4}(?:[ -]\d{4}){3}(?:[ -]\d{1,3})?|"
            r"\d{4}[ -]\d{6}[ -]\d{5}|"
            r"\d{4}[ -]\d{6}[ -]\d{4}(?:[ -]\d{4})?)(?!\d)"
        ),
        "CREDIT_CARD",
    ),
    (
        re.compile(
            r"\b[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@"
            r"[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?"
            r"(?:\.[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?)+\b",
            re.IGNORECASE,
        ),
        "EMAIL",
    ),
    (
        re.compile(
            r"(?<!\w)(?:\+1[\s.-]?)?"
            r"(?:\(\d{3}\)[\s.-]?\d{3}[\s.-]\d{4}"
            r"|\d{3}[\s.-]\d{3}[\s.-]\d{4})(?!\w)"
        ),
        "PHONE",
    ),
]

_PATTERN_PRIORITY = {
    name: priority for priority, (_, name) in enumerate(PII_PATTERNS)
}


def redact_pii(text: str) -> str:
    """Replace detected PII with labeled placeholders."""
    matches: list[tuple[int, int, str]] = []
    for pattern, pii_type in PII_PATTERNS:
        matches.extend(
            (match.start(), match.end(), pii_type)
            for match in pattern.finditer(text)
        )

    matches.sort(
        key=lambda match: (
            match[0],
            -match[1],
            _PATTERN_PRIORITY[match[2]],
        )
    )

    non_overlapping: list[tuple[int, int, str]] = []
    for match in matches:
        start, end, _ = match
        if non_overlapping and start < non_overlapping[-1][1]:
            continue
        non_overlapping.append(match)

    redacted = text
    for start, end, pii_type in sorted(non_overlapping, reverse=True):
        redacted = f"{redacted[:start]}[REDACTED_{pii_type}]{redacted[end:]}"
    return redacted
