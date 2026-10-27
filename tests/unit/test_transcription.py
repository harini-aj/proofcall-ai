import hashlib
import sys
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest

from src.agents import transcription
from src.graph.state import IntakeResult, TranscriptionSegment


@pytest.fixture(autouse=True)
def reset_whisper_model():
    transcription._model = None
    transcription._model_size = None
    yield
    transcription._model = None
    transcription._model_size = None


def _install_model_modules(monkeypatch, torch_module):
    model_instances = []

    class FakeWhisperModel:
        def __init__(self, model_size, *, device, compute_type):
            self.configuration = (model_size, device, compute_type)
            model_instances.append(self)

    faster_whisper = ModuleType("faster_whisper")
    setattr(faster_whisper, "WhisperModel", FakeWhisperModel)
    monkeypatch.setitem(sys.modules, "faster_whisper", faster_whisper)
    monkeypatch.setitem(sys.modules, "torch", torch_module)
    monkeypatch.setattr(
        transcription,
        "load_config",
        lambda: SimpleNamespace(whisper_model_size="small"),
    )
    return model_instances


def test_get_whisper_model_uses_cuda_and_reuses_singleton(
    monkeypatch,
):
    torch = SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: True))
    model_instances = _install_model_modules(monkeypatch, torch)

    model = transcription._get_whisper_model()

    assert model.configuration == ("small", "cuda", "float16")
    assert transcription._get_whisper_model() is model
    assert len(model_instances) == 1


def test_get_whisper_model_reloads_when_configured_size_changes(
    monkeypatch,
):
    model_instances = _install_model_modules(
        monkeypatch,
        SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: False)),
    )
    model_size = "small"
    monkeypatch.setattr(
        transcription,
        "load_config",
        lambda: SimpleNamespace(whisper_model_size=model_size),
    )

    first_model = transcription._get_whisper_model()
    model_size = "base"
    second_model = transcription._get_whisper_model()

    assert first_model.configuration[0] == "small"
    assert second_model.configuration[0] == "base"
    assert len(model_instances) == 2


@pytest.mark.parametrize(
    "torch_module",
    [
        None,
        SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: False)),
        SimpleNamespace(
            cuda=SimpleNamespace(is_available=lambda: False),
            backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda: True)),
        ),
    ],
)
def test_get_whisper_model_uses_cpu_int8_without_cuda(
    monkeypatch, torch_module
):
    model_instances = _install_model_modules(monkeypatch, torch_module)

    model = transcription._get_whisper_model()

    assert model.configuration == ("small", "cpu", "int8")
    assert len(model_instances) == 1


def test_clean_transcript_text_removes_artifacts_and_repeated_phrases():
    assert transcription._clean_transcript_text(
        "[BLANK_AUDIO] thank you thank you thank you .... Thanks for watching this video"
    ) == "thank you"
    assert transcription._clean_transcript_text("[music]") == ""
    assert transcription._clean_transcript_text("Applause.") == ""
    assert transcription._clean_transcript_text("The music is nice.") == "The music is nice."


def test_clean_transcript_text_collapses_four_or_more_repeated_phrases():
    assert transcription._clean_transcript_text(
        "thank you thank you thank you thank you"
    ) == "thank you"


@pytest.mark.parametrize(
    ("avg_logprob", "no_speech_prob", "expected"),
    [
        (-0.2, 0.1, 0.83),
        (-2.0, 0.1, 0.27),
        (0.0, 1.0, 0.7),
    ],
)
def test_segment_confidence_uses_clamped_logprob_and_speech_scores(
    avg_logprob, no_speech_prob, expected
):
    segment = SimpleNamespace(
        avg_logprob=avg_logprob,
        no_speech_prob=no_speech_prob,
    )

    assert transcription._segment_confidence(segment) == expected


def _make_transcript_segment(
    text: str,
    *,
    start: float,
    end: float,
) -> TranscriptionSegment:
    return TranscriptionSegment(
        start=start,
        end=end,
        text=text,
        confidence=0.9,
    )


def test_speaker_diarizer_prefers_content_patterns_over_turn_signals():
    segments = [
        _make_transcript_segment(
            "Thank you for calling, how can I help?",
            start=0,
            end=2,
        ),
        _make_transcript_segment(
            "I'm calling about my payment.",
            start=5,
            end=7,
        ),
        _make_transcript_segment(
            "Let me check that for you.",
            start=10,
            end=12,
        ),
    ]

    labeled = transcription.SpeakerDiarizer().assign_speakers(segments)

    assert [segment.speaker for segment in labeled] == [
        "Agent",
        "Customer",
        "Agent",
    ]
    assert all(segment.speaker is None for segment in segments)


def test_speaker_diarizer_switches_after_question():
    segments = [
        _make_transcript_segment("What can I help you with?", start=0, end=2),
        _make_transcript_segment("I need help with my order.", start=2, end=4),
    ]

    labeled = transcription.SpeakerDiarizer().assign_speakers(segments)

    assert [segment.speaker for segment in labeled] == ["Agent", "Customer"]


def test_speaker_diarizer_switches_after_long_turn_for_short_affirmation():
    segments = [
        _make_transcript_segment(
            "I have reviewed the details on your account.",
            start=0,
            end=3,
        ),
        _make_transcript_segment("Yes, absolutely.", start=3, end=4),
    ]

    labeled = transcription.SpeakerDiarizer().assign_speakers(segments)

    assert [segment.speaker for segment in labeled] == ["Agent", "Customer"]


def test_speaker_diarizer_switches_after_gap_longer_than_threshold():
    segments = [
        _make_transcript_segment("I will check that now.", start=0, end=1),
        _make_transcript_segment("Thank you.", start=2.21, end=3),
    ]

    labeled = transcription.SpeakerDiarizer().assign_speakers(segments)

    assert [segment.speaker for segment in labeled] == ["Agent", "Customer"]


def test_speaker_diarizer_does_not_switch_for_short_gap_without_other_signal():
    segments = [
        _make_transcript_segment("I will check that now.", start=0, end=1),
        _make_transcript_segment("I appreciate your patience.", start=2, end=3),
    ]

    labeled = transcription.SpeakerDiarizer().assign_speakers(segments)

    assert [segment.speaker for segment in labeled] == ["Agent", "Agent"]


def test_speaker_diarizer_handles_empty_and_single_segment_calls():
    diarizer = transcription.SpeakerDiarizer()
    single_segment = _make_transcript_segment("Hello there.", start=0, end=1)

    assert diarizer.assign_speakers([]) == []
    assert diarizer.assign_speakers([single_segment])[0].speaker == "Agent"


def test_compute_audio_hash_reads_file_contents(tmp_path):
    audio_path = tmp_path / "recording.wav"
    audio_data = b"recording data" * 1000
    audio_path.write_bytes(audio_data)

    assert transcription._compute_audio_hash(audio_path) == hashlib.sha256(
        audio_data
    ).hexdigest()


def test_run_transcription_uses_cache_and_substitutes_current_call_id(
    monkeypatch, tmp_path
):
    recording_path = tmp_path / "recording.wav"
    recording_path.write_bytes(b"audio bytes for cache")
    database_path = tmp_path / "transcription-cache.sqlite"
    monkeypatch.setattr(
        transcription,
        "load_config",
        lambda: SimpleNamespace(
            db_path=str(database_path),
            whisper_model_size="small",
        ),
    )

    call_id = uuid4()
    intake = IntakeResult(
        call_id=call_id,
        validation_passed=True,
        temp_file_path=str(recording_path),
    )
    raw_segments = [
        SimpleNamespace(
            start=0.0,
            end=1.5,
            text="[BLANK_AUDIO] I can help. I can help.",
            avg_logprob=-0.2,
            no_speech_prob=0.1,
        ),
        SimpleNamespace(
            start=1.5,
            end=2.0,
            text="[applause]",
            avg_logprob=0.0,
            no_speech_prob=0.0,
        ),
    ]

    class FakeModel:
        transcribe_calls = 0

        def transcribe(self, audio_path, **options):
            assert audio_path == str(recording_path)
            assert options == {
                "beam_size": 1,
                "language": "en",
                "vad_filter": True,
                "vad_parameters": {"min_silence_duration_ms": 300},
                "word_timestamps": True,
                "condition_on_previous_text": False,
            }
            self.transcribe_calls += 1
            return iter(raw_segments), SimpleNamespace()

    model = FakeModel()
    monkeypatch.setattr(transcription, "_get_whisper_model", lambda: model)

    result = transcription.run_transcription(intake)

    assert result.call_id == call_id
    assert result.transcript_text == "I can help."
    assert len(result.segments) == 1
    assert result.segments[0].speaker == "Agent"
    assert result.segments[0].confidence == 0.83
    assert result.average_confidence == 0.83
    assert model.transcribe_calls == 1

    next_call_id = uuid4()
    cached_result = transcription.run_transcription(
        intake.model_copy(update={"call_id": next_call_id})
    )

    assert cached_result.call_id == next_call_id
    assert cached_result.transcript_text == result.transcript_text
    assert cached_result.segments == result.segments
    assert model.transcribe_calls == 1
