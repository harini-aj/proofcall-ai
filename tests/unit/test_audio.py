import wave

import pytest

from src.utils.audio import (
    MAX_FILE_SIZE_BYTES,
    AudioValidationError,
    detect_audio_format,
    extract_audio_properties,
)


@pytest.mark.parametrize(
    ("header", "expected_format"),
    [
        (b"RIFF\x00\x00\x00\x00WAVE", "wav"),
        (b"ID3\x04\x00\x00\x00\x00\x00\x00", "mp3"),
        (b"\xff\xe3" + b"\x00" * 10, "mp3"),
        (b"fLaC" + b"\x00" * 8, "flac"),
        (b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 4, "m4a"),
    ],
)
def test_detect_audio_format(header, expected_format):
    assert detect_audio_format(header) == expected_format


def test_detect_audio_format_rejects_unsupported_format():
    with pytest.raises(ValueError, match="Unsupported"):
        detect_audio_format(b"OggS" + b"\x00" * 8)


def test_extract_audio_properties_rejects_empty_file(tmp_path):
    audio_path = tmp_path / "empty.wav"
    audio_path.touch()

    with pytest.raises(AudioValidationError, match="empty"):
        extract_audio_properties(audio_path)


def test_extract_audio_properties_rejects_file_over_size_limit(tmp_path):
    audio_path = tmp_path / "oversized.wav"
    with audio_path.open("wb") as audio_file:
        audio_file.truncate(MAX_FILE_SIZE_BYTES + 1)

    with pytest.raises(AudioValidationError, match="50 MB"):
        extract_audio_properties(audio_path)


def test_extract_audio_properties_reads_wav_metadata(tmp_path):
    audio_path = tmp_path / "recording.data"
    sample_rate = 16_000
    channel_count = 2
    frame_count = sample_rate * 3
    frame = b"\x00\x00" * channel_count

    with wave.open(str(audio_path), "wb") as audio_file:
        audio_file.setnchannels(channel_count)
        audio_file.setsampwidth(2)
        audio_file.setframerate(sample_rate)
        audio_file.writeframes(frame * frame_count)

    properties = extract_audio_properties(audio_path)

    assert properties.format == "wav"
    assert properties.duration_seconds == 3
    assert properties.sample_rate == sample_rate
    assert properties.channel_count == channel_count
    assert properties.frame_count == frame_count
