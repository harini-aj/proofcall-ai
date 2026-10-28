"""Audio utilities."""

from dataclasses import dataclass
from io import BytesIO
from math import isfinite
from pathlib import Path
import wave


MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
MAX_DURATION_SECONDS = 3600
SUPPORTED_FORMATS = frozenset({"wav", "mp3", "flac", "m4a"})


class AudioValidationError(ValueError):
    """Raised when audio data is corrupt, unreadable, or unsupported."""


@dataclass(frozen=True)
class AudioProperties:
    """Metadata extracted from an audio file."""
    format: str
    duration_seconds: float
    sample_rate: int
    channel_count: int
    frame_count: int | None = None


@dataclass(frozen=True)
class ValidationResult:
    is_valid: bool
    error: str | None = None
    audio_properties: AudioProperties | None = None


def detect_audio_format(audio_data: bytes) -> str:
    """Return the audio format identified by its file signature.
    Only the first 12 bytes are inspected. Unsupported or incomplete
    signatures raise ``ValueError``.
    """
    header = audio_data[:12]

    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE":
        return "wav"
    if header.startswith(b"ID3"):
        return "mp3"
    if len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0:
        return "mp3"
    if header.startswith(b"fLaC"):
        return "flac"
    if len(header) >= 8 and header[4:8] == b"ftyp":
        return "m4a"

    raise ValueError("Unsupported or incomplete audio format")


def validate_audio_file(audio_data: bytes) -> ValidationResult:
    """Validate audio bytes and return detected format properties."""
    if not audio_data:
        return ValidationResult(is_valid=False, error="Audio file is empty")
    if len(audio_data) > MAX_FILE_SIZE_BYTES:
        return ValidationResult(
            is_valid=False,
            error="Audio file exceeds the 50 MB size limit",
        )

    try:
        audio_format = detect_audio_format(audio_data)
        audio_stream = BytesIO(audio_data)

        if audio_format == "wav":
            with wave.open(audio_stream, "rb") as wav_file:
                frame_count = wav_file.getnframes()
                sample_rate = wav_file.getframerate()
                channel_count = wav_file.getnchannels()
            if sample_rate <= 0 or channel_count <= 0 or frame_count < 0:
                return ValidationResult(
                    is_valid=False,
                    error="WAV file has invalid audio properties",
                )
            duration_seconds = frame_count / sample_rate
            properties = AudioProperties(
                format=audio_format,
                duration_seconds=duration_seconds,
                sample_rate=sample_rate,
                channel_count=channel_count,
                frame_count=frame_count,
            )
        else:
            from mutagen import MutagenError
            from mutagen.flac import FLAC
            from mutagen.mp3 import MP3
            from mutagen.mp4 import MP4

            audio_class = {
                "mp3": MP3,
                "flac": FLAC,
                "m4a": MP4,
            }[audio_format]
            try:
                audio = audio_class(audio_stream)
                info = audio.info
                duration_seconds = float(info.length)
                sample_rate = int(info.sample_rate)
                channel_count = int(info.channels)
            except (
                OSError,
                EOFError,
                ValueError,
                TypeError,
                AttributeError,
                MutagenError,
            ):
                return ValidationResult(
                    is_valid=False,
                    error="Audio file is corrupt or unreadable",
                )
            if (
                not isfinite(duration_seconds)
                or duration_seconds < 0
                or sample_rate <= 0
                or channel_count <= 0
            ):
                return ValidationResult(
                    is_valid=False,
                    error="Audio file has invalid metadata",
                )
            properties = AudioProperties(
                format=audio_format,
                duration_seconds=duration_seconds,
                sample_rate=sample_rate,
                channel_count=channel_count,
            )

    except ValueError as error:
        return ValidationResult(is_valid=False, error=str(error))
    except (OSError, EOFError, TypeError, AttributeError, wave.Error) as error:
        return ValidationResult(
            is_valid=False,
            error="Audio file is corrupt or unreadable",
        )

    if properties.duration_seconds > MAX_DURATION_SECONDS:
        return ValidationResult(
            is_valid=False,
            error="Audio file exceeds the 60-minute duration limit",
        )

    return ValidationResult(is_valid=True, audio_properties=properties)


def extract_audio_properties(file_path: str | Path) -> AudioProperties:
    """Read audio metadata, identifying the format from its magic bytes."""
    try:
        path = Path(file_path)
        file_size = path.stat().st_size
    except OSError as error:
        raise AudioValidationError("Audio file could not be opened") from error

    if file_size == 0:
        raise AudioValidationError("Audio file is empty")
    if file_size > MAX_FILE_SIZE_BYTES:
        raise AudioValidationError("Audio file exceeds the 50 MB size limit")

    try:
        audio_file = path.open("rb")
    except OSError as error:
        raise AudioValidationError("Audio file could not be opened") from error

    with audio_file:
        try:
            audio_format = detect_audio_format(audio_file.read(12))
            audio_file.seek(0)
            if audio_format == "wav":
                with wave.open(audio_file, "rb") as wav_file:
                    frame_count = wav_file.getnframes()
                    sample_rate = wav_file.getframerate()
                    channel_count = wav_file.getnchannels()
                if sample_rate <= 0 or channel_count <= 0 or frame_count < 0:
                    raise AudioValidationError("WAV file has invalid audio properties")
                return AudioProperties(
                    format=audio_format,
                    duration_seconds=frame_count / sample_rate,
                    sample_rate=sample_rate,
                    channel_count=channel_count,
                    frame_count=frame_count,
                )

            from mutagen import MutagenError
            from mutagen.flac import FLAC
            from mutagen.mp3 import MP3
            from mutagen.mp4 import MP4

            audio_class = {
                "mp3": MP3,
                "flac": FLAC,
                "m4a": MP4,
            }[audio_format]
            try:
                audio = audio_class(audio_file)
                info = audio.info
                duration_seconds = float(info.length)
                sample_rate = int(info.sample_rate)
                channel_count = int(info.channels)
            except (
                OSError,
                EOFError,
                ValueError,
                TypeError,
                AttributeError,
                MutagenError,
            ) as error:
                raise AudioValidationError("Audio file is corrupt or unreadable") from error
            if (
                not isfinite(duration_seconds)
                or duration_seconds < 0
                or sample_rate <= 0
                or channel_count <= 0
            ):
                raise AudioValidationError("Audio file has invalid metadata")
            return AudioProperties(
                format=audio_format,
                duration_seconds=duration_seconds,
                sample_rate=sample_rate,
                channel_count=channel_count,
            )
        except AudioValidationError:
            raise
        except (OSError, EOFError, ValueError, TypeError, AttributeError, wave.Error) as error:
            raise AudioValidationError("Audio file is corrupt or unreadable") from error
