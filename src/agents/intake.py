"""Validate incoming calls and prepare audio for later pipeline stages."""

from io import BytesIO
import re
import tempfile
from pathlib import Path
from uuid import UUID, uuid4
import wave

from src.graph.state import (
    AudioInput,
    AudioProperties as AudioPropertiesModel,
    IntakeResult,
    PIIScanResult,
)

from src.utils.audio import (
    MAX_DURATION_SECONDS,
    AudioProperties,
    validate_audio_file,
)


_PII_PATTERNS = (
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b"),
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)"),
)

_EMPTY_AUDIO_PROPS = AudioPropertiesModel(
    format="unknown",
    duration_seconds=0.0,
    sample_rate=0,
    channel_count=0,
)
_EMPTY_PII = PIIScanResult(pii_detected=False)


def _scan_metadata(audio_input: AudioInput) -> PIIScanResult:
    detected_fields = [
        field_name
        for field_name in ("caller_id", "department")
        if (value := getattr(audio_input, field_name))
        and any(pattern.search(value) for pattern in _PII_PATTERNS)
    ]
    return PIIScanResult(
        pii_detected=bool(detected_fields),
        detected_fields=detected_fields,
    )


def _make_failed_result(
    call_id: UUID,
    error: str,
    audio_properties: AudioProperties | None = None,
    pii_scan: PIIScanResult | None = None,
) -> IntakeResult:
    properties_model = (
        AudioPropertiesModel(
            format=audio_properties.format,
            duration_seconds=audio_properties.duration_seconds,
            sample_rate=audio_properties.sample_rate,
            channel_count=audio_properties.channel_count,
            frame_count=audio_properties.frame_count,
        )
        if audio_properties is not None
        else _EMPTY_AUDIO_PROPS.model_copy(deep=True)
    )
    return IntakeResult(
        call_id=call_id,
        validation_passed=False,
        audio_properties=properties_model,
        pii_scan=pii_scan if pii_scan is not None else _EMPTY_PII.model_copy(deep=True),
        error=error,
    )


def _get_wav_duration(audio_data: bytes) -> float | None:
    if audio_data[:4] != b"RIFF" or audio_data[8:12] != b"WAVE":
        return None
    with wave.open(BytesIO(audio_data), "rb") as wav_file:
        sample_rate = wav_file.getframerate()
        if sample_rate <= 0:
            raise wave.Error("WAV file has an invalid sample rate")
        return wav_file.getnframes() / sample_rate


def run_intake(audio_input: AudioInput) -> IntakeResult:
    """Validate an uploaded call, save it temporarily, and scan its metadata."""
    call_id = uuid4()

    try:
        wav_duration = _get_wav_duration(audio_input.audio_data)
    except (EOFError, OSError, wave.Error) as error:
        validation = validate_audio_file(audio_input.audio_data)
        return _make_failed_result(
            call_id,
            validation.error or f"Invalid WAV audio: {error}",
        )

    if wav_duration is not None and wav_duration > MAX_DURATION_SECONDS:
        return _make_failed_result(
            call_id,
            "Audio file exceeds the 60-minute duration limit",
        )

    validation = validate_audio_file(audio_input.audio_data)
    if not validation.is_valid or validation.audio_properties is None:
        return _make_failed_result(
            call_id,
            validation.error or "Audio file validation failed",
        )

    audio_properties = validation.audio_properties
    pii_scan = _scan_metadata(audio_input)
    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix="proofcall-",
            suffix=f".{audio_properties.format}",
            delete=False,
        ) as audio_file:
            temp_path = audio_file.name
            audio_file.write(audio_input.audio_data)
    except OSError as error:
        if temp_path is not None:
            Path(temp_path).unlink(missing_ok=True)
        return _make_failed_result(
            call_id,
            f"Validated audio could not be saved: {error}",
            audio_properties,
            pii_scan,
        )

    return IntakeResult(
        call_id=call_id,
        validation_passed=True,
        audio_properties=AudioPropertiesModel(
            format=audio_properties.format,
            duration_seconds=audio_properties.duration_seconds,
            sample_rate=audio_properties.sample_rate,
            channel_count=audio_properties.channel_count,
            frame_count=audio_properties.frame_count,
        ),
        pii_scan=pii_scan,
        temp_file_path=temp_path,
    )
