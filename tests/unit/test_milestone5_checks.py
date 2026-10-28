import io
import json
import wave
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from src.agents import report as report_mod
from src.database import connection
from src.database.connection import get_engine, init_db, session_scope
from src.database.models import CallRecord
from src.graph import workflow
from src.graph.state import (
    AudioInput,
    ComplianceFlag,
    IntakeResult,
    QADimensionScore,
    QAScoreResult,
    ResolutionStatus,
    SummaryResult,
    TranscriptionResult,
    TranscriptionSegment,
)


def _wav_bytes(seconds=1, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(b"\x00\x00" * rate * seconds)
    return buf.getvalue()


def _qa(cid, severity=None):
    flags = [ComplianceFlag(flag_type="x", severity=severity, description="d")] if severity else []
    return QAScoreResult(
        call_id=cid,
        dimension_scores=[QADimensionScore(dimension="empathy", score=4, rationale="r")],
        overall_score=4.0, compliance_flags=flags, assessment_confidence=0.8,
    )


def _parts():
    cid = uuid4()
    return (
        IntakeResult(call_id=cid, validation_passed=True),
        TranscriptionResult(call_id=cid, transcript_text="Hi", average_confidence=0.9,
                            segments=[TranscriptionSegment(start=0, end=1, text="Hi",
                                                           confidence=0.9)]),
        SummaryResult(call_id=cid, summary="Billing question",
                      resolution_status=ResolutionStatus.RESOLVED),
        _qa(cid),
    )


@pytest.fixture()
def engine(tmp_path, monkeypatch):
    monkeypatch.setattr(connection, "_engines", {})
    monkeypatch.setattr(connection, "_session_factories", {})
    engine = get_engine(str(tmp_path / "chk.db"))
    init_db(engine)
    yield engine
    engine.dispose()


def test_compile_report_propagates_call_id():
    intake, tr, summary, qa = _parts()
    rep = report_mod.compile_report(intake, tr, summary, qa)
    assert {rep.call_id, rep.intake.call_id, rep.transcription.call_id,
            rep.summary.call_id, rep.qa_scores.call_id} == {intake.call_id}


def test_pdf_starts_with_header():
    rep = report_mod.compile_report(*_parts())
    assert report_mod.generate_report_pdf(rep)[:5] == b"%PDF-"


def test_json_contains_call_id_and_summary():
    text = report_mod.generate_report_json(report_mod.compile_report(*_parts()))
    assert isinstance(text, str) and '"call_id"' in text and '"summary"' in text


def test_persist_report_queryable_by_call_id(engine):
    rep = report_mod.compile_report(*_parts())
    report_mod.persist_report(rep, engine=engine)
    with session_scope(engine) as s:
        row = s.scalar(select(CallRecord).where(CallRecord.call_id == str(rep.call_id)))
        assert row is not None and row.status == "completed"


def test_route_after_intake_values():
    cid = uuid4()
    ok = {"intake": IntakeResult(call_id=cid, validation_passed=True)}
    bad = {"intake": IntakeResult(call_id=cid, validation_passed=False, error="x")}
    assert workflow.route_after_intake(ok) == "transcribe"
    assert workflow.route_after_intake(bad) == "error"


def test_route_after_qa_values():
    intake, tr, summary, _ = _parts()
    cid = summary.call_id
    critical = {"summary": summary, "qa_scores": _qa(cid, "critical")}
    clean = {"summary": summary, "qa_scores": _qa(cid)}
    assert workflow.route_after_qa(critical) == "supervisor_review"
    assert workflow.route_after_qa(clean) == "report"


def test_compile_workflow_with_config_and_engine(engine):
    config = SimpleNamespace(db_path="unused.db")
    assert workflow.compile_workflow(config, db_engine=engine) is not None


def test_end_to_end_with_real_intake_and_db(engine, monkeypatch):
    def fake_transcribe(intake):
        return TranscriptionResult(
            call_id=intake.call_id, transcript_text="Hello, billing question",
            average_confidence=0.9,
            segments=[TranscriptionSegment(start=0, end=1, text="Hello, billing question",
                                           confidence=0.9)],
        )

    monkeypatch.setattr(workflow, "run_transcription", fake_transcribe)
    monkeypatch.setattr(
        workflow, "run_summarization",
        lambda t: SummaryResult(call_id=t.call_id, summary="s",
                                resolution_status=ResolutionStatus.RESOLVED),
    )
    monkeypatch.setattr(workflow, "run_qa_scoring", lambda t, s: _qa(t.call_id))

    wf = workflow.compile_workflow(db_engine=engine)
    out = wf.invoke({"audio_input": AudioInput(audio_data=_wav_bytes(), filename="call.wav")})

    assert out["status"] == "completed"
    call_id = str(out["report"].call_id)
    with session_scope(engine) as s:
        row = s.scalar(select(CallRecord).where(CallRecord.call_id == call_id))
        assert row.status == "completed" and row.audio_filename == "call.wav"
        assert json.loads(row.report_json)["call_id"] == call_id
