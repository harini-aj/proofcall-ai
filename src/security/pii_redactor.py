"""Detect and redact common personally identifiable information."""

import re


PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?<!\d)\d{3}(?:[- ]?\d{2})(?:[- ]?\d{4})(?!\d)"),
        "SSN",
    ),
    (
        re.compile(
            r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"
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
            r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?"
            r"(?:\(\d{2,4}\)|\d{2,4})[\s.-]*"
            r"\d{3,4}[\s.-]*\d{3,4}(?!\w)"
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
            -_PATTERN_PRIORITY[match[2]],
            match[1],
        ),
        reverse=True,
    )

    non_overlapping: list[tuple[int, int, str]] = []
    for match in matches:
        start, end, _ = match
        overlapping_indexes = [
            index
            for index, (selected_start, selected_end, _) in enumerate(non_overlapping)
            if start < selected_end and selected_start < end
        ]
        if overlapping_indexes:
            if any(non_overlapping[index][0] <= start for index in overlapping_indexes):
                continue
            for index in reversed(overlapping_indexes):
                non_overlapping.pop(index)
        non_overlapping.append(match)

    redacted = text
    for start, end, pii_type in sorted(non_overlapping, reverse=True):
        redacted = f"{redacted[:start]}[REDACTED_{pii_type}]{redacted[end:]}"
    return redacted
