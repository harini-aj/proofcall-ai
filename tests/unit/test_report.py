import json
from uuid import uuid4

import pytest
from sqlalchemy import select

from src.agents import report as report_mod
from src.database import connection
from src.database.connection import get_engine, init_db, session_scope
from src.database.models import CallRecord
from src.graph.state import (
    ComplianceFlag,
    IntakeResult,
    QADimensionScore,
    QAScoreResult,
    ResolutionStatus,
    SummaryResult,
    TranscriptionResult,
)


def _parts(call_id=None, flags=None):
    cid = call_id or uuid4()
    return (
        IntakeResult(call_id=cid, validation_passed=True),
        TranscriptionResult(call_id=cid, transcript_text="Hello <b>there</b> & bye",
                            average_confidence=0.9),
        SummaryResult(call_id=cid, summary="Customer asked about billing.",
                      resolution_status=ResolutionStatus.RESOLVED),
        QAScoreResult(
            call_id=cid,
            dimension_scores=[
                QADimensionScore(dimension="empathy", score=4,
                                 rationale="Warm tone <ok>", evidence=["[00:10] hi"])
            ],
            overall_score=4.0,
            compliance_flags=flags or [],
            assessment_confidence=0.8,
        ),
    )


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    monkeypatch.setattr(connection, "_engines", {})
    monkeypatch.setattr(connection, "_session_factories", {})
    engine = get_engine(str(tmp_path / "r.db"))
    init_db(engine)
    yield engine
    engine.dispose()


def test_compile_report_assembles_results():
    parts = _parts()
    rep = report_mod.compile_report(*parts)
    assert rep.call_id == parts[0].call_id
    assert rep.qa_scores.overall_score == 4.0


def test_compile_report_rejects_mismatched_call_ids():
    a, b, c, d = _parts()
    other = _parts()[2]
    with pytest.raises(ValueError):
        report_mod.compile_report(a, b, other, d)


def test_generate_report_json_roundtrips():
    rep = report_mod.compile_report(*_parts())
    text = report_mod.generate_report_json(rep)
    assert text == rep.model_dump_json(indent=2)
    assert json.loads(text)["call_id"] == str(rep.call_id)


def test_generate_report_pdf_returns_pdf_bytes():
    flag = ComplianceFlag(flag_type="disclosure", severity="high",
                          description="Missed <script> disclosure", evidence="00:30")
    rep = report_mod.compile_report(*_parts(flags=[flag]))
    pdf = report_mod.generate_report_pdf(rep)
    assert pdf.startswith(b"%PDF") and len(pdf) > 500


def test_generate_report_pdf_without_flags():
    rep = report_mod.compile_report(*_parts())
    assert report_mod.generate_report_pdf(rep).startswith(b"%PDF")


def test_persist_report_writes_and_updates_row(engine):
    rep = report_mod.compile_report(*_parts())
    report_mod.persist_report(rep, trace_id="t1", audio_filename="a.wav", engine=engine)
    report_mod.persist_report(rep, status="needs_review", engine=engine)
    with session_scope(engine) as s:
        rows = s.scalars(select(CallRecord)).all()
        assert len(rows) == 1
        row = rows[0]
        assert row.call_id == str(rep.call_id)
        assert row.status == "needs_review"
        assert row.trace_id == "t1" and row.audio_filename == "a.wav"
        assert row.transcript_text == rep.transcription.transcript_text
        assert json.loads(row.report_json)["call_id"] == str(rep.call_id)
        assert row.processed_at is not None
