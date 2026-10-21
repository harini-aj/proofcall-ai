"""Application configuration loaded from environment variables."""

from dataclasses import dataclass
import math
import os

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    llm_provider: str
    openai_api_key: str | None
    google_api_key: str | None
    groq_api_key: str | None
    whisper_model_size: str
    confidence_threshold: float
    low_confidence_halt_ratio: float
    db_path: str
    db_encryption_key: str | None
    max_retries_per_node: int
    llm_timeout_seconds: float


def _get_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        number = float(value)
    except ValueError as error:
        raise ValueError(f"{name} must be a number") from error
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as error:
        raise ValueError(f"{name} must be an integer") from error


def load_config() -> Config:
    """Load and validate application settings from the environment."""
    load_dotenv()

    llm_provider = os.getenv("LLM_PROVIDER", "openai").strip().lower()
    if llm_provider not in {"openai", "gemini", "groq"}:
        raise ValueError("LLM_PROVIDER must be one of: openai, gemini, groq")

    confidence_threshold = _get_float("CONFIDENCE_THRESHOLD", 0.7)
    if not 0.0 <= confidence_threshold <= 1.0:
        raise ValueError("CONFIDENCE_THRESHOLD must be between 0 and 1")

    low_confidence_halt_ratio = _get_float("LOW_CONFIDENCE_HALT_RATIO", 0.5)
    if not 0.0 <= low_confidence_halt_ratio <= 1.0:
        raise ValueError("LOW_CONFIDENCE_HALT_RATIO must be between 0 and 1")

    max_retries_per_node = _get_int("MAX_RETRIES_PER_NODE", 2)
    if max_retries_per_node < 0:
        raise ValueError("MAX_RETRIES_PER_NODE must not be negative")

    llm_timeout_seconds = _get_float("LLM_TIMEOUT_SECONDS", 60.0)
    if llm_timeout_seconds <= 0:
        raise ValueError("LLM_TIMEOUT_SECONDS must be greater than 0")

    return Config(
        llm_provider=llm_provider,
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        google_api_key=os.getenv("GOOGLE_API_KEY"),
        groq_api_key=os.getenv("GROQ_API_KEY"),
        whisper_model_size=os.getenv("WHISPER_MODEL_SIZE", "small").strip(),
        confidence_threshold=confidence_threshold,
        low_confidence_halt_ratio=low_confidence_halt_ratio,
        db_path=os.getenv("DB_PATH", "data/proofcall.db").strip(),
        db_encryption_key=os.getenv("DB_ENCRYPTION_KEY"),
        max_retries_per_node=max_retries_per_node,
        llm_timeout_seconds=llm_timeout_seconds,
    )
