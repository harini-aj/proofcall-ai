import pytest

from src.graph.state import (
    ActionItem,
    ComplianceFlag,
    Entity,
    QADimensionScore,
    QAScoreResult,
    ResolutionStatus,
    SummaryResult,
)
from src.utils.formatters import format_qa, format_summary, secs_to_mmss


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "00:00"), (65.9, "01:05"), (90, "01:30"), (3600, "60:00")],
)
def test_secs_to_mmss(seconds, expected):
    assert secs_to_mmss(seconds) == expected


@pytest.mark.parametrize("seconds", [-1, float("inf"), float("nan")])
def test_secs_to_mmss_rejects_invalid_seconds(seconds):
    with pytest.raises(ValueError, match="finite, non-negative"):
        secs_to_mmss(seconds)


def test_format_summary_formats_all_sections_from_schema():
    summary = SummaryResult(
        call_id="00000000-0000-0000-0000-000000000001",
        summary="Resolve a billing question",
        resolution_status=ResolutionStatus.RESOLVED,
        action_items=[
            ActionItem(description="Send the corrected invoice", owner="Agent")
        ],
        entities=[Entity(entity_type="product", value="Premium plan")],
    )

    markdown = format_summary(
        {
            **summary.model_dump(),
            "key_discussion_points": ["Customer disputed a charge"],
            "sentiment": "Concerned to reassured",
        }
    )

    assert "## Call Purpose\nResolve a billing question" in markdown
    assert "- Customer disputed a charge" in markdown
    assert "- Send the corrected invoice (Owner: Agent)" in markdown
    assert "## Resolution Status\nResolved" in markdown
    assert "## Sentiment\nConcerned to reassured" in markdown
    assert "- **Product:** Premium plan" in markdown


def test_format_summary_shows_sections_when_optional_data_is_missing():
    markdown = format_summary({"summary": "Help the caller"})

    for section in (
        "## Call Purpose",
        "## Key Discussion Points",
        "## Action Items",
        "## Resolution Status",
        "## Sentiment",
        "## Entities",
    ):
        assert section in markdown
    assert "None identified" in markdown


def test_format_qa_formats_scores_evidence_and_severity_icons():
    result = QAScoreResult(
        call_id="00000000-0000-0000-0000-000000000001",
        overall_score=4.2,
        dimension_scores=[
            QADimensionScore(
                dimension="problem_resolution",
                score=4,
                rationale="The agent gave a clear next step.",
                evidence=["[01:05] I will send the invoice today."],
            )
        ],
        compliance_flags=[
            ComplianceFlag(
                flag_type="disclosure",
                severity="low",
                description="Disclosure was incomplete.",
                evidence="[00:30] The required detail was not stated.",
            ),
            ComplianceFlag(
                flag_type="verification",
                severity="medium",
                description="Identity verification was skipped.",
            ),
            ComplianceFlag(
                flag_type="procedure",
                severity="high",
                description="Required process was not followed.",
            ),
            ComplianceFlag(
                flag_type="privacy",
                severity="critical",
                description="Sensitive information was disclosed.",
            ),
        ],
        assessment_confidence=0.9,
    )

    markdown = format_qa(result)

    assert "## Overall Score: 4.2/5" in markdown
    assert "### Problem Resolution: 4/5" in markdown
    assert "The agent gave a clear next step." in markdown
    assert "[01:05] I will send the invoice today." in markdown
    for icon in ("ℹ️", "⚠️", "🔶", "🔴"):
        assert icon in markdown
    assert "Sensitive information was disclosed." in markdown


def test_format_qa_shows_no_issues_message_for_empty_flags():
    markdown = format_qa(
        {
            "overall_score": 5.0,
            "dimension_scores": [],
            "compliance_flags": [],
        }
    )

    assert "No compliance issues detected." in markdown
