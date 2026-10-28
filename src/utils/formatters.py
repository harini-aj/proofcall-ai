"""Format pipeline results as readable Markdown."""

from collections.abc import Mapping
import math
from typing import TypeAlias

from pydantic import BaseModel


_Data: TypeAlias = Mapping[str, object] | BaseModel

_SEVERITY_ICONS = {
    "low": "ℹ️",
    "medium": "⚠️",
    "high": "🔶",
    "critical": "🔴",
}


def secs_to_mmss(seconds: float) -> str:
    """Convert elapsed seconds to a zero-padded MM:SS string."""
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("seconds must be a finite, non-negative number")
    minutes, remaining_seconds = divmod(int(seconds), 60)
    return f"{minutes:02d}:{remaining_seconds:02d}"


def _mapping(value: object) -> Mapping[str, object]:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="python")
    if isinstance(value, Mapping):
        return value
    return {}


def _get(data: _Data, *keys: str, default: object = None) -> object:
    values = _mapping(data)
    for key in keys:
        value = values.get(key)
        if value is not None:
            return value
    return default


def _items(value: object) -> list[object]:
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _text(value: object, default: str = "Not provided") -> str:
    if value is None or value == "":
        return default
    return str(value)


def _humanize(value: object) -> str:
    return _text(value).replace("_", " ").title()


def format_summary(d: _Data) -> str:
    """Format summary fields as Markdown sections."""
    purpose = _text(_get(d, "call_purpose", "purpose", "summary"))
    discussion_points = _items(
        _get(d, "key_discussion_points", "discussion_points", "key_points")
    )
    action_items = _items(_get(d, "action_items"))
    resolution = _humanize(_get(d, "resolution_status", "resolution"))
    sentiment = _text(_get(d, "sentiment", "sentiment_trajectory"))
    entities = _items(_get(d, "entities"))

    points_markdown = (
        "\n".join(f"- {_text(point)}" for point in discussion_points)
        if discussion_points
        else "- None provided"
    )

    formatted_actions = []
    for action in action_items:
        action_data = _mapping(action)
        description = _text(action_data.get("description", action))
        details = []
        if action_data.get("owner") is not None:
            details.append(f"Owner: {action_data['owner']}")
        if action_data.get("due_date") is not None:
            details.append(f"Due: {action_data['due_date']}")
        suffix = f" ({'; '.join(details)})" if details else ""
        formatted_actions.append(f"- {description}{suffix}")
    actions_markdown = "\n".join(formatted_actions) or "- None"

    formatted_entities = []
    for entity in entities:
        entity_data = _mapping(entity)
        if entity_data:
            entity_type = _humanize(
                entity_data.get("entity_type", entity_data.get("type"))
            )
            value = _text(entity_data.get("value"))
            formatted_entities.append(f"- **{entity_type}:** {value}")
        else:
            formatted_entities.append(f"- {_text(entity)}")
    entities_markdown = "\n".join(formatted_entities) or "- None identified"

    return "\n".join(
        (
            "## Call Purpose",
            purpose,
            "",
            "## Key Discussion Points",
            points_markdown,
            "",
            "## Action Items",
            actions_markdown,
            "",
            "## Resolution Status",
            resolution,
            "",
            "## Sentiment",
            sentiment,
            "",
            "## Entities",
            entities_markdown,
        )
    )


def format_qa(d: _Data) -> str:
    """Format QA scores, rationales, evidence, and compliance flags as Markdown."""
    overall_score = _text(_get(d, "overall_score"))
    dimension_scores = _items(_get(d, "dimension_scores"))
    compliance_flags = _items(_get(d, "compliance_flags"))

    formatted_dimensions = []
    for dimension in dimension_scores:
        dimension_data = _mapping(dimension)
        name = _humanize(dimension_data.get("dimension"))
        score = _text(dimension_data.get("score"))
        rationale = _text(dimension_data.get("rationale"))
        section = f"### {name}: {score}/5\n{rationale}"
        evidence = _items(dimension_data.get("evidence"))
        if evidence:
            section += "\n\nEvidence:\n" + "\n".join(
                f"- {_text(item)}" for item in evidence
            )
        formatted_dimensions.append(section)
    dimensions_markdown = "\n\n".join(formatted_dimensions) or "No dimension scores provided."

    formatted_flags = []
    for flag in compliance_flags:
        flag_data = _mapping(flag)
        severity = _text(flag_data.get("severity"), default="unknown").lower()
        icon = _SEVERITY_ICONS.get(severity, "ℹ️")
        flag_type = _humanize(flag_data.get("flag_type"))
        description = _text(flag_data.get("description"))
        entry = f"- {icon} **{severity.title()} — {flag_type}:** {description}"
        if flag_data.get("evidence") is not None:
            entry += f"\n  - Evidence: {flag_data['evidence']}"
        formatted_flags.append(entry)
    flags_markdown = "\n".join(formatted_flags) or "No compliance issues detected."

    return "\n".join(
        (
            "# QA Assessment",
            f"## Overall Score: {overall_score}/5",
            "",
            "## Dimension Scores and Justifications",
            dimensions_markdown,
            "",
            "## Compliance Flags",
            flags_markdown,
        )
    )
