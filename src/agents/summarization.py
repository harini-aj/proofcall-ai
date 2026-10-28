"""Generate structured call summaries from transcriptions."""

import time

from langchain_core.messages import HumanMessage, SystemMessage

from src.graph.state import SummaryResult, TranscriptionResult
from src.utils.config import load_config
from src.utils.llm_factory import get_llm


class SummarizationError(RuntimeError):
    """Raised when summary generation fails after all retries."""


def secs_to_mmss(seconds: float) -> str:
    """Format seconds as minutes and seconds."""
    minutes, remaining_seconds = divmod(int(seconds), 60)
    return f"{minutes:02d}:{remaining_seconds:02d}"


def format_transcript(transcript: TranscriptionResult) -> str:
    return "\n".join(
        (
            f"[{secs_to_mmss(segment.start)}-{secs_to_mmss(segment.end)}] "
            f"{segment.speaker or 'Unknown'}: {segment.text}"
        )
        for segment in transcript.segments
    )


def run_summarization(transcript: TranscriptionResult) -> SummaryResult:
    """Summarize a transcript, retrying failed structured-output requests."""
    max_retries = load_config().max_retries_per_node
    formatted_transcript = format_transcript(transcript)
    messages = [
        SystemMessage(
            content=(
                "Summarize the call using only information supported by the "
                "transcript. Provide: a one-sentence call_purpose; 3-7 "
                "key_discussion_points; the resolution status; action items; "
                "named entities; and the customer's sentiment trajectory from "
                "start to end of the call (for example 'frustrated at start, "
                "satisfied at end'). Do not invent missing details."
            )
        ),
        HumanMessage(content=f"Transcript:\n{formatted_transcript}"),
    ]

    llm = None
    for attempt in range(max_retries + 1):
        try:
            if llm is None:
                llm = get_llm()
            result = llm.with_structured_output(SummaryResult).invoke(messages)
            result.call_id = transcript.call_id
            return result
        except Exception as error:
            if attempt == max_retries:
                raise SummarizationError(
                    f"Summary generation failed after {attempt + 1} attempts"
                ) from error
            time.sleep(min(2**attempt, 10))

    raise SummarizationError("Summary generation failed without an attempt")
