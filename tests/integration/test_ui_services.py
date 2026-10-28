from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.agents.report import persist_report
from src.api.server import build_app
from src.database.connection import init_db
from src.graph.state import (
    CallReport,
    ComplianceFlag,
    IntakeResult,
    QADimensionScore,
    QAScoreResult,
    ResolutionStatus,
    SummaryResult,
    TranscriptionResult,
    TranscriptionSegment,
)
from src.security.audit_logger import AuditLogger
from src.services import observability, pipeline


def _report(critical=False, confidence=0.9):
    cid = uuid4()
    flags = (
        [ComplianceFlag(flag_type="privacy", severity="critical", description="d", evidence="e")]
        if critical
        else []
    )
    return CallReport(
        call_id=cid,
        intake=IntakeResult(call_id=cid, validation_passed=True),
        transcription=TranscriptionResult(
            call_id=cid,
            transcript_text="hi",
            average_confidence=0.8,
            segments=[
                TranscriptionSegment(start=0, end=2, text="Hello", speaker="Agent", confidence=0.95),
                TranscriptionSegment(start=65, end=70, text="mumble", speaker="Customer", confidence=0.2),
            ],
        ),
        summary=SummaryResult(call_id=cid, summary="s", resolution_status=ResolutionStatus.RESOLVED),
        qa_scores=QAScoreResult(
            call_id=cid,
            dimension_scores=[QADimensionScore(dimension="empathy", score=4, rationale="r")],
            overall_score=4.0,
            compliance_flags=flags,
            assessment_confidence=confidence,
        ),
    )


class FakeWorkflow:
    def __init__(self, state):
        self.state = state

    def invoke(self, _input):
        return self.state


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    init_db()
    yield
    pipeline.configure(None, None)
    pipeline._temp_files.clear()


def test_transcript_format_has_timestamps_and_low_conf_marker():
    text = pipeline.format_transcript(_report())
    assert text.splitlines() == [
        "[00:00] Agent: Hello",
        "[01:05] Customer: mumble [LOW CONF]",
    ]


def test_process_call_success_writes_files_and_audit():
    report = _report()
    pipeline.configure(FakeWorkflow({"status": "completed", "report": report}), AuditLogger())
    result = pipeline.process_call(b"x", "a.wav", "c1", "billing")
    assert result.status == "completed" and result.call_id == str(report.call_id)
    assert result.pdf_path and result.json_path
    assert not result.human_review
    _, _, rows = observability.get_observability_dashboard()
    assert rows[0][2] == "call_completed"


def test_process_call_flags_critical_and_low_confidence():
    report = _report(critical=True, confidence=0.3)
    pipeline.configure(FakeWorkflow({"status": "flagged_for_review", "report": report}))
    result = pipeline.process_call(b"x", "a.wav")
    assert result.human_review and len(result.review_reasons) == 3


def test_process_call_pipeline_exception_returns_friendly_error():
    class Boom:
        def invoke(self, _):
            raise RuntimeError("secret internals")

    pipeline.configure(Boom())
    result = pipeline.process_call(b"x", "a.wav")
    assert result.status == "failed" and "secret" not in (result.error or "")


def test_temp_files_capped_at_50():
    paths = [pipeline._write_temp("x", "cap", ".json") for _ in range(55)]
    assert len(pipeline._temp_files) == pipeline.MAX_TEMP_FILES
    assert not Path(paths[0]).exists() and Path(paths[-1]).exists()


def test_observability_empty_and_populated():
    metrics, langsmith, rows = observability.get_observability_dashboard()
    assert "Total calls:** 0" in metrics and "N/A" in metrics and rows == []
    assert "LangSmith" in langsmith

    persist_report(_report(critical=True), status="completed")
    persist_report(_report(), status="failed")
    AuditLogger().log("x", "demo", "d")
    metrics, _, rows = observability.get_observability_dashboard()
    assert "Total calls:** 2" in metrics
    assert "1 / 1 / 0" in metrics
    assert "50%" in metrics and "4.00 / 5" in metrics
    assert "compliance flags:** 1" in metrics and "audit events:** 1" in metrics
    assert len(rows[0]) == 4


def test_api_analyze_download_and_dashboard():
    report = _report()
    pipeline.configure(FakeWorkflow({"status": "completed", "report": report}))
    client = TestClient(build_app())
    res = client.post("/api/analyze", files={"audio": ("a.wav", b"data")}).json()
    assert res["status"] == "completed" and "[00:00] Agent" in res["transcript"]
    pdf = client.get(res["pdf_url"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(res["json_url"]).json()["call_id"] == str(report.call_id)
    assert client.get("/api/calls/unknown/report.pdf").status_code == 404
    assert client.get("/api/calls/x/report.exe").status_code == 404
    assert client.post("/api/analyze", files={"audio": ("a.wav", b"")}).status_code == 400
    assert client.get("/api/observability").json()["columns"] == observability.AUDIT_COLUMNS


def test_failed_call_is_persisted_and_counted_with_friendly_error():
    cid = uuid4()
    state = {
        "status": "failed",
        "intake": IntakeResult(call_id=cid, validation_passed=True),
        "error": "TypeError: open() got an unexpected keyword argument 'x'",
    }
    pipeline.configure(FakeWorkflow(state))
    result = pipeline.process_call(b"x", "a.wav")
    assert result.error == pipeline.FRIENDLY_ERROR
    metrics, _, _ = observability.get_observability_dashboard()
    assert "Total calls:** 1" in metrics and "0 / 1 / 0" in metrics


def test_validation_message_is_kept_for_the_user():
    state = {
        "status": "failed",
        "intake": IntakeResult(call_id=uuid4(), validation_passed=False),
        "error": "Unsupported or incomplete audio format",
    }
    pipeline.configure(FakeWorkflow(state))
    assert pipeline.process_call(b"x", "a.ogg").error == "Unsupported or incomplete audio format"


def test_transcription_cache_works_on_orm_created_table(tmp_path):
    from src.agents import transcription
    from src.database.models import TranscriptionCache  # noqa: F401  (table made by init_db)

    cid = uuid4()
    result = TranscriptionResult(call_id=cid, transcript_text="hi", average_confidence=0.9)
    transcription._save_cache("abc123", result)
    cached = transcription._check_cache("abc123", uuid4())
    assert cached is not None and cached.transcript_text == "hi"
