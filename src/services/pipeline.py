"""UI-facing wrapper around the compiled LangGraph workflow."""

from __future__ import annotations

import json
import logging
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from sqlalchemy import select

from src.agents.report import generate_report_json, generate_report_pdf
from src.database.connection import session_scope
from src.database.models import CallRecord
from src.graph.state import AudioInput, CallReport
from src.security.audit_logger import AuditLogger
from src.utils.config import load_config
from src.utils.formatters import format_qa, format_summary, secs_to_mmss

logger = logging.getLogger(__name__)

MAX_TEMP_FILES = 50
FRIENDLY_ERROR = "The call could not be processed. Please try again."

_temp_files: list[str] = []
_temp_lock = Lock()
_workflow = None
_audit: AuditLogger | None = None


@dataclass
class PipelineResult:
    status: str
    call_id: str | None = None
    error: str | None = None
    transcript: str = ""
    summary_md: str = ""
    qa_md: str = ""
    pdf_path: str | None = None
    json_path: str | None = None
    human_review: bool = False
    review_reasons: list[str] = field(default_factory=list)


def configure(workflow=None, audit_logger: AuditLogger | None = None) -> None:
    """Install the compiled workflow and audit logger built once at startup."""
    global _workflow, _audit
    _workflow = workflow
    _audit = audit_logger


def _get_workflow():
    global _workflow
    if _workflow is None:
        from src.graph.workflow import compile_workflow

        _workflow = compile_workflow(config=load_config())
    return _workflow


def _get_audit() -> AuditLogger:
    global _audit
    if _audit is None:
        _audit = AuditLogger()
    return _audit


def _register_temp_file(path: str) -> None:
    """Track a temp file; delete the oldest ones beyond MAX_TEMP_FILES."""
    with _temp_lock:
        _temp_files.append(path)
        while len(_temp_files) > MAX_TEMP_FILES:
            Path(_temp_files.pop(0)).unlink(missing_ok=True)


def _write_temp(content: bytes | str, call_id: str, suffix: str) -> str:
    data = content.encode("utf-8") if isinstance(content, str) else content
    with tempfile.NamedTemporaryFile(
        prefix=f"proofcall-{call_id}-", suffix=suffix, delete=False
    ) as handle:
        handle.write(data)
    _register_temp_file(handle.name)
    return handle.name


def format_transcript(report: CallReport) -> str:
    """One ``[MM:SS] Speaker: text`` line per segment, with low-confidence markers."""
    threshold = load_config().confidence_threshold
    lines = []
    for seg in report.transcription.segments:
        marker = " [LOW CONF]" if seg.confidence < threshold else ""
        lines.append(
            f"[{secs_to_mmss(seg.start)}] {seg.speaker or 'Speaker'}: {seg.text}{marker}"
        )
    return "\n".join(lines)


def review_reasons(status: str, report: CallReport | None) -> list[str]:
    reasons: list[str] = []
    if status == "flagged_for_review":
        reasons.append("Pipeline flagged this call for supervisor review")
    if report is not None:
        qa = report.qa_scores
        threshold = load_config().confidence_threshold
        if qa.assessment_confidence < threshold:
            reasons.append(
                f"Assessment confidence {qa.assessment_confidence:.2f} is below "
                f"{threshold:.2f}"
            )
        if any(f.severity.lower() == "critical" for f in qa.compliance_flags):
            reasons.append("Critical compliance flag raised")
    return reasons


def _user_message(error: str | None) -> str | None:
    """Hide raw exception text (``TypeError: ...``); keep validation messages."""
    if error and re.match(r"^[\w.]*(Error|Exception)\b", error):
        return FRIENDLY_ERROR
    return error


def _persist_without_report(call_id: str | None, status: str, filename: str) -> None:
    """Record failed/flagged calls that never produced a report."""
    if call_id is None:
        return
    try:
        with session_scope() as session:
            record = session.scalar(
                select(CallRecord).where(CallRecord.call_id == call_id)
            )
            if record is None:
                record = CallRecord(call_id=call_id)
                session.add(record)
            record.status = status
            record.audio_filename = filename[:255]
            record.processed_at = datetime.now(timezone.utc)
    except Exception:
        logger.exception("Could not persist call %s", call_id)


def process_call(
    audio_bytes: bytes,
    filename: str,
    caller_id: str | None = None,
    department: str | None = None,
) -> PipelineResult:
    """Run the pipeline for one recording; never raises for pipeline errors."""
    audit = _get_audit()
    try:
        audio_input = AudioInput(
            audio_data=audio_bytes,
            filename=filename,
            caller_id=caller_id or None,
            department=department or None,
        )
        state = _get_workflow().invoke({"audio_input": audio_input})
    except Exception:
        logger.exception("Pipeline invocation failed")
        audit.log(str(uuid4()), "pipeline_error", "unexpected failure")
        return PipelineResult(status="failed", error=FRIENDLY_ERROR)

    status = state.get("status", "failed")
    report: CallReport | None = state.get("report")
    intake = state.get("intake")
    call_id = str(report.call_id) if report else (str(intake.call_id) if intake else None)
    reasons = review_reasons(status, report)
    audit.log(
        call_id or str(uuid4()),
        f"call_{status}",
        json.dumps({"filename": filename, "review_reasons": reasons}),
    )

    result = PipelineResult(
        status=status,
        call_id=call_id,
        error=_user_message(state.get("error")),
        human_review=bool(reasons),
        review_reasons=reasons,
    )
    if report is None:
        _persist_without_report(call_id, status, filename)
        return result

    try:
        result.transcript = format_transcript(report)
        result.summary_md = format_summary(report.summary)
        result.qa_md = format_qa(report.qa_scores)
        result.pdf_path = _write_temp(generate_report_pdf(report), call_id, ".pdf")
        result.json_path = _write_temp(generate_report_json(report), call_id, ".json")
    except Exception:
        logger.exception("Formatting/export failed")
        result.error = result.error or FRIENDLY_ERROR
    return result


def get_download_path(call_id: str, kind: str) -> str | None:
    """Return a PDF/JSON file for ``call_id``, regenerating it from the DB if needed."""
    suffix = f".{kind}"
    prefix = f"proofcall-{call_id}-"
    with _temp_lock:
        for path in reversed(_temp_files):
            name = Path(path).name
            if name.startswith(prefix) and name.endswith(suffix) and Path(path).exists():
                return path
    with session_scope() as session:
        record = session.scalar(select(CallRecord).where(CallRecord.call_id == call_id))
        raw = record.report_json if record else None
    if not raw:
        return None
    report = CallReport.model_validate_json(raw)
    if kind == "pdf":
        return _write_temp(generate_report_pdf(report), call_id, suffix)
    return _write_temp(generate_report_json(report), call_id, suffix)
