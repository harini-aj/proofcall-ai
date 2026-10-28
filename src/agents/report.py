"""Report assembly, persistence and export (PDF/JSON)."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.engine import Engine

from src.database.connection import get_session
from src.database.models import CallRecord
from src.graph.state import (
    CallReport,
    IntakeResult,
    QAScoreResult,
    SummaryResult,
    TranscriptionResult,
)
_NOT_AVAILABLE = "Not available"


def compile_report(
    intake: IntakeResult,
    transcription: TranscriptionResult,
    summary: SummaryResult,
    qa_scores: QAScoreResult,
) -> CallReport:
    """Assemble upstream results into a CallReport; all must share one call_id."""
    ids = {intake.call_id, transcription.call_id, summary.call_id, qa_scores.call_id}
    if len(ids) != 1:
        raise ValueError("Upstream results belong to different calls")
    return CallReport(
        call_id=intake.call_id,
        intake=intake,
        transcription=transcription,
        summary=summary,
        qa_scores=qa_scores,
    )


def persist_report(
    report: CallReport,
    status: str = "completed",
    trace_id: str | None = None,
    audio_filename: str | None = None,
    engine: Engine | None = None,
) -> None:
    """Write (or update) the CallRecord row for this report."""
    call_id = str(report.call_id)
    session = get_session(engine)
    try:
        record = session.scalar(select(CallRecord).where(CallRecord.call_id == call_id))
        if record is None:
            record = CallRecord(call_id=call_id)
            session.add(record)
        record.status = status
        record.transcript_text = report.transcription.transcript_text
        record.summary_json = report.summary.model_dump_json()
        record.qa_scores_json = report.qa_scores.model_dump_json()
        record.report_json = report.model_dump_json()
        record.processed_at = datetime.now(timezone.utc)
        if trace_id is not None:
            record.trace_id = trace_id
        if audio_filename is not None:
            record.audio_filename = audio_filename
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def generate_report_json(report: CallReport) -> str:
    return report.model_dump_json(indent=2)


def _para(text: object, style) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def generate_report_pdf(report: CallReport) -> bytes:
    styles = getSampleStyleSheet()
    body, h1, h2 = styles["BodyText"], styles["Title"], styles["Heading2"]
    story: list = [
        _para("ProofCall AI - Call Report", h1),
        _para(f"Call ID: {report.call_id}", body),
        _para(f"Generated: {report.generated_at:%Y-%m-%d %H:%M UTC}", body),
        Spacer(1, 0.2 * inch),
    ]

    summary = report.summary
    # SummaryResult has no dedicated purpose/sentiment fields; read them if present.
    purpose = getattr(summary, "purpose", None) or summary.summary
    sentiment = getattr(summary, "sentiment", None) or _NOT_AVAILABLE
    story += [
        _para("Summary", h2),
        _para(f"Purpose: {purpose}", body),
        _para(f"Resolution: {summary.resolution_status.value}", body),
        _para(f"Sentiment: {sentiment}", body),
    ]
    for item in summary.action_items:
        story.append(_para(f"Action item: {item.description}", body))

    qa = report.qa_scores
    story += [
        Spacer(1, 0.2 * inch),
        _para("QA Scores", h2),
        _para(f"Overall score: {qa.overall_score:.2f} / 5", body),
    ]
    if qa.dimension_scores:
        rows = [["Dimension", "Score", "Rationale"]]
        for d in qa.dimension_scores:
            rationale = d.rationale
            if d.evidence:
                rationale += " Evidence: " + "; ".join(d.evidence)
            rows.append(
                [_para(d.dimension, body), f"{d.score}/5", _para(rationale, body)]
            )
        table = Table(rows, colWidths=[1.6 * inch, 0.7 * inch, 4.2 * inch], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(table)

    story += [Spacer(1, 0.2 * inch), _para("Compliance Flags", h2)]
    if qa.compliance_flags:
        for flag in qa.compliance_flags:
            line = f"[{flag.severity.upper()}] {flag.flag_type}: {flag.description}"
            if flag.evidence:
                line += f" Evidence: {flag.evidence}"
            story.append(_para(line, body))
    else:
        story.append(_para("No compliance issues detected.", body))

    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=letter, title="ProofCall AI Call Report").build(
        story
    )
    return buffer.getvalue()
