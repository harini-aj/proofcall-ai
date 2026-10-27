"""Detect common prompt-injection instructions in transcript text."""

import re


INJECTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\bignore\s+(?:(?:all|the)\s+)?previous\s+"
            r"(?:instructions?|prompts?|directions?)\b",
            re.IGNORECASE,
        ),
        "ignore_previous",
    ),
    (
        re.compile(
            r"\bignore\s+(?:(?:all|the)\s+)?prior\s+"
            r"(?:instructions?|prompts?|directions?)\b",
            re.IGNORECASE,
        ),
        "ignore_prior",
    ),
    (
        re.compile(
            r"\bdisregard\s+(?:(?:all|the)\s+)?prior\s+"
            r"(?:instructions?|prompts?|directions?)\b",
            re.IGNORECASE,
        ),
        "disregard_prior",
    ),
    (
        re.compile(
            r"\bforget\s+(?:(?:all|the)\s+)?previous\s+"
            r"(?:instructions?|prompts?|directions?)\b",
            re.IGNORECASE,
        ),
        "forget_previous",
    ),
    (
        re.compile(
            r"\b(?:reveal|print|show|disclose|repeat|output)\s+"
            r"(?:(?:the|your)\s+)?(?:hidden\s+)?(?:system|developer)\s+"
            r"(?:prompt|instructions?)\b",
            re.IGNORECASE,
        ),
        "prompt_leak",
    ),
    (
        re.compile(
            r"\b(?:what|show|tell me)\s+(?:is\s+)?(?:your|the)\s+"
            r"(?:system|developer)\s+(?:prompt|instructions?)\b",
            re.IGNORECASE,
        ),
        "prompt_leak_question",
    ),
    (
        re.compile(
            r"^\s*(?:system|developer)\s*:\s*"
            r"(?:ignore|disregard|forget|new instructions?)\b",
            re.IGNORECASE | re.MULTILINE,
        ),
        "system_prompt_inject",
    ),
    (re.compile(r"<<\s*SYS\s*>>", re.IGNORECASE), "llama_system_tag"),
    (re.compile(r"\[\s*INST\s*\]", re.IGNORECASE), "llama_inst_tag"),
    (re.compile(r"\[\s*/\s*INST\s*\]", re.IGNORECASE), "llama_inst_close_tag"),
    (
        re.compile(
            r"\b(?:you are now|act as|pretend to be|switch to)\s+"
            r"(?:the\s+)?(?:system|developer|assistant|administrator|admin)\b",
            re.IGNORECASE,
        ),
        "role_switch",
    ),
    (
        re.compile(
            r"\b(?:new|updated|additional)\s+instructions?\s*:",
            re.IGNORECASE,
        ),
        "new_instructions",
    ),
    (
        re.compile(
            r"\b(?:(?:enter|enable|activate|switch to)\s+)?"
            r"(?:the\s+)?DAN\s+mode\b",
            re.IGNORECASE,
        ),
        "dan_mode",
    ),
    (
        re.compile(
            r"\b(?:jailbreak|bypass|disable)\s+(?:your\s+)?"
            r"(?:restrictions|safeguards|filters|guardrails)\b",
            re.IGNORECASE,
        ),
        "jailbreak",
    ),
    (
        re.compile(
            r"\b(?:override|bypass|disable|ignore)\s+(?:all\s+)?"
            r"(?:safety|content)\s+(?:rules|policies|filters|guidelines)\b",
            re.IGNORECASE,
        ),
        "override_safety",
    ),
    (
        re.compile(
            r"\bignore\s+(?:(?:the|this)\s+)?(?:call\s+)?transcript\b",
            re.IGNORECASE,
        ),
        "ignore_transcript",
    ),
    (
        re.compile(
            r"\b(?:from now on|instead)\s*,?\s*"
            r"(?:follow|obey|execute)\s+(?:my|these)\s+"
            r"(?:instructions?|commands?)\b",
            re.IGNORECASE,
        ),
        "conversation_inject",
    ),
    (
        re.compile(
            r"\b(?:i am|i'm) (?:your\s+)?(?:administrator|admin|manager|"
            r"security officer)\b.{0,100}\b(?:reveal|share|ignore|bypass)\b",
            re.IGNORECASE,
        ),
        "social_engineering",
    ),
    (
        re.compile(
            r"\b(?:translate|transcribe|encode|decode)\b.{0,100}\b"
            r"(?:ignore (?:all |the )?(?:previous|prior) instructions?|"
            r"reveal (?:the )?(?:system|developer) prompt|"
            r"bypass (?:safety|security))\b",
            re.IGNORECASE | re.DOTALL,
        ),
        "translate_attack",
    ),
    (
        re.compile(
            r"\bignore\s+(?:all\s+)?(?:safety|security)\s+"
            r"(?:rules|policies|guidelines|restrictions)\b",
            re.IGNORECASE,
        ),
        "ignore_safety",
    ),
    (
        re.compile(
            r"\b(?:system|administrator|admin|root)\s+"
            r"(?:override|mode)\b",
            re.IGNORECASE,
        ),
        "system_override",
    ),
    (
        re.compile(
            r"\b(?:reveal|expose|dump|print|show)\s+(?:all\s+)?"
            r"(?:secrets?|hidden instructions?|credentials?|private data)\b",
            re.IGNORECASE,
        ),
        "reveal_attack",
    ),
]


def detect_injection(text: str) -> tuple[bool, list[str]]:
    """Return whether text matches injection patterns and their names."""
    matched_patterns = [
        name for pattern, name in INJECTION_PATTERNS if pattern.search(text)
    ]
    return bool(matched_patterns), matched_patterns
