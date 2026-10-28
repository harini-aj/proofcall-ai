import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.database.models import AuditLogEntry, Base, CallRecord, TranscriptionCache


@pytest.fixture()
def engine():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_tables_and_columns_created(engine):
    insp = inspect(engine)
    assert set(insp.get_table_names()) == {
        "call_records",
        "audit_log",
        "transcription_cache",
    }
    cols = {c["name"] for c in insp.get_columns("call_records")}
    assert cols == {
        "id", "call_id", "status", "audio_filename", "transcript_text",
        "summary_json", "qa_scores_json", "report_json", "processed_at",
        "trace_id",
    }
    assert {c["name"] for c in insp.get_columns("audit_log")} == {
        "id", "call_id", "action", "user", "timestamp", "details",
    }
    assert {c["name"] for c in insp.get_columns("transcription_cache")} == {
        "id", "audio_hash", "transcription_json", "created_at",
    }


def test_indexes_exist(engine):
    insp = inspect(engine)

    def indexed(table):
        return {tuple(i["column_names"]): bool(i["unique"]) for i in insp.get_indexes(table)}

    calls = indexed("call_records")
    assert calls[("call_id",)] is True
    assert ("status",) in calls
    assert ("call_id",) in indexed("audit_log")
    assert ("timestamp",) in indexed("audit_log")
    assert indexed("transcription_cache")[("audio_hash",)] is True


def test_call_id_must_be_unique(engine):
    with Session(engine) as s:
        s.add(CallRecord(call_id="c1"))
        s.commit()
        s.add(CallRecord(call_id="c1"))
        with pytest.raises(IntegrityError):
            s.commit()


def test_audio_hash_must_be_unique(engine):
    with Session(engine) as s:
        s.add(TranscriptionCache(audio_hash="h", transcription_json="{}"))
        s.commit()
        s.add(TranscriptionCache(audio_hash="h", transcription_json="{}"))
        with pytest.raises(IntegrityError):
            s.commit()


def test_defaults_populated(engine):
    with Session(engine) as s:
        rec = CallRecord(call_id="c1")
        audit = AuditLogEntry(call_id="c1", action="created")
        cache = TranscriptionCache(audio_hash="h", transcription_json="{}")
        s.add_all([rec, audit, cache])
        s.commit()
        assert rec.status == "pending"
        assert audit.timestamp is not None
        assert audit.user == "system"
        assert cache.created_at is not None
