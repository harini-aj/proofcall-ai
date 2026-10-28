"""Pydantic contracts for data passed between pipeline stages."""

from datetime import date, datetime, timezone
from enum import StrEnum
from typing import TypedDict
from uuid import UUID

from pydantic import BaseModel, Field


class AudioInput(BaseModel):
    audio_data: bytes
    filename: str
    caller_id: str | None = None
    department: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AudioProperties(BaseModel):
    format: str
    duration_seconds: float
    sample_rate: int
    channel_count: int
    frame_count: int | None = None


class PIIScanResult(BaseModel):
    pii_detected: bool
    detected_fields: list[str] = Field(default_factory=list)


class IntakeResult(BaseModel):
    call_id: UUID
    validation_passed: bool
    audio_properties: AudioProperties | None = None
    pii_scan: PIIScanResult = Field(default_factory=lambda: PIIScanResult(pii_detected=False))
    error: str | None = None
    temp_file_path: str | None = Field(
        default=None,
        description="Temporary audio path; the pipeline should delete it after processing.",
    )

class TranscriptionSegment(BaseModel):
    start: float
    end: float
    text: str
    speaker: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)


class TranscriptionResult(BaseModel):
    call_id: UUID
    segments: list[TranscriptionSegment] = Field(default_factory=list)
    transcript_text: str
    average_confidence: float = Field(ge=0.0, le=1.0)


class ResolutionStatus(StrEnum):
    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"
    ESCALATED = "escalated"


class ActionItem(BaseModel):
    description: str
    owner: str | None = None
    due_date: date | None = None


class Entity(BaseModel):
    entity_type: str
    value: str


class SummaryResult(BaseModel):
    call_id: UUID
    summary: str
    call_purpose: str | None = Field(
        default=None, description="One sentence stating why the customer called."
    )
    key_discussion_points: list[str] = Field(
        default_factory=list,
        description="3-7 concise points covering the main topics discussed.",
    )
    sentiment: str | None = Field(
        default=None,
        description=(
            "Customer sentiment trajectory over the call, e.g. "
            "'frustrated at start, satisfied at end'."
        ),
    )
    resolution_status: ResolutionStatus
    action_items: list[ActionItem] = Field(default_factory=list)
    entities: list[Entity] = Field(default_factory=list)


class QADimensionScore(BaseModel):
    dimension: str
    score: int = Field(ge=1, le=5)
    rationale: str
    evidence: list[str] = Field(default_factory=list)


class ComplianceFlag(BaseModel):
    flag_type: str
    severity: str
    description: str
    evidence: str | None = None


class QAScoreResult(BaseModel):
    call_id: UUID
    dimension_scores: list[QADimensionScore] = Field(default_factory=list)
    overall_score: float = Field(ge=1.0, le=5.0)
    compliance_flags: list[ComplianceFlag] = Field(default_factory=list)
    assessment_confidence: float = Field(ge=0.0, le=1.0)


class CallReport(BaseModel):
    call_id: UUID
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    intake: IntakeResult
    transcription: TranscriptionResult
    summary: SummaryResult
    qa_scores: QAScoreResult


class PipelineState(TypedDict, total=False):
    audio_input: AudioInput
    intake: IntakeResult
    transcription: TranscriptionResult
    summary: SummaryResult
    qa_scores: QAScoreResult
    report: CallReport
    error: str
    status: str
