from unittest.mock import MagicMock, call
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.agents import qa_scoring
from src.graph.state import (
    QADimensionScore,
    QAScoreResult,
    ResolutionStatus,
    SummaryResult,
    TranscriptionResult,
    TranscriptionSegment,
)


def _make_inputs():
    call_id = uuid4()
    transcript = TranscriptionResult(
        call_id=call_id,
        segments=[
            TranscriptionSegment(
                start=65,
                end=70,
                speaker="Agent",
                text="I can help with that.",
                confidence=0.95,
            )
        ],
        transcript_text="I can help with that.",
        average_confidence=0.95,
    )
    summary = SummaryResult(
        call_id=call_id,
        summary="The agent helped the customer.",
        resolution_status=ResolutionStatus.RESOLVED,
    )
    return transcript, summary


def _make_qa_result(call_id, overall_score=3.0, dimension_score=None):
    scores = {
        dimension: (
            dimension_score
            if dimension_score is not None
            else score
        )
        for dimension, score in {
            "professionalism": 5,
            "empathy": 4,
            "problem_resolution": 3,
            "compliance": 2,
            "communication_clarity": 1,
        }.items()
    }
    return QAScoreResult(
        call_id=call_id,
        dimension_scores=[
            QADimensionScore(
                dimension=dimension,
                score=score,
                rationale="Supported by the call.",
                evidence=["[01:05-01:10] I can help with that."],
            )
            for dimension, score in scores.items()
        ],
        overall_score=overall_score,
        compliance_flags=[],
        assessment_confidence=0.9,
    )


def test_qa_system_prompt_has_scoring_and_coaching_guidance():
    prompt = qa_scoring.QA_SYSTEM_PROMPT

    assert "A score of 3 is the baseline for competent handling" in prompt
    assert "Do not inflate scores" in prompt
    assert "PER-DIMENSION RUBRICS" in prompt
    assert "JUSTIFICATION AND EVIDENCE" in prompt
    assert "exact MM:SS timestamp" in prompt
    assert "voice of a real" in prompt
    assert "Flag only genuine procedural or compliance violations" in prompt
    assert "Never flag style preferences" in prompt
    assert "Short calls can be efficient and successful, not deficient" in prompt
    for dimension in qa_scoring.DIMENSION_WEIGHTS:
        assert f"\n{dimension.replace('_', ' ')}\n" in prompt.lower()
    for score in range(1, 6):
        assert f"\n{score} —" in prompt


def test_run_qa_scoring_includes_transcript_and_summary_and_recomputes_score(
    monkeypatch,
):
    transcript, summary = _make_inputs()
    result = _make_qa_result(transcript.call_id, overall_score=1.0)
    calls = []

    class StructuredOutput:
        def invoke(self, messages):
            calls.append(messages)
            return result

    class FakeLLM:
        def with_structured_output(self, schema):
            assert schema is QAScoreResult
            return StructuredOutput()

    monkeypatch.setattr(
        qa_scoring,
        "load_config",
        lambda: SimpleNamespace(max_retries_per_node=2),
    )
    monkeypatch.setattr(qa_scoring, "get_llm", lambda: FakeLLM())

    scored = qa_scoring.run_qa_scoring(transcript, summary)

    assert scored.call_id == transcript.call_id
    assert scored.overall_score == pytest.approx(3.0)
    assert result.overall_score == 1.0
    assert "[01:05-01:10] Agent: I can help with that." in calls[0][1].content
    assert "The agent helped the customer." in calls[0][1].content
    assert "resolved" in calls[0][1].content


def test_run_qa_scoring_ignores_llm_overall_score_when_all_dimensions_are_five(
    monkeypatch,
):
    transcript, summary = _make_inputs()
    llm_result = _make_qa_result(
        transcript.call_id,
        overall_score=3.0,
        dimension_score=5,
    )
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = llm_result

    monkeypatch.setattr(
        qa_scoring,
        "load_config",
        lambda: SimpleNamespace(max_retries_per_node=2),
    )
    monkeypatch.setattr(qa_scoring, "get_llm", lambda: llm)

    scored = qa_scoring.run_qa_scoring(transcript, summary)

    assert llm_result.overall_score == 3.0
    assert all(dimension.score == 5 for dimension in scored.dimension_scores)
    assert scored.overall_score == 5.0


def test_run_qa_scoring_retries_when_dimension_scores_are_incomplete(
    monkeypatch,
):
    transcript, summary = _make_inputs()
    result = _make_qa_result(transcript.call_id)
    result.dimension_scores.pop()
    invocation_count = 0
    sleeps = []

    class StructuredOutput:
        def invoke(self, messages):
            nonlocal invocation_count
            invocation_count += 1
            if invocation_count == 1:
                return result
            return _make_qa_result(transcript.call_id)

    class FakeLLM:
        def with_structured_output(self, schema):
            return StructuredOutput()

    monkeypatch.setattr(
        qa_scoring,
        "load_config",
        lambda: SimpleNamespace(max_retries_per_node=1),
    )
    monkeypatch.setattr(qa_scoring, "get_llm", lambda: FakeLLM())
    monkeypatch.setattr(qa_scoring.time, "sleep", sleeps.append)

    scored = qa_scoring.run_qa_scoring(transcript, summary)

    assert scored.overall_score == pytest.approx(3.0)
    assert invocation_count == 2
    assert sleeps == [1]


def test_run_qa_scoring_raises_after_retries_exhausted(monkeypatch):
    transcript, summary = _make_inputs()
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.side_effect = Exception(
        "persistent failure"
    )
    sleep = MagicMock()

    monkeypatch.setattr(
        qa_scoring,
        "load_config",
        lambda: SimpleNamespace(max_retries_per_node=2),
    )
    monkeypatch.setattr(qa_scoring, "get_llm", lambda: llm)
    monkeypatch.setattr(qa_scoring.time, "sleep", sleep)

    with pytest.raises(qa_scoring.QAScoringError, match="after 3 attempts"):
        qa_scoring.run_qa_scoring(transcript, summary)

    assert llm.with_structured_output.return_value.invoke.call_count == 3
    assert sleep.call_args_list == [call(1), call(2)]
