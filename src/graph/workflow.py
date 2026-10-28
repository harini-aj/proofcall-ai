"""LangGraph pipeline node functions.

Each node takes the pipeline state and returns only the fields it changes.
"""

from __future__ import annotations

import logging
from pathlib import Path

from functools import lru_cache

from langgraph.graph import END, START, StateGraph
from langsmith import traceable
from sqlalchemy.engine import Engine

from src.agents.intake import run_intake
from src.agents.qa_scoring import run_qa_scoring
from src.agents.report import compile_report, persist_report
from src.agents.summarization import run_summarization
from src.agents.transcription import run_transcription
from src.graph.state import PipelineState
from src.security.injection_detector import detect_injection
from src.security.pii_redactor import redact_pii

logger = logging.getLogger(__name__)

STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_FLAGGED = "flagged_for_review"


def _describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


def _cleanup_temp_file(state: PipelineState) -> None:
    intake = state.get("intake")
    if intake is not None and intake.temp_file_path:
        Path(intake.temp_file_path).unlink(missing_ok=True)


@traceable(name="intake_step")
def intake_step(state: PipelineState) -> PipelineState:
    try:
        return {"intake": run_intake(state["audio_input"])}
    except Exception as error:
        logger.exception("Intake failed")
        return {"error": _describe(error), "status": STATUS_FAILED}


@traceable(name="transcription_node")
def transcription_node(state: PipelineState) -> PipelineState:
    try:
        return {"transcription": run_transcription(state["intake"])}
    except Exception as error:
        logger.exception("Transcription failed")
        return {"error": _describe(error), "status": STATUS_FAILED}


@traceable(name="injection_check_node")
def injection_check_node(state: PipelineState) -> PipelineState:
    transcription = state.get("transcription")
    if transcription is None:
        return {}
    text = "\n".join(
        [transcription.transcript_text, *(s.text for s in transcription.segments)]
    )
    detected, patterns = detect_injection(text)
    if detected:
        _cleanup_temp_file(state)
        return {
            "status": STATUS_FLAGGED,
            "error": "Possible prompt injection detected: " + ", ".join(patterns),
        }
    return {}


@traceable(name="pii_redaction_node")
def pii_redaction_node(state: PipelineState) -> PipelineState:
    transcription = state["transcription"]
    segments = [
        segment.model_copy(update={"text": redact_pii(segment.text)})
        for segment in transcription.segments
    ]
    redacted = transcription.model_copy(
        update={
            "transcript_text": redact_pii(transcription.transcript_text),
            "segments": segments,
        }
    )
    return {"transcription": redacted}


@traceable(name="summarize_and_qa_node")
def summarize_and_qa_node(state: PipelineState) -> PipelineState:
    transcription = state["transcription"]
    update: PipelineState = {}
    errors: list[str] = []

    try:
        summary = run_summarization(transcription)
        update["summary"] = summary
    except Exception as error:
        logger.exception("Summarization failed")
        errors.append(_describe(error))
    else:
        try:
            update["qa_scores"] = run_qa_scoring(transcription, summary)
        except Exception as error:
            logger.exception("QA scoring failed")
            errors.append(_describe(error))

    if errors:
        update["error"] = "; ".join(errors)
    return update


def _finalize_report(
    state: PipelineState, status: str, engine: Engine | None = None
) -> PipelineState:
    try:
        report = compile_report(
            state["intake"],
            state["transcription"],
            state["summary"],
            state["qa_scores"],
        )
        audio_input = state.get("audio_input")
        persist_report(
            report,
            status=status,
            audio_filename=audio_input.filename if audio_input else None,
            engine=engine,
        )
    except Exception as error:
        logger.exception("Report generation failed")
        return {"error": _describe(error), "status": STATUS_FAILED}
    finally:
        _cleanup_temp_file(state)
    return {"report": report, "status": status}


@traceable(name="report_node")
def report_node(state: PipelineState) -> PipelineState:
    return _finalize_report(state, STATUS_COMPLETED)


@traceable(name="supervisor_review_node")
def supervisor_review_node(state: PipelineState) -> PipelineState:
    return _finalize_report(state, STATUS_FLAGGED)


@traceable(name="error_node")
def error_node(state: PipelineState) -> PipelineState:
    _cleanup_temp_file(state)
    intake = state.get("intake")
    message = state.get("error")
    if not message and intake is not None and intake.error:
        message = intake.error
    # An injection flag must stay "flagged_for_review", not become "failed".
    status = STATUS_FLAGGED if state.get("status") == STATUS_FLAGGED else STATUS_FAILED
    return {"status": status, "error": message or "Unknown pipeline error"}


CRITICAL_SEVERITY = "critical"

NODE_INTAKE = "intake_step"
NODE_TRANSCRIBE = "transcribe_step"
NODE_INJECTION = "injection_check_step"
NODE_PII = "pii_redact_step"
NODE_ANALYSIS = "summarize_and_qa_step"
NODE_REPORT = "report_step"
NODE_SUPERVISOR = "supervisor_step"
NODE_ERROR = "error_step"


# Router return values; each maps to a graph node in the path maps below.
ROUTE_TRANSCRIBE = "transcribe"
ROUTE_PII = "pii_redact"
ROUTE_REPORT = "report"
ROUTE_SUPERVISOR = "supervisor_review"
ROUTE_ERROR = "error"


def route_after_intake(state: PipelineState) -> str:
    intake = state.get("intake")
    if state.get("status") == STATUS_FAILED or intake is None:
        return ROUTE_ERROR
    return ROUTE_TRANSCRIBE if intake.validation_passed else ROUTE_ERROR


def route_after_injection(state: PipelineState) -> str:
    if state.get("status") in (STATUS_FLAGGED, STATUS_FAILED):
        return ROUTE_ERROR
    if state.get("transcription") is None:
        return ROUTE_ERROR
    return ROUTE_PII


def route_after_qa(state: PipelineState) -> str:
    summary, qa_scores = state.get("summary"), state.get("qa_scores")
    if state.get("error") or summary is None or qa_scores is None:
        return ROUTE_ERROR
    if any(
        flag.severity.lower() == CRITICAL_SEVERITY for flag in qa_scores.compliance_flags
    ):
        return ROUTE_SUPERVISOR
    return ROUTE_REPORT


route_after_analysis = route_after_qa


def compile_workflow(config=None, db_engine: Engine | None = None):
    """Build and compile the pipeline graph.

    ``db_engine`` is used for persistence; if omitted but ``config`` is given,
    the engine for ``config.db_path`` is used, otherwise the default engine.
    """
    if db_engine is None and config is not None:
        from src.database.connection import get_engine

        db_engine = get_engine(config.db_path)

    @traceable(name="report_node")
    def report(state: PipelineState) -> PipelineState:
        return _finalize_report(state, STATUS_COMPLETED, db_engine)

    @traceable(name="supervisor_review_node")
    def supervisor(state: PipelineState) -> PipelineState:
        return _finalize_report(state, STATUS_FLAGGED, db_engine)

    graph = StateGraph(PipelineState)
    graph.add_node(NODE_INTAKE, intake_step)
    graph.add_node(NODE_TRANSCRIBE, transcription_node)
    graph.add_node(NODE_INJECTION, injection_check_node)
    graph.add_node(NODE_PII, pii_redaction_node)
    graph.add_node(NODE_ANALYSIS, summarize_and_qa_node)
    graph.add_node(NODE_REPORT, report)
    graph.add_node(NODE_SUPERVISOR, supervisor)
    graph.add_node(NODE_ERROR, error_node)

    graph.add_edge(START, NODE_INTAKE)
    graph.add_conditional_edges(
        NODE_INTAKE,
        route_after_intake,
        {ROUTE_TRANSCRIBE: NODE_TRANSCRIBE, ROUTE_ERROR: NODE_ERROR},
    )
    graph.add_edge(NODE_TRANSCRIBE, NODE_INJECTION)
    graph.add_conditional_edges(
        NODE_INJECTION,
        route_after_injection,
        {ROUTE_PII: NODE_PII, ROUTE_ERROR: NODE_ERROR},
    )
    graph.add_edge(NODE_PII, NODE_ANALYSIS)
    graph.add_conditional_edges(
        NODE_ANALYSIS,
        route_after_qa,
        {
            ROUTE_REPORT: NODE_REPORT,
            ROUTE_SUPERVISOR: NODE_SUPERVISOR,
            ROUTE_ERROR: NODE_ERROR,
        },
    )
    for terminal in (NODE_REPORT, NODE_SUPERVISOR, NODE_ERROR):
        graph.add_edge(terminal, END)
    return graph.compile()


def build_workflow():
    return compile_workflow()


@lru_cache(maxsize=1)
def get_workflow():
    """Return the compiled workflow, building it once per process."""
    return build_workflow()
