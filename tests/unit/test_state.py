from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.graph.state import (
    AudioInput,
    CallReport,
    IntakeResult,
    PipelineState,
    QADimensionScore,
    QAScoreResult,
    ResolutionStatus,
    SummaryResult,
    TranscriptionSegment,
    TranscriptionResult,
)


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_transcription_segment_rejects_out_of_range_confidence(confidence):
    with pytest.raises(ValidationError):
        TranscriptionSegment(
            start=0,
            end=1,
            text="Hello",
            confidence=confidence,
        )


@pytest.mark.parametrize("score", [0, 6])
def test_qa_dimension_score_rejects_out_of_range_score(score):
    with pytest.raises(ValidationError):
        QADimensionScore(
            dimension="communication",
            score=score,
            rationale="Test score",
        )


@pytest.mark.parametrize("score", [0.99, 5.01])
def test_qa_result_rejects_out_of_range_overall_score(score):
    with pytest.raises(ValidationError):
        QAScoreResult(
            call_id=uuid4(),
            overall_score=score,
            assessment_confidence=0.8,
        )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("resolved", ResolutionStatus.RESOLVED),
        ("unresolved", ResolutionStatus.UNRESOLVED),
        ("escalated", ResolutionStatus.ESCALATED),
    ],
)
def test_resolution_status_values(value, expected):
    assert ResolutionStatus(value) is expected


def test_pipeline_state_has_optional_pipeline_fields():
    assert PipelineState.__total__ is False
    assert set(PipelineState.__annotations__) == {
        "audio_input",
        "intake",
        "transcription",
        "summary",
        "qa_scores",
        "report",
        "error",
        "status",
    }
    assert PipelineState.__annotations__ == {
        "audio_input": AudioInput,
        "intake": IntakeResult,
        "transcription": TranscriptionResult,
        "summary": SummaryResult,
        "qa_scores": QAScoreResult,
        "report": CallReport,
        "error": str,
        "status": str,
    }
