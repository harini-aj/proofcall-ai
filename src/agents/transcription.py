"""Transcribe validated call audio with faster-whisper."""

from __future__ import annotations

from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from importlib import import_module
from pathlib import Path
import re
import sqlite3
from typing import Protocol
from uuid import UUID

from src.graph.state import (
    IntakeResult,
    TranscriptionResult,
    TranscriptionSegment,
)
from src.utils.config import load_config


class _WhisperSegment(Protocol):
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float


class _WhisperModel(Protocol):
    def transcribe(
        self,
        audio: str,
        *,
        beam_size: int,
        language: str,
        vad_filter: bool,
        vad_parameters: dict[str, int],
        word_timestamps: bool,
        condition_on_previous_text: bool,
    ) -> tuple[Iterator[_WhisperSegment], object]: ...


_model: _WhisperModel | None = None
_model_size: str | None = None
_CACHE_CHUNK_SIZE = 8 * 1024

_BLANK_AUDIO_PATTERN = re.compile(r"\[BLANK_AUDIO\]", re.IGNORECASE)
_ELLIPSIS_PATTERN = re.compile(r"\.{4,}")
_FOOTER_PATTERN = re.compile(r"\bthanks for watching\b.*$", re.IGNORECASE | re.DOTALL)
_NON_SPEECH_PATTERN = re.compile(
    r"\[(?:music|applause|laughter|inaudible)\]"
    r"|\((?:music|applause|laughter|inaudible)\)",
    re.IGNORECASE,
)
_NON_SPEECH_ONLY_PATTERN = re.compile(
    r"(?:music|applause|laughter|inaudible)[.!?,;:]*",
    re.IGNORECASE,
)
_AGENT_PATTERNS = (
    re.compile(r"\bthank you for calling\b", re.IGNORECASE),
    re.compile(r"\bhow (?:can|may) i help\b", re.IGNORECASE),
    re.compile(r"\bthis is .{1,40}\b(?:speaking|from)\b", re.IGNORECASE),
    re.compile(r"\blet me (?:check|look|help)\b", re.IGNORECASE),
    re.compile(r"\bplease hold\b", re.IGNORECASE),
)
_CUSTOMER_PATTERNS = (
    re.compile(r"\bi(?:'m| am) calling\b", re.IGNORECASE),
    re.compile(r"\bi need (?:help|assistance|to)\b", re.IGNORECASE),
    re.compile(r"\bi (?:have|had) (?:a problem|an issue|a question)\b", re.IGNORECASE),
    re.compile(r"\bmy (?:account|order|bill|payment)\b", re.IGNORECASE),
    re.compile(r"\bi was (?:charged|billed)\b", re.IGNORECASE),
)
_AFFIRMATION_WORD_PATTERN = (
    r"(?:yes|yeah|yep|yup|no|nope|okay|ok|sure|right|correct|absolutely|"
    r"exactly|uh[- ]?huh|mm+[- ]?hmm?)"
)
_AFFIRMATION_PATTERN = re.compile(
    rf"{_AFFIRMATION_WORD_PATTERN}(?:[\s,]+{_AFFIRMATION_WORD_PATTERN})*[.!?,]*",
    re.IGNORECASE,
)
_QUESTION_END_PATTERN = re.compile(r"\?\s*[\"')\]]?$")


@dataclass(frozen=True)
class _TranscriptionDevice:
    name: str
    compute_type: str


class SpeakerDiarizer:
    """Assign heuristic Agent/Customer labels from transcript content and turns."""

    def __init__(self, *, speaker_gap_seconds: float = 1.2) -> None:
        if speaker_gap_seconds < 0:
            raise ValueError("speaker_gap_seconds must not be negative")
        self.speaker_gap_seconds = speaker_gap_seconds

    def assign_speakers(
        self,
        segments: list[TranscriptionSegment],
    ) -> list[TranscriptionSegment]:
        """Return copied segments with heuristic speaker labels assigned."""
        labeled_segments: list[TranscriptionSegment] = []
        current_speaker = "Agent"

        for index, segment in enumerate(segments):
            content_speaker = self._speaker_from_content(segment.text)
            if content_speaker is not None:
                current_speaker = content_speaker
            elif index:
                previous = segments[index - 1]
                gap = segment.start - previous.end
                is_question_answer = bool(
                    _QUESTION_END_PATTERN.search(previous.text.rstrip())
                )
                previous_word_count = len(previous.text.split())
                current_words = segment.text.split()
                is_short_affirmation = (
                    previous_word_count > 3
                    and len(current_words) <= 3
                    and bool(_AFFIRMATION_PATTERN.fullmatch(segment.text.strip()))
                )
                if (
                    gap > self.speaker_gap_seconds
                    or is_question_answer
                    or is_short_affirmation
                ):
                    current_speaker = self._other_speaker(current_speaker)

            labeled_segments.append(
                segment.model_copy(update={"speaker": current_speaker})
            )

        return labeled_segments

    @staticmethod
    def _speaker_from_content(text: str) -> str | None:
        if any(pattern.search(text) for pattern in _AGENT_PATTERNS):
            return "Agent"
        if any(pattern.search(text) for pattern in _CUSTOMER_PATTERNS):
            return "Customer"
        return None

    @staticmethod
    def _other_speaker(speaker: str) -> str:
        return "Customer" if speaker == "Agent" else "Agent"


@contextmanager
def _cache_connection() -> Generator[sqlite3.Connection, None, None]:
    """Open the configured SQLite database and ensure the cache table exists."""
    database_path = load_config().db_path
    if database_path != ":memory:":
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(database_path)
    try:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS transcription_cache (
                audio_hash TEXT PRIMARY KEY,
                transcription_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def _compute_audio_hash(file_path: str | Path) -> str:
    """Compute a SHA-256 digest by reading the audio file in 8 KB chunks."""
    digest = hashlib.sha256()
    with Path(file_path).open("rb") as audio_file:
        while chunk := audio_file.read(_CACHE_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _check_cache(audio_hash: str, call_id: UUID) -> TranscriptionResult | None:
    """Load a cached transcript and associate it with the current call."""
    with _cache_connection() as connection:
        row = connection.execute(
            """
            SELECT transcription_json
            FROM transcription_cache
            WHERE audio_hash = ?
            """,
            (audio_hash,),
        ).fetchone()

    if row is None:
        return None
    cached_result = TranscriptionResult.model_validate_json(row[0])
    return cached_result.model_copy(update={"call_id": call_id})


def _save_cache(audio_hash: str, result: TranscriptionResult) -> None:
    """Persist a serialized transcription result for the given audio hash."""
    with _cache_connection() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO transcription_cache (
                audio_hash,
                transcription_json,
                created_at
            )
            VALUES (?, ?, ?)
            """,
            (
                audio_hash,
                result.model_dump_json(),
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f"),
            ),
        )


def _get_whisper_model() -> _WhisperModel:
    """Return a faster-whisper model, loading or replacing it as needed."""
    global _model, _model_size

    model_size = load_config().whisper_model_size
    if _model is not None and _model_size == model_size:
        return _model

    device = _detect_device()
    faster_whisper = import_module("faster_whisper")

    _model = faster_whisper.WhisperModel(
        model_size,
        device=device.name,
        compute_type=device.compute_type,
    )
    _model_size = model_size
    return _model


def _detect_device() -> _TranscriptionDevice:
    """Prefer CUDA when available; use CPU/int8 for all other devices."""
    try:
        import torch
    except ImportError:
        return _TranscriptionDevice(name="cpu", compute_type="int8")

    if torch.cuda.is_available():
        return _TranscriptionDevice(name="cuda", compute_type="float16")
    return _TranscriptionDevice(name="cpu", compute_type="int8")


def _clean_transcript_text(text: str) -> str:
    """Remove common transcription artifacts and collapsed repeated phrases."""
    cleaned = _BLANK_AUDIO_PATTERN.sub(" ", text)
    cleaned = _ELLIPSIS_PATTERN.sub(" ", cleaned)
    cleaned = _FOOTER_PATTERN.sub("", cleaned)
    cleaned = _NON_SPEECH_PATTERN.sub(" ", cleaned)

    cleaned = " ".join(cleaned.split())
    while True:
        words = cleaned.split()
        deduplicated: list[str] = []
        index = 0
        while index < len(words):
            repeated_phrase_size = 0
            max_phrase_size = min(12, (len(words) - index) // 2)
            for phrase_size in range(max_phrase_size, 0, -1):
                phrase = words[index : index + phrase_size]
                following_phrase = words[index + phrase_size : index + 2 * phrase_size]
                if [word.casefold() for word in phrase] == [
                    word.casefold() for word in following_phrase
                ]:
                    repeated_phrase_size = phrase_size
                    deduplicated.extend(phrase)
                    index += phrase_size * 2
                    while [
                        word.casefold()
                        for word in words[index : index + phrase_size]
                    ] == [word.casefold() for word in phrase]:
                        index += phrase_size
                    break

            if not repeated_phrase_size:
                deduplicated.append(words[index])
                index += 1

        deduplicated_text = " ".join(deduplicated).strip()
        if deduplicated_text == cleaned:
            break
        cleaned = deduplicated_text

    if _NON_SPEECH_ONLY_PATTERN.fullmatch(cleaned):
        return ""
    return cleaned


def _segment_confidence(segment: _WhisperSegment) -> float:
    logprob_confidence = max(0.0, min(1.0, 1.0 + segment.avg_logprob))
    speech_confidence = 1.0 - segment.no_speech_prob
    return round(logprob_confidence * 0.7 + speech_confidence * 0.3, 4)


def run_transcription(intake: IntakeResult) -> TranscriptionResult:
    """Transcribe a successful intake result and preserve its call ID."""
    if not intake.validation_passed:
        raise ValueError(intake.error or "Cannot transcribe an unsuccessful intake")
    if intake.temp_file_path is None:
        raise ValueError("Validated intake result has no temporary audio file")

    audio_hash = _compute_audio_hash(intake.temp_file_path)
    cached_result = _check_cache(audio_hash, intake.call_id)
    if cached_result is not None:
        return cached_result

    model = _get_whisper_model()
    segments, _ = model.transcribe(
        intake.temp_file_path,
        beam_size=1,
        language="en",
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300},
        word_timestamps=True,
        condition_on_previous_text=False,
    )

    transcription_segments: list[TranscriptionSegment] = []
    for segment in segments:
        text = _clean_transcript_text(segment.text)
        if not text:
            continue
        transcription_segments.append(
            TranscriptionSegment(
                start=segment.start,
                end=segment.end,
                text=text,
                confidence=_segment_confidence(segment),
            )
        )

    transcription_segments = SpeakerDiarizer().assign_speakers(transcription_segments)
    transcript_text = " ".join(segment.text for segment in transcription_segments)
    average_confidence = (
        round(
            sum(segment.confidence for segment in transcription_segments)
            / len(transcription_segments),
            4,
        )
        if transcription_segments
        else 0.0
    )
    result = TranscriptionResult(
        call_id=intake.call_id,
        segments=transcription_segments,
        transcript_text=transcript_text,
        average_confidence=average_confidence,
    )
    _save_cache(audio_hash, result)
    return result
