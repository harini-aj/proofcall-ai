from unittest.mock import MagicMock, call
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.agents import summarization
from src.graph.state import (
    ResolutionStatus,
    SummaryResult,
    TranscriptionResult,
    TranscriptionSegment,
)


def _make_transcript():
    return TranscriptionResult(
        call_id=uuid4(),
        segments=[
            TranscriptionSegment(
                start=65.9,
                end=70.2,
                speaker="Customer",
                text="I need help with my account.",
                confidence=0.9,
            ),
            TranscriptionSegment(
                start=72,
                end=75,
                text="I can help with that.",
                confidence=0.95,
            ),
        ],
        transcript_text="I need help with my account. I can help with that.",
        average_confidence=0.925,
    )


def _make_summary(call_id):
    return SummaryResult(
        call_id=call_id,
        summary="The customer requested account assistance.",
        resolution_status=ResolutionStatus.RESOLVED,
    )


def test_secs_to_mmss_formats_elapsed_seconds():
    assert summarization.secs_to_mmss(65.9) == "01:05"


def test_run_summarization_formats_segments_and_sets_call_id(monkeypatch):
    transcript = _make_transcript()
    result = _make_summary(uuid4())
    calls = []

    class StructuredOutput:
        def invoke(self, messages):
            calls.append(messages)
            return result

    class FakeLLM:
        def with_structured_output(self, schema):
            assert schema is SummaryResult
            return StructuredOutput()

    monkeypatch.setattr(
        summarization,
        "load_config",
        lambda: SimpleNamespace(max_retries_per_node=2),
    )
    monkeypatch.setattr(summarization, "get_llm", lambda: FakeLLM())

    returned = summarization.run_summarization(transcript)

    assert returned is result
    assert returned.call_id == transcript.call_id
    assert calls[0][1].content == (
        "Transcript:\n"
        "[01:05-01:10] Customer: I need help with my account.\n"
        "[01:12-01:15] Unknown: I can help with that."
    )


def test_run_summarization_retries_with_exponential_backoff(monkeypatch):
    transcript = _make_transcript()
    invocation_count = 0
    sleeps = []

    class StructuredOutput:
        def invoke(self, messages):
            nonlocal invocation_count
            invocation_count += 1
            if invocation_count < 3:
                raise RuntimeError("temporary failure")
            return _make_summary(transcript.call_id)

    class FakeLLM:
        def with_structured_output(self, schema):
            return StructuredOutput()

    monkeypatch.setattr(
        summarization,
        "load_config",
        lambda: SimpleNamespace(max_retries_per_node=2),
    )
    monkeypatch.setattr(summarization, "get_llm", lambda: FakeLLM())
    monkeypatch.setattr(summarization.time, "sleep", sleeps.append)

    result = summarization.run_summarization(transcript)

    assert result.call_id == transcript.call_id
    assert invocation_count == 3
    assert sleeps == [1, 2]


def test_run_summarization_raises_after_retries_exhausted(monkeypatch):
    transcript = _make_transcript()
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.side_effect = Exception(
        "persistent failure"
    )
    sleep = MagicMock()

    monkeypatch.setattr(
        summarization,
        "load_config",
        lambda: SimpleNamespace(max_retries_per_node=2),
    )
    monkeypatch.setattr(summarization, "get_llm", lambda: llm)
    monkeypatch.setattr(summarization.time, "sleep", sleep)

    with pytest.raises(summarization.SummarizationError) as error:
        summarization.run_summarization(transcript)

    assert str(error.value) == "Summary generation failed after 3 attempts"
    assert isinstance(error.value.__cause__, Exception)
    assert llm.with_structured_output.return_value.invoke.call_count == 3
    assert sleep.call_args_list == [call(1), call(2)]
