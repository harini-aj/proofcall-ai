import wave
from pathlib import Path
from uuid import UUID

import pytest

from src.agents.intake import (
    _EMPTY_AUDIO_PROPS,
    _EMPTY_PII,
    _make_failed_result,
    _scan_metadata,
    run_intake,
)
from src.graph.state import AudioInput
from src.utils.audio import MAX_FILE_SIZE_BYTES


def _make_wav(
    *,
    duration_seconds: int = 1,
    sample_rate: int = 8000,
    channel_count: int = 1,
) -> bytes:
    import io

    audio_buffer = io.BytesIO()
    with wave.open(audio_buffer, "wb") as audio_file:
        audio_file.setnchannels(channel_count)
        audio_file.setsampwidth(2)
        audio_file.setframerate(sample_rate)
        audio_file.writeframes(
            b"\x00\x00" * channel_count * sample_rate * duration_seconds
        )
    return audio_buffer.getvalue()


def test_run_intake_accepts_wav_and_writes_temp_file():
    audio_input = AudioInput(audio_data=_make_wav(), filename="call.unknown")

    result = run_intake(audio_input)

    assert result.validation_passed
    assert isinstance(result.call_id, UUID)
    assert result.audio_properties is not None
    assert result.audio_properties.format == "wav"
    assert result.audio_properties.duration_seconds == 1
    assert result.temp_file_path is not None
    temp_path = Path(result.temp_file_path)
    assert temp_path.exists()
    assert temp_path.suffix == ".wav"
    temp_path.unlink()


@pytest.mark.parametrize(
    ("audio_data", "error_fragment"),
    [
        (b"", "empty"),
        (b"OggS" + b"\x00" * 8, "Unsupported"),
    ],
)
def test_run_intake_returns_failed_result_for_invalid_audio(audio_data, error_fragment):
    result = run_intake(AudioInput(audio_data=audio_data, filename="recording.wav"))

    assert not result.validation_passed
    assert result.error is not None
    assert error_fragment in result.error
    assert isinstance(result.call_id, UUID)
    assert result.temp_file_path is None


def test_make_failed_result_uses_independent_empty_defaults():
    result = _make_failed_result(UUID(int=1), "invalid audio")

    assert result.audio_properties == _EMPTY_AUDIO_PROPS
    assert result.pii_scan == _EMPTY_PII
    assert result.audio_properties is not _EMPTY_AUDIO_PROPS
    assert result.pii_scan is not _EMPTY_PII
    assert result.error == "invalid audio"


def test_run_intake_checks_wav_duration_before_size_limit(monkeypatch):
    audio_data = _make_wav(duration_seconds=3601, sample_rate=1)

    def fail_if_called(_audio_data):
        raise AssertionError("Size validator ran before WAV duration check")

    monkeypatch.setattr("src.agents.intake.validate_audio_file", fail_if_called)
    result = run_intake(AudioInput(audio_data=audio_data, filename="long.wav"))

    assert not result.validation_passed
    assert result.error is not None
    assert "duration" in result.error.lower()
    assert len(audio_data) < MAX_FILE_SIZE_BYTES


def test_run_intake_scans_caller_and_department_for_pii():
    result = run_intake(
        AudioInput(
            audio_data=_make_wav(),
            filename="call.wav",
            caller_id="555-12-3456",
            department="Reach me at agent@example.com",
        )
    )

    assert result.validation_passed
    assert result.pii_scan.pii_detected
    assert result.pii_scan.detected_fields == ["caller_id", "department"]
    assert result.temp_file_path is not None
    Path(result.temp_file_path).unlink()


@pytest.mark.parametrize(
    "metadata",
    [
        {"caller_id": "5551234567"},
        {"caller_id": "4111 1111 1111 1111"},
        {"department": "SSN 555123456"},
    ],
)
def test_run_intake_detects_phone_and_digit_sequence_pii(metadata):
    result = run_intake(
        AudioInput(audio_data=_make_wav(), filename="call.wav", **metadata)
    )

    assert result.validation_passed
    assert result.pii_scan.pii_detected
    assert result.pii_scan.detected_fields == list(metadata)
    assert result.temp_file_path is not None
    Path(result.temp_file_path).unlink()


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("caller_id", "SSN 123-45-6789"),
        ("caller_id", "Card 4111 1111 1111 1111"),
        ("department", "Card 4111-1111-1111-1111"),
        ("department", "Email agent@example.com"),
        ("caller_id", "Phone +1 (212) 555-0123"),
    ],
)
def test_metadata_scan_reports_field_for_each_pii_pattern(field_name, value):
    result = _scan_metadata(
        AudioInput(audio_data=b"", filename="metadata-only", **{field_name: value})
    )

    assert result.pii_detected
    assert result.detected_fields == [field_name]


def test_metadata_scan_returns_no_fields_when_pii_is_absent():
    result = _scan_metadata(
        AudioInput(
            audio_data=b"",
            filename="metadata-only",
            caller_id="customer-42",
            department="billing",
        )
    )

    assert not result.pii_detected
    assert result.detected_fields == []


def test_run_intake_generates_unique_call_ids():
    audio_input = AudioInput(audio_data=_make_wav(), filename="call.wav")

    first_result = run_intake(audio_input)
    second_result = run_intake(audio_input)

    assert first_result.call_id != second_result.call_id
    assert first_result.temp_file_path is not None
    assert second_result.temp_file_path is not None
    Path(first_result.temp_file_path).unlink()
    Path(second_result.temp_file_path).unlink()
