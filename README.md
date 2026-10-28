# ProofCall AI

### Every assessment backed by evidence.

**An Evidence-Grounded Call Intelligence and Quality Assurance System**

ProofCall AI analyzes call-center recordings and produces
speaker-labeled transcripts, structured call summaries, five-dimension
quality assessments, compliance flags, and downloadable reports. It is
designed as a multi-stage AI pipeline with explicit validation, security
controls, deterministic scoring, persistence, and observability.

> **Project status:** Capstone implementation in progress\
> **Runtime:** Python 3.11+\
> **Core orchestration:** LangGraph\
> **Audio transcription:** faster-whisper\
> **UI:** React (Vite + TypeScript) served by a FastAPI backend

------------------------------------------------------------------------

<img width="1776" height="831" alt="image" src="https://github.com/user-attachments/assets/1dec377f-3b6e-44c9-829a-b8be8e34d48b" />


## Table of contents

-   [Problem statement](#problem-statement)
-   [Goals and expected user journey](#goals-and-expected-user-journey)
-   [Key capabilities](#key-capabilities)
-   [Architecture](#architecture)
-   [Technology stack](#technology-stack)
-   [Repository structure](#repository-structure)
-   [Milestone roadmap](#milestone-roadmap)
    -   [Milestone 0 --- Repository and development
        setup](#milestone-0--repository-and-development-setup)
    -   [Milestone 1 --- Project foundation and audio
        layer](#milestone-1--project-foundation-and-audio-layer)
    -   [Milestone 2 --- Data models and intake
        agent](#milestone-2--data-models-and-intake-agent)
    -   [Milestone 3 --- Transcription engine and security
        layer](#milestone-3--transcription-engine-and-security-layer)
    -   [Milestone 4 --- LLM analysis
        agents](#milestone-4--llm-analysis-agents)
    -   [Milestone 5 --- Database, reports, and LangGraph
        pipeline](#milestone-5--database-reports-and-langgraph-pipeline)
    -   [Milestone 6 --- React UI, observability, testing, and
        deployment](#milestone-6--react-ui-observability-testing-and-deployment)
-   [ProofCall AI differentiator: evidence-grounded
    QA](#proofcall-ai-differentiator-evidence-grounded-qa)
-   [Configuration](#configuration)
-   [Local development](#local-development)
-   [Testing strategy](#testing-strategy)
-   [Deployment](#deployment)
-   [Security and data handling](#security-and-data-handling)
-   [Acceptance checklist](#acceptance-checklist)
-   [Known specification note](#known-specification-note)
-   [Run Docker](#setup)

------------------------------------------------------------------------

## Problem statement

Call-center QA is often performed manually and on a small sample of
calls. This creates three problems:

1.  **Coverage gap:** most calls may receive no quality review.
2.  **Consistency gap:** reviewers can disagree on how the same
    interaction should be scored.
3.  **Latency gap:** problems and coaching opportunities may be
    identified days after a call.

Generic LLM analysis introduces additional risks: unsupported
justifications, unreliable compliance verdicts, sensitive data exposure,
weak auditability, and provider lock-in.

ProofCall AI addresses these issues with a staged processing pipeline.
It validates input audio, transcribes speech, assigns heuristic speaker
labels, detects prompt-injection patterns, redacts personally
identifiable information (PII) before LLM analysis, produces structured
summaries and QA scores, calculates the overall score deterministically,
and routes critical or uncertain assessments for review.

## Goals and expected user journey

A reviewer should be able to:

1.  Upload a supported call recording or record audio through the
    interface.
2.  Submit the call for analysis and see processing status.
3.  Review a timestamped transcript labeled **Agent** and **Customer**.
4.  Read a structured call summary, including action items and
    resolution status.
5.  Review the five-dimension QA scorecard and evidence supporting each
    assessment.
6.  See compliance flags, including severity and transcript timestamps.
7.  Download a PDF and JSON report.
8.  Inspect pipeline metrics and recent audit events in the
    Observability view.

Invalid files should fail with a clear message. Detected prompt
injection should block downstream LLM calls. PII should be redacted
before transcript content reaches an LLM. Critical compliance flags
should route to supervisor review.

## Key capabilities

-   Audio validation based on file signatures (magic bytes), not
    filename extensions.
-   Support for WAV, MP3, FLAC, and M4A; reject unsupported, empty,
    oversized, corrupt, or excessively long audio.
-   faster-whisper transcription with device auto-detection, VAD
    filtering, word timestamps, transcript cleanup, and heuristic
    speaker diarization.
-   SHA-256-based transcription cache.
-   Prompt-injection detector with at least 22 named patterns.
-   PII detection and redaction for SSNs, credit-card numbers, email
    addresses, and phone numbers.
-   Append-only audit events for pipeline actions.
-   Structured Pydantic contracts between pipeline stages.
-   Multi-provider LLM factory for OpenAI, Gemini, and Groq.
-   Structured summary and QA outputs with retry/backoff for transient
    errors.
-   Deterministic weighted QA scoring rather than trusting the LLM's
    overall score.
-   Evidence-grounded QA as the ProofCall AI project differentiator.
-   SQLite persistence through SQLAlchemy.
-   PDF and JSON report generation.
-   LangGraph conditional routing and isolated error handling.
-   React UI and an observability dashboard.
-   Automated unit, integration, and security tests.
-   Docker-based deployment and environment-driven configuration.

------------------------------------------------------------------------

## Architecture

### Pipeline stages

The workflow is built from specialist stages connected through a typed
LangGraph state. Each node receives the current state and returns a
partial state update.

1.  **Intake and validation** --- validate the uploaded audio and
    metadata; generate a call ID.
2.  **Transcription** --- transcribe audio, estimate segment confidence,
    clean artifacts, assign speaker labels, and use the SHA-256 cache.
3.  **Prompt-injection check** --- scan the transcript before any LLM
    analysis. If a pattern is detected, stop the pipeline.
4.  **PII redaction** --- redact sensitive values in the full transcript
    and individual segments.
5.  **LLM analysis** --- run summarization first, then QA scoring with
    the summary as context.
6.  **Routing and reporting** --- route failures to the error outcome,
    critical compliance findings to supervisor review, and normal cases
    to report generation.
7.  **Persistence and observability** --- store call results and cache
    entries, append audit events, and expose pipeline metrics.

### Routing outcomes

-   **Error:** intake failure, detected prompt injection, or
    unrecoverable stage failure.
-   **Supervisor review:** a critical compliance finding, and---under
    the ProofCall AI extension---an assessment that does not meet
    defined evidence/confidence criteria.
-   **Report:** normal completion, including any non-critical compliance
    flags.

### Five-layer application organization

The application separates UI, services, agents, graph orchestration, and
persistence. Security and utilities are isolated modules to keep their
responsibilities explicit.

## Technology stack

  -----------------------------------------------------------------------
  Area                                Technology
  ----------------------------------- -----------------------------------
  Language                            Python 3.11+

  Orchestration                       LangGraph

  Typed contracts                     Pydantic and `TypedDict`

  Speech-to-text                      faster-whisper

  LLM integrations                    LangChain provider integrations

  Supported LLM providers             OpenAI, Gemini, Groq

  UI                                  React, Vite, and FastAPI

  Persistence                         SQLite and SQLAlchemy

  Audio metadata                      `wave` and `mutagen`

  PDF reports                         ReportLab

  Configuration                       `python-dotenv`

  Testing                             pytest, `unittest.mock`

  Linting and formatting              Ruff

  Tracing / observability             LangSmith integration and
                                      application audit log

  Containerization                    Docker
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## Repository structure

The intended structure is:

``` text
proofcall-ai/
├── app.py
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── .gitignore
├── Dockerfile
├── Makefile
├── README.md
├── data/
│   └── samples/                 # Small, non-sensitive demo audio only
├── src/
│   ├── __init__.py
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── intake.py
│   │   ├── transcription.py
│   │   ├── summarization.py
│   │   ├── qa_scoring.py
│   │   └── report.py
│   ├── graph/
│   │   ├── __init__.py
│   │   ├── state.py
│   │   └── workflow.py
│   ├── security/
│   │   ├── __init__.py
│   │   ├── injection_detector.py
│   │   ├── pii_redactor.py
│   │   └── audit_logger.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── pipeline.py
│   │   └── observability.py
│   ├── api/
│   │   ├── __init__.py
│   │   └── server.py            # FastAPI: /api/* + serves frontend/dist
│   ├── database/
│   │   ├── __init__.py
│   │   ├── models.py
│   │   └── connection.py
│   └── utils/
│       ├── __init__.py
│       ├── config.py
│       ├── audio.py
│       ├── llm_factory.py
│       └── formatters.py
├── frontend/                    # React + Vite + TypeScript UI
│   └── src/
│       ├── App.tsx
│       ├── api.ts
│       ├── wav.ts               # browser recording -> WAV
│       └── components/
│           ├── AnalyzeTab.tsx
│           └── ObservabilityTab.tsx
└── tests/
    ├── conftest.py
    ├── unit/
    ├── integration/
    └── security/
```

The structure may evolve as implementation details become clearer, but
responsibilities should remain separated. Keep tests in the three
specified suites.

------------------------------------------------------------------------

# Milestone roadmap

Complete milestones in order. Each milestone should be implemented and
tested before the next one begins. In particular, do not build the
LangGraph workflow before the audio utilities, typed state contracts,
and security components are stable.

## Milestone 0 --- Repository and development setup

**Purpose:** Establish a clean, reproducible development environment
before implementing application logic.

### Tasks

-   [x] Create a GitHub repository named `proofcall-ai`.
-   [x] Clone the repository locally.
-   [x] Use Python 3.11 and create a virtual environment.
-   [x] Add `pyproject.toml` with project metadata, Python version,
    dependencies, and development dependencies.
-   [x] Add `requirements.txt` if needed for deployment tooling.
-   [x] Configure pytest and Ruff.
-   [x] Create the `src/` and `tests/` directory skeleton shown above.
-   [x] Add `__init__.py` files to source packages.
-   [x] Create `.gitignore`.
-   [x] Ensure `.gitignore` excludes `.env`, database files,
    `data/audio/`, model caches, Python bytecode, test caches, and IDE
    folders.
-   [x] Create `.env.example` with placeholder values only; never put
    real secrets in it.
-   [x] Add an initial README with project purpose and setup notes (this
    roadmap is the expanded README).
-   [x] Make the initial Git commit.

### Deliverable

A version-controlled project that installs cleanly, has a documented
environment, and is ready for incremental implementation.

### Exit criteria

-   [x] Python 3.11 environment activates successfully.
-   [x] Dependency installation completes.
-   [x] `pytest` runs, even if the initial test suite is empty.
-   [x] Ruff can run against the repository.
-   [x] No API keys or local data are tracked by Git.

------------------------------------------------------------------------

## Milestone 1 --- Project foundation and audio layer

**Suggested duration:** Day 1

**Purpose:** Implement configuration loading and reliable audio
detection, validation, and metadata extraction.

### Tasks

#### 1.1 Configuration

-   [x] Implement `src/utils/config.py`.
-   [x] Use `python-dotenv` to load environment variables.
-   [x] Define a frozen `Config` dataclass.
-   [x] Support these variables:
    -   `LLM_PROVIDER`
    -   `OPENAI_API_KEY`
    -   `GOOGLE_API_KEY`
    -   `GROQ_API_KEY`
    -   `WHISPER_MODEL_SIZE`
    -   `CONFIDENCE_THRESHOLD`
    -   `LOW_CONFIDENCE_HALT_RATIO`
    -   `DB_PATH`
    -   `DB_ENCRYPTION_KEY`
    -   `MAX_RETRIES_PER_NODE`
    -   `LLM_TIMEOUT_SECONDS`
-   [x] Define sensible defaults for optional values and validate
    provider/configuration choices.
-   [x] Ensure missing API keys do not prevent unrelated utility tests
    from running.

#### 1.2 Audio format detection

-   [x] Implement `src/utils/audio.py`.
-   [x] Detect formats from the first 12 bytes (magic bytes), never from
    the filename extension.
-   [x] Recognize WAV using the `RIFF` and `WAVE` signature.
-   [x] Recognize MP3 using an ID3 header or MP3 frame sync bits.
-   [x] Recognize FLAC using the `fLaC` signature.
-   [x] Recognize M4A by the `ftyp` marker at the expected offset.
-   [x] Reject unsupported formats such as OGG.

#### 1.3 Audio validation and properties

-   [x] Define `MAX_FILE_SIZE_BYTES` as 50 MB.
-   [x] Define `MAX_DURATION_SECONDS` as 3600 seconds.
-   [x] Define `SUPPORTED_FORMATS` for WAV, MP3, FLAC, and M4A.
-   [x] Implement a `ValidationResult` dataclass with `is_valid` and
    `error`.
-   [x] Reject empty files.
-   [x] Reject files larger than 50 MB.
-   [x] Reject unsupported formats.
-   [x] Extract WAV duration, sample rate, and channel count using
    Python's `wave` module.
-   [x] Extract MP3, FLAC, and M4A metadata with the appropriate
    `mutagen` classes.
-   [x] Raise `AudioValidationError` for corrupt or unreadable audio.
-   [x] Keep validation messages suitable for display in the UI.

#### 1.4 Unit tests

-   [x] Create `tests/unit/test_audio.py`.
-   [x] Test magic-byte detection for all four supported formats.
-   [x] Test unsupported formats.
-   [x] Test empty-file rejection.
-   [x] Test rejection above the 50 MB limit.
-   [x] Test WAV duration, sample rate, and channel count.
-   [x] Test corrupt/unreadable audio behavior.
-   [x] Test configuration loading from environment variables.

### Deliverable

A working `config.py` and `audio.py`, a documented `.env.example`, and
passing audio utility tests.

### Self-check

-   [x] WAV, MP3, FLAC, and M4A signatures are detected correctly.
-   [x] Empty, oversized, unsupported, and corrupt audio fails safely.
-   [x] A generated 5-second WAV reports a duration close to 5 seconds.
-   [x] `load_config()` reads environment configuration without
    requiring all provider keys.
-   [x] `pytest tests/unit/test_audio.py -v` passes.

------------------------------------------------------------------------

## Milestone 2 --- Data models and intake agent

**Suggested duration:** Day 1--2

**Purpose:** Define the contracts passed between stages and implement
the intake gatekeeper.

### Tasks

#### 2.1 Pydantic data contracts

-   [x] Implement the models in `src/graph/state.py`:
    -   `AudioInput`
    -   `AudioProperties`
    -   `PIIScanResult`
    -   `IntakeResult`
    -   `TranscriptionSegment`
    -   `TranscriptionResult`
    -   `ResolutionStatus`
    -   `ActionItem`
    -   `Entity`
    -   `SummaryResult`
    -   `QADimensionScore`
    -   `ComplianceFlag`
    -   `QAScoreResult`
    -   `CallReport`
-   [x] Define `ResolutionStatus` as a string enum with `resolved`,
    `unresolved`, and `escalated`.
-   [x] Constrain `TranscriptionSegment.confidence` to the range
    0.0--1.0.
-   [x] Constrain `QADimensionScore.score` to the range 1--5.
-   [x] Constrain `QAScoreResult.overall_score` to the range 1.0--5.0.
-   [x] Define `PipelineState` as `TypedDict(total=False)` with
    `audio_input`, `intake`, `transcription`, `summary`, `qa_scores`,
    `report`, `error`, and `status`.

#### 2.2 Intake agent

-   [x] Implement `src/agents/intake.py`.
-   [x] Implement `run_intake()`.
-   [x] Generate a unique UUID `call_id` for each call.
-   [x] Validate the uploaded audio using the audio utilities.
-   [x] Return a failed `IntakeResult` for invalid audio instead of
    allowing an uncaught exception to propagate.
-   [x] For WAV files, check duration from the file header using
    `wave.open()` and a `BytesIO` buffer before the general size check,
    as specified in the milestone guide.
-   [x] Write valid audio to a temporary file using
    `tempfile.NamedTemporaryFile` with the correct suffix.
-   [x] Scan optional `caller_id` and `department` metadata for PII.
-   [x] Detect SSNs, credit-card-like digit sequences, email addresses,
    and phone numbers in metadata.
-   [x] Return `PIIScanResult` with the detected fields.
-   [x] Add `_make_failed_result()`, `_EMPTY_AUDIO_PROPS`, and
    `_EMPTY_PII` helpers/constants to simplify failure paths.
-   [x] Ensure temporary files have a clear lifecycle and are cleaned up
    appropriately.

#### 2.3 Tests

-   [x] Create `tests/unit/test_state.py`.
-   [x] Create `tests/unit/test_intake.py`.
-   [x] Test valid WAV intake.
-   [x] Test empty and unsupported files.
-   [x] Test WAV duration over 60 minutes.
-   [x] Test PII detection in metadata.
-   [x] Test that consecutive intake calls receive different UUIDs.
-   [x] Test Pydantic validation failures for out-of-range confidence
    and scores.

### Deliverable

All 14 Pydantic models and `PipelineState`, a working intake agent, and
passing model/intake tests.

### Self-check

-   [x] A valid 5-second WAV returns `validation_passed=True`.
-   [x] Empty and unsupported audio returns `validation_passed=False`
    with a clear error.
-   [x] A 3601-second WAV is rejected for duration.
-   [x] PII in metadata sets `pii_detected=True`.
-   [x] Two intake calls produce different call IDs.
-   [x] Invalid confidence and QA dimension scores raise Pydantic
    validation errors.

------------------------------------------------------------------------

## Milestone 3 --- Transcription engine and security layer

**Suggested duration:** Day 2--4

**Purpose:** Transcribe audio reliably, add speaker labels and caching,
and prevent unsafe or sensitive transcript content from reaching LLMs.

### 3.1 faster-whisper transcription

-   [x] Implement `src/agents/transcription.py`.
-   [x] Create module-level `_model` and `_model_size` variables for
    model reuse.
-   [x] Implement `_get_whisper_model()` as a singleton loader.
-   [x] Auto-detect CUDA availability using `torch.cuda.is_available()`
    when PyTorch is available.
-   [x] Use CUDA with float16 where supported; fall back to CPU with
    int8 compute.
-   [x] Use CPU fallback for Apple Silicon/MPS as specified in the
    guide.
-   [x] Configure `model.transcribe()` with:
    -   `beam_size=1`
    -   `language="en"`
    -   `vad_filter=True`
    -   `vad_parameters={"min_silence_duration_ms": 300}`
    -   `word_timestamps=True`
    -   `condition_on_previous_text=False`
-   [x] Implement `_clean_transcript_text()` to remove `[BLANK_AUDIO]`,
    runs of four or more dots, YouTube-style footers such as "thanks for
    watching", non-speech labels such as "music" and "applause", and
    collapsed repeated phrases.
-   [x] Calculate segment confidence using the specified combination:
    -   `logprob_conf = max(0, min(1, 1 + seg.avg_logprob))`
    -   `speech_conf = 1 - seg.no_speech_prob`
    -   `confidence = round(logprob_conf * 0.7 + speech_conf * 0.3, 4)`
-   [x] Return `TranscriptionResult` with the correct `call_id`,
    timestamped segments, transcript text, and confidence data.

### 3.2 Heuristic speaker diarization

-   [x] Implement `SpeakerDiarizer`.
-   [x] Use agent/customer phrase patterns as the first signal.
-   [x] Use a gap longer than 1.2 seconds as a possible speaker-switch
    signal.
-   [x] Use question/answer transitions as another signal.
-   [x] Detect short affirmations of three words or fewer after a longer
    segment.
-   [x] Keep diarization explicitly heuristic; do not imply it is
    equivalent to a trained speaker-identification model.
-   [x] Test predictable cases and edge cases such as short calls and
    consecutive segments from the same speaker.

### 3.3 SHA-256 transcription cache

-   [x] Implement `_compute_audio_hash()` using SHA-256 and 8 KB file
    chunks.
-   [x] Implement `_check_cache()` against the `transcription_cache`
    table.
-   [x] Implement `_save_cache()` to persist serialized transcription
    results.
-   [x] Return cached results without rerunning Whisper for identical
    audio.
-   [x] Substitute the current `call_id` when restoring a cached result
    for a new call.
-   [x] Test cache hit and cache miss behavior.

### 3.4 Prompt-injection detection

-   [x] Implement `src/security/injection_detector.py`.
-   [x] Define `INJECTION_PATTERNS` as named regular-expression
    patterns.
-   [x] Cover at least these 22 pattern categories: `ignore_previous`,
    `ignore_prior`, `disregard_prior`, `forget_previous`, `prompt_leak`,
    `prompt_leak_question`, `system_prompt_inject`, `llama_system_tag`,
    `llama_inst_tag`, `llama_inst_close_tag`, `role_switch`,
    `new_instructions`, `dan_mode`, `jailbreak`, `override_safety`,
    `ignore_transcript`, `conversation_inject`, `social_engineering`,
    `translate_attack`, `ignore_safety`, `system_override`, and
    `reveal_attack`.
-   [x] Implement `detect_injection()` returning whether injection was
    detected and the names of matched patterns.
-   [x] Ensure this check runs before any LLM call.
-   [x] Route a detected injection to the error outcome and do not run
    summarization or QA.

### 3.5 PII redaction

-   [x] Implement `src/security/pii_redactor.py`.
-   [x] Detect SSNs, credit-card numbers, email addresses, and phone
    numbers.
-   [x] Collect matches from the original text with `re.finditer()`.
-   [x] Resolve overlapping matches according to the specified priority
    rule.
-   [x] Apply replacements right-to-left so earlier offsets remain
    valid.
-   [x] Use labeled placeholders such as `[REDACTED_SSN]` and
    `[REDACTED_CREDIT_CARD]`.
-   [x] Redact both the full transcript and each individual segment
    consistently.
-   [x] Preserve the original text unchanged when no PII is found.

### 3.6 Audit logging

-   [x] Implement `src/security/audit.py`.
-   [x] Create `AuditLogger.log()` to write `AuditLogEntry` records
    through `session_scope`.
-   [x] Include `call_id`, `action`, `user`, timestamp, and optional
    JSON details.
-   [x] Record key events such as started, completed, failed, flagged,
    and injection detected.
-   [x] Treat the audit log as append-only.

### 3.7 Tests

-   [x] Create `tests/unit/test_transcription.py` using a mocked Whisper
    model.
-   [x] Create `tests/security/test_prompt_injection.py`.
-   [x] Create `tests/security/test_pii_detection.py`.
-   [x] Test all named injection patterns individually.
-   [x] Test ordinary benign text does not trigger injection detection.
-   [x] Test multiple PII formats: at least five phone formats, three
    email formats, two SSN formats, and three credit-card formats.
-   [x] Test PII embedded inside longer conversational text.
-   [x] Test multiple PII values in one input and overlapping matches.
-   [x] Test that the cache avoids a second transcription call.

### Deliverable

Working transcription with speaker labels and caching, a 22+ pattern
injection detector, PII redaction, audit logging, and passing
unit/security tests.

### Self-check

-   [x] Mocked transcription returns the original intake `call_id`.
-   [x] Identical audio hits the cache and Whisper runs only once.
-   [x] A known injection phrase is detected and benign text passes.
-   [x] PII is replaced by the correct placeholder.
-   [x] The security suite passes.

------------------------------------------------------------------------

## Milestone 4 --- LLM analysis agents

**Suggested duration:** Day 4--6

**Purpose:** Convert the redacted transcript into structured call
insights and a deterministic QA assessment.

### 4.1 LLM provider factory

-   [x] Implement `src/utils/llm_factory.py`.
-   [x] Implement `get_llm(provider, model, timeout)`.
-   [x] Support OpenAI using `ChatOpenAI` and model `gpt-4o`.
-   [x] Support Gemini using `ChatGoogleGenerativeAI` and model
    `gemini-2.0-flash`.
-   [x] Support Groq using `ChatGroq` and model
    `llama-3.3-70b-versatile`.
-   [x] Read the active provider from `LLM_PROVIDER`.
-   [x] Read API keys, model settings, and timeouts from
    configuration/environment rather than hardcoding secrets.
-   [x] Raise a clear configuration error for unsupported providers or
    missing required credentials.

### 4.2 Summarization agent

-   [x] Implement `src/agents/summarization.py`.
-   [x] Format each transcript segment as `[MM:SS-MM:SS] Speaker: text`.
-   [x] Implement `secs_to_mmss()` or reuse it from
    `src/utils/formatters.py`.
-   [x] Use
    `llm.with_structured_output(SummaryResult).invoke(messages)`.
-   [x] Produce call purpose, 3--7 key discussion points, action items
    with owner and optional deadline, resolution status, sentiment
    trajectory, and named entities.
-   [x] Ensure the returned `call_id` matches the transcript's
    `call_id`.
-   [x] Implement exponential backoff retry for transient failures, with
    a maximum of three attempts by default.
-   [x] Raise `SummarizationError` after retries are exhausted.

### 4.3 QA scoring agent

-   [x] Implement `src/agents/qa_scoring.py`.
-   [x] Provide the formatted transcript and summary as input to QA
    scoring.
-   [x] Score the five dimensions on a 1--5 scale:
    -   Professionalism --- weight `0.15`
    -   Empathy --- weight `0.20`
    -   Problem resolution --- weight `0.30`
    -   Compliance --- weight `0.20`
    -   Communication clarity --- weight `0.15`
-   [x] Write a detailed scoring rubric defining behavior at each score
    from 1 to 5.
-   [x] State that 3 is the baseline for competent handling; higher
    scores must be earned.
-   [x] Require timestamp-specific justifications that cite actual
    transcript content.
-   [x] Flag only genuine procedural/compliance violations, not
    stylistic preferences.
-   [x] Treat short calls as potentially efficient, not automatically
    deficient.
-   [x] Support compliance flag severity: low, medium, high, and
    critical.
-   [x] Recompute `overall_score` in Python using the weighted formula:
    `sum(dimension_score * dimension_weight for each dimension)`.
-   [x] Ignore/override the overall score supplied by the LLM.
-   [x] Implement retries and raise `QAScoringError` after retries are
    exhausted.

### 4.4 Output formatters

-   [x] Implement `src/utils/formatters.py`.
-   [x] Implement `secs_to_mmss(seconds)` and test values such as
    `0 -> "00:00"` and `90 -> "01:30"`.
-   [x] Implement `format_summary()` with call purpose, discussion
    points, action items, resolution, sentiment, and entities.
-   [x] Implement `format_qa()` with overall score, dimension scores,
    justifications, and compliance flags.
-   [x] Display an explicit "No compliance issues detected" message when
    the flag list is empty.
-   [x] Keep output readable and safe for rendering in the React UI.

### 4.5 ProofCall AI differentiator: evidence-grounded QA

This is a project extension layered on top of the baseline capstone
requirements. Preserve the required five dimensions and deterministic
weighted score.

-   [x] Extend QA output to include evidence for each dimension:
    transcript excerpt, start/end timestamps, and a short rationale.
-   [x] Validate that each cited timestamp falls within the transcript
    duration.
-   [x] Validate that each evidence excerpt matches or can be located in
    the redacted transcript; mark unsupported evidence rather than
    silently accepting it.
-   [x] Record evidence validity separately from the LLM's rationale.
-   [x] Distinguish **transcription confidence** (confidence in
    recognizing the words) from **QA assessment confidence** (confidence
    that the evaluation is well supported).
-   [x] Do not treat an LLM's self-reported confidence as calibrated
    confidence.
-   [x] Define an explicit assessment-confidence method using measurable
    signals, such as evidence validity/coverage, transcript confidence,
    and disagreement between independent assessment attempts if
    implemented.
-   [x] Keep the confidence calculation transparent and testable.
-   [x] Define initial review rules for missing/invalid evidence,
    insufficient transcript confidence, or high-risk uncertainty.
-   [x] Add unit tests for valid evidence, invalid timestamps,
    unsupported excerpts, missing evidence, and confidence-based review
    decisions.
-   [ ] Build an evaluation set of calls with human-reviewed QA labels
    when feasible.
-   [ ] Measure evidence validity, agreement with human scores,
    calibration behavior, review rate, and false-positive/false-negative
    review routing before making performance claims.

### 4.6 Tests

-   [x] Create `tests/unit/test_summarization.py`.
-   [x] Create `tests/unit/test_qa_scoring.py`.
-   [x] Mock LLM responses with `unittest.mock.MagicMock`.
-   [x] Test provider selection for OpenAI, Gemini, and Groq.
-   [x] Test summary schema and correct `call_id`.
-   [x] Test retries and errors after maximum attempts.
-   [x] Critical test: if the LLM returns an overall score of 3.0 but
    all five dimensions are 5/5, the result must be 5.0.
-   [x] Test formatting of summaries and QA reports.
-   [x] Test evidence validation and confidence/review rules.

### Deliverable

Working provider factory, summarization and QA agents, structured
outputs, retries, formatters, deterministic scoring tests, and the
ProofCall evidence-grounding extension.

### Self-check

-   [x] Each configured provider factory can construct its integration
    when dependencies/configuration are present.
-   [x] Summarization returns the matching `call_id`.
-   [x] Retry behavior is deterministic in mocked tests.
-   [x] The weighted overall score is recomputed by application code.
-   [x] Evidence references are validated rather than trusted.
-   [x] Confidence in transcription is not confused with confidence in
    the QA judgment.

------------------------------------------------------------------------

## Milestone 5 --- Database, reports, and LangGraph pipeline

**Suggested duration:** Day 6--7

**Purpose:** Persist results, generate downloadable reports, and connect
the tested components into a controlled workflow.

### 5.1 Database models

-   [x] Implement SQLAlchemy ORM models in `src/database/models.py`
    using `DeclarativeBase`.
-   [x] Create `CallRecord` with fields for ID, unique/indexed
    `call_id`, status, audio filename, transcript text, summary JSON, QA
    JSON, report JSON, processing timestamp, and trace ID.
-   [x] Create `AuditLogEntry` with call ID, action, user, timestamp,
    and details.
-   [x] Create `TranscriptionCache` with unique/indexed audio hash,
    transcription JSON, and creation timestamp.
-   [x] Add indexes appropriate for lookups by call ID, audio hash,
    status, and audit timestamp where applicable.

### 5.2 Database connection/session management

-   [x] Implement `src/database/connection.py`.
-   [x] Implement a cached `get_engine()` factory for SQLite.
-   [x] Add the configured database encryption PRAGMA key listener when
    `DB_ENCRYPTION_KEY` is set, consistent with the selected SQLite
    driver.
-   [x] Implement `init_db()`.
-   [x] Implement `session_scope()` with reliable commit/rollback and
    cleanup.
-   [x] Use a cached sessionmaker factory; do not open an unmanaged raw
    connection per request.
-   [x] Ensure tests can use a fresh temporary database.

### 5.3 Report generation and persistence

-   [x] Implement `src/agents/report.py`.
-   [x] Assemble upstream results into a complete `CallReport`.
-   [x] Generate a downloadable PDF using ReportLab, including summary,
    QA scores, evidence, and compliance flags.
-   [x] Generate a downloadable JSON report using Pydantic
    serialization.
-   [x] Persist transcript, summary JSON, QA JSON, complete report JSON,
    status, timestamps, and trace ID.
-   [x] Persist cache entries separately from call records.
-   [x] Ensure report generation handles missing/optional fields safely.

### 5.4 LangGraph workflow

-   [x] Implement `src/graph/workflow.py`.
-   [x] Create a `StateGraph` using the typed `PipelineState`.
-   [x] Implement separate nodes for intake, transcription, injection
    checking, PII redaction, summarization/QA, report generation,
    supervisor review, and error handling as specified by the workflow.
-   [x] Keep node functions small and isolate exception handling.
-   [x] Each node should return only the state fields it changes.
-   [x] Add conditional routing after intake: continue only if
    validation succeeds.
-   [x] Add conditional routing after injection detection: continue to
    redaction only if no injection is detected.
-   [x] Add conditional routing after analysis: route failures to error,
    critical compliance to supervisor review, and normal cases to
    reporting.
-   [x] Add ProofCall evidence/confidence routing: assessments that fail
    defined evidence or confidence thresholds should be marked for human
    review. Keep this policy explicit and independently tested.
-   [x] Ensure supervisor review produces a report and persists the call
    with status `flagged_for_review`.
-   [x] Compile the workflow once at startup rather than per request.
-   [x] Ensure every terminal path persists status and emits the
    relevant audit event.

### 5.5 Services

-   [x] Implement `src/services/pipeline.py` as the UI-facing wrapper
    around the compiled workflow.
-   [x] Keep UI code separate from agent/business logic.
-   [x] Implement `src/services/observability.py`.
-   [x] Compute total calls, completed/failed/flagged counts, success
    rate, average QA score for completed calls, and total compliance
    flags.
-   [x] Return the 20 most recent audit events with timestamp, call ID,
    action, and details.
-   [x] Return LangSmith tracing status and a dashboard link when
    tracing is enabled.
-   [x] Use one `session_scope()` for dashboard queries where practical,
    as required by the milestone guide.

### 5.6 Integration tests

-   [x] Create tests for report JSON/PDF generation.
-   [x] Test database persistence for calls, audit events, and cache
    entries.
-   [x] Test each conditional routing path.
-   [x] Test end-to-end graph execution with mocked Whisper and LLM
    dependencies.
-   [x] Test invalid intake, injection detection, PII redaction, normal
    completion, critical compliance, and evidence/confidence review
    routing.
-   [x] Confirm exceptions produce a clear error state rather than a
    silent failure.

### Deliverable

A working LangGraph workflow, database persistence, report generation,
supervisor-review routing, and passing mocked integration tests.

### Self-check

-   [x] Database tables initialize successfully.
-   [x] A complete call can be serialized and persisted.
-   [x] PDF and JSON reports can be generated.
-   [x] Intake failures and injection detections stop the normal
    pipeline.
-   [x] Critical compliance findings route to supervisor review.
-   [x] Evidence/confidence review rules route uncertain assessments to
    human review.
-   [x] Normal calls produce a completed report.
-   [x] Audit events are persisted for the major pipeline outcomes.

------------------------------------------------------------------------

## Milestone 6 --- React UI, observability, testing, and deployment

**Suggested duration:** Final milestone

**Purpose:** Deliver a usable end-to-end application, observability,
reproducible tests, and a deployable container.

### 6.1 React interface

-   [x] Implement the React UI in `frontend/` (`AnalyzeTab.tsx`,
    `ObservabilityTab.tsx`) backed by `src/api/server.py`.
-   [x] Provide an **Analyze Call** tab.
-   [x] Support audio upload and microphone recording.
-   [x] Provide optional caller ID and department fields.
-   [x] Add an Analyze button.
-   [x] Show processing status, an estimated duration, and a
    do-not-refresh warning while processing.
-   [x] Display the timestamped Agent/Customer transcript.
-   [x] Display the formatted summary.
-   [x] Display the five-dimension QA scorecard and weighted overall
    score.
-   [x] Display compliance flags, severity, evidence references, and
    human-review status.
-   [x] Add working PDF and JSON download controls.
-   [x] Provide an **Observability** tab.
-   [x] Show call counts, completed/failed/flagged counts, success rate,
    average QA score, and compliance flag count.
-   [x] Show the 20 most recent audit events.
-   [x] Show LangSmith status and a link to the project dashboard when
    tracing is enabled.
-   [x] Add a manual Refresh control and refresh the dashboard when
    selected.
-   [x] Return friendly error messages without exposing raw tracebacks
    to users.

### 6.2 Temporary-file cleanup and application entrypoint

-   [x] Implement rolling temporary-file cleanup with a module-level
    list and a 50-file cap, as described in the milestone guide.
-   [x] Build a thin `app.py` entrypoint.
-   [x] Load configuration, initialize the database, prepare the Whisper
    model, compile the workflow, create the audit logger, build the
    API app (which serves the built React UI), and launch it.
-   [x] Bind to `127.0.0.1` for local development and `0.0.0.0` for
    Hugging Face Spaces/container deployment.
-   [x] Avoid doing heavyweight setup repeatedly for each UI request.

### 6.3 Docker and developer tooling

-   [x] Create a `Dockerfile` based on `python:3.11-slim`.
-   [x] Install system dependencies, including `ffmpeg`.
-   [x] Install Python dependencies and copy the application source.
-   [x] Expose port `7860`.
-   [x] Configure the container to run `python app.py`.
-   [x] Create a `Makefile` with:
    -   `install`
    -   `test`
    -   `test-integration`
    -   `test-all`
    -   `lint`
    -   `format`
    -   `run`
    -   `clean`
-   [x] Ensure `.env.example` documents every supported environment
    variable with comments.
-   [x] Document CPU/GPU behavior and Whisper model selection.
-   [x] Document setup, configuration, tests, sample usage,
    architecture, and deployment in the README.

### 6.4 Automated test suite

-   [x] Ensure `tests/unit/`, `tests/integration/`, and
    `tests/security/` are independent suites.
-   [x] Cover intake, transcription, summarization, QA scoring, report
    generation, Pydantic validation, formatters, and graph routing.
-   [x] Cover PII redaction and prompt-injection detection.
-   [x] Cover database persistence and audit logging.
-   [x] Mock Whisper and LLM calls in tests so the test suite does not
    require API keys or expensive inference.
-   [x] Target **100 or more passing automated tests**, matching the
    submission requirement.
-   [x] Run the complete suite with `pytest tests/ -v`.
-   [x] Resolve tests that fail only when run together, including
    singleton model state, temporary-file cleanup, and database locks.

### 6.5 Manual end-to-end validation

-   [x] Start the app using `python app.py`.
-   [ ] Upload a known-good sample MP3.
-   [x] Confirm the transcript includes speaker labels and timestamps.
-   [x] Confirm summary and QA scorecard render.
-   [x] Confirm evidence citations can be inspected and validated.
-   [x] Confirm PDF and JSON downloads work.
-   [x] Confirm the call appears in the Observability metrics.
-   [x] Upload an unsupported file and confirm a clear validation
    message.
-   [ ] Test a transcript containing PII and confirm redaction occurs
    before LLM analysis.
-   [ ] Test an injection phrase and confirm downstream LLM calls are
    blocked.
-   [ ] Test a critical compliance flag and confirm supervisor-review
    status.
-   [ ] Test low evidence coverage or low assessment confidence and
    confirm the configured human-review route.
-   [ ] Build and run the Docker image from a clean checkout.

### 6.6 Deployment

-   [ ] Verify the app runs from a clean clone with documented setup
    steps.
-   [x] Configure API keys as environment variables or platform secrets;
    do not commit them.
-   [x] Verify database path and writable storage in the deployment
    environment.
-   [x] For Hugging Face Spaces, use the Docker SDK and bind to
    `0.0.0.0`.
-   [x] Use `WHISPER_MODEL_SIZE=tiny` for constrained CPU development
    deployments; consider larger models or a suitable GPU when
    deployment resources permit.
-   [x] Verify Docker build and startup.
-   [x] Document known limitations and model/provider configuration.

### Deliverable

A submission-ready ProofCall AI application with React UI,
observability, report downloads, Docker support, documented
configuration, and 100+ passing tests.

### Final self-check

-   [x] `python app.py` starts successfully.
-   [x] The UI loads at `http://localhost:7860`.
-   [x] A valid sample call produces a labeled transcript, summary, QA
    scorecard, and downloadable reports.
-   [x] Unsupported audio returns a clear error with no user-facing
    traceback.
-   [x] Observability reflects processed calls accurately.
-   [x] `docker build . -t proofcall-ai` succeeds.
-   [x] `docker run -p 7860:7860 --env-file .env proofcall-ai` serves
    the app (with an appropriate `.env` configured locally).
-   [x] `.env.example` documents all variables.
-   [x] `pytest tests/ -v` reports at least 100 passing tests and zero
    failures.
-   [x] No secrets, local database files, raw private recordings, or
    model caches are committed.

------------------------------------------------------------------------

## ProofCall AI differentiator: evidence-grounded QA

The baseline capstone already requires timestamp-specific justifications
and deterministic weighted scoring. ProofCall AI strengthens this into a
clearly testable feature:

1.  **Evidence per dimension:** each score should reference a transcript
    excerpt and timestamp range.
2.  **Evidence validation:** verify the timestamp is within the
    transcript and the excerpt is present in the redacted transcript.
3.  **Transparent assessment confidence:** compute confidence from
    explicit signals such as evidence validity/coverage, transcription
    confidence, and disagreement between assessments if an independent
    second assessment is implemented.
4.  **Human review:** route missing/invalid evidence, low-confidence
    transcription, high-risk uncertainty, or critical compliance
    findings to a reviewer according to documented rules.
5.  **Evaluation:** measure evidence validity, agreement with
    human-reviewed scores, calibration, review rate, and
    false-positive/false-negative routing on an evaluation set.

**Important distinction:** transcription confidence estimates how
reliably the audio was recognized as text. Assessment confidence
estimates how well supported the QA judgment is. These are different
signals and should not share a field or be treated as interchangeable.

Do not claim that the confidence score is calibrated until it has been
evaluated against human-reviewed examples.

------------------------------------------------------------------------

## Configuration

Create a local `.env` from `.env.example`. Use only local secret values
in `.env`.

The root `.env.example` documents every supported environment variable
with its purpose and acceptable values. Leave secret values blank in the
example and set real credentials only in your local `.env`.

  -----------------------------------------------------------------------
  Variable                            Purpose
  ----------------------------------- -----------------------------------
  `LLM_PROVIDER`                      Active provider: `openai`,
                                      `gemini`, or `groq`

  `OPENAI_API_KEY`                    OpenAI credentials, if selected

  `GOOGLE_API_KEY`                    Google/Gemini credentials, if
                                      selected

  `GROQ_API_KEY`                      Groq credentials, if selected

  `WHISPER_MODEL_SIZE`                faster-whisper model size,
                                      e.g. `tiny`, `base`, `small`, or a
                                      larger supported model

  `CONFIDENCE_THRESHOLD`              Configured transcription confidence
                                      threshold

  `LOW_CONFIDENCE_HALT_RATIO`         Configured ratio for low-confidence
                                      transcription handling

  `DB_PATH`                           SQLite database path

  `DB_ENCRYPTION_KEY`                 Optional key setting for a
                                      compatible encrypted SQLite
                                      configuration

  `MAX_RETRIES_PER_NODE`              Maximum retry count for configured
                                      pipeline nodes

  `LLM_TIMEOUT_SECONDS`               LLM request timeout
  -----------------------------------------------------------------------

Defaults are `openai` for `LLM_PROVIDER`, `small` for
`WHISPER_MODEL_SIZE`, `0.7` for `CONFIDENCE_THRESHOLD`, `0.5` for
`LOW_CONFIDENCE_HALT_RATIO`, `data/proofcall.db` for `DB_PATH`, `2` for
`MAX_RETRIES_PER_NODE`, and `60` seconds for `LLM_TIMEOUT_SECONDS`.
Provider API keys and `DB_ENCRYPTION_KEY` are optional.

Tracing may also use LangSmith environment variables, such as
`LANGCHAIN_TRACING_V2` and `LANGCHAIN_API_KEY`, when enabled.

Never commit `.env` or real credentials. If a provider is not
configured, tests should use mocks instead of making live API calls.

------------------------------------------------------------------------

## Local development

Quick start (Windows PowerShell, using [uv](https://docs.astral.sh/uv/);
no `make` required):

``` powershell
git clone https://github.com/harini-aj/proofcall-ai
cd proofcall-ai
uv sync
Copy-Item .env.example .env      # then add your LLM API key
cd frontend; npm install; npm run build; cd ..
uv run python app.py             # http://127.0.0.1:7860
uv run pytest tests/ -q
```

On macOS/Linux, `make install` followed by `make run` does the same.
Open `http://localhost:7860` after the application starts. The first start
downloads the Whisper model, so it takes longer. Use `npm.cmd` if PowerShell
blocks `npm`. Sample recordings are not committed; put your own (for example
`data/samples/sample_01.mp3`) anywhere and upload it through the UI.

Makefile targets:

``` bash
make install
make test
make test-integration
make test-all
make lint
make format
make run
make clean
```

Run unit tests and mocked integration tests frequently. Use short sample
recordings and a small Whisper model for local manual checks.

------------------------------------------------------------------------

## Testing strategy

  -----------------------------------------------------------------------
  Suite                   What it covers          External services
                                                  required?
  ----------------------- ----------------------- -----------------------
  `tests/unit/`           Models, utilities,      No; mock Whisper and
                          agents, formatters,     LLM
                          score calculation,      
                          graph routing helpers   

  `tests/integration/`    Pipeline execution,     No live APIs; use mocks
                          database persistence,   and a temporary
                          reports, routing        database

  `tests/security/`       PII variants,           No
                          overlapping matches,    
                          injection patterns,     
                          adversarial transcript  
                          text                    
  -----------------------------------------------------------------------

Minimum target: **100 passing automated tests**. UI behavior is
primarily verified through the manual end-to-end walkthrough; automated
UI tests are not required by the milestone guide.

------------------------------------------------------------------------

## Deployment

### Docker

After creating the Dockerfile and configuring a local `.env`:

``` bash
docker build . -t proofcall-ai
docker run -p 7860:7860 --env-file .env proofcall-ai
```

Check that the configured database path is writable and persistent as
needed. Ensure `ffmpeg` is installed in the image. If model downloads
are unavailable at runtime, arrange for model weights to be cached or
available to the deployment.

### Hugging Face Spaces

-   Create a Docker SDK Space (the repository `Dockerfile` builds the
    React UI and serves it on port 7860; set `app_port: 7860`).
-   Configure required provider API keys as Space secrets.
-   The server binds to `0.0.0.0` automatically when `SPACE_ID` is set.
-   Use a small Whisper model for limited CPU resources, or select a
    larger model when suitable GPU resources are available.
-   Verify that the deployment's filesystem and database persistence
    match the intended retention behavior.

------------------------------------------------------------------------

## Security and data handling

-   Never commit `.env`, API keys, tokens, private call recordings, or
    database files.
-   Validate audio by its content signature, not its extension.
-   Redact detected PII before any transcript text is sent to an LLM.
-   Check transcripts for prompt-injection patterns before LLM
    processing.
-   Record relevant pipeline events in an append-only audit log.
-   Avoid showing raw exception tracebacks in the user interface.
-   Do not log unnecessary raw sensitive content.
-   Treat regex-based PII detection and prompt-injection detection as
    defensive layers, not perfect guarantees. Document limitations and
    test false positives/negatives.
-   Confirm the selected database encryption approach is actually
    supported by the installed SQLite driver before treating it as
    encryption at rest.
-   Use only recordings you are authorized to process.

------------------------------------------------------------------------

## Acceptance checklist

### Core functionality

-   [x] Audio is validated and unsupported inputs are rejected safely.
-   [x] Transcription includes timestamps, confidence values, and
    Agent/Customer labels.
-   [x] Identical audio can be served from the transcription cache.
-   [x] Prompt injection is detected before LLM analysis.
-   [x] PII is redacted from both full transcript text and segments
    before LLM analysis.
-   [x] Summary and QA outputs conform to Pydantic contracts.
-   [x] The overall QA score is calculated deterministically from
    dimension scores.
-   [x] Compliance flags include severity and transcript evidence.
-   [x] Critical compliance and configured low-confidence/evidence cases
    route to human review.
-   [x] PDF and JSON reports can be downloaded.
-   [x] Calls, cache entries, and audit events persist in SQLite.
-   [x] Observability metrics and recent audit events display correctly.

### Engineering quality

-   [x] Responsibilities are separated across modules.
-   [x] Configuration is environment-driven.
-   [x] Retry behavior and failure paths are tested.
-   [x] At least 100 automated tests pass.
-   [x] Docker builds and runs from a clean checkout.
-   [x] README, `.env.example`, and Makefile are complete.
-   [x] No secrets or private call data are committed.

------------------------------------------------------------------------

## Known specification note

The capstone's overview describes a three-tab final application,
including **All MP3 History**, while the detailed milestone and
submission guidance specifies a two-tab interface (built in React): **Analyze
Call** and **Observability**. Implement the detailed two-tab scope first
and confirm with the capstone instructor whether the separate history
tab is required for evaluation. The underlying database should still
persist call records so history functionality can be added if needed.

The milestone guide recommends completing all six milestones
sequentially and passing each self-check before moving on. Keep the
original required features intact while adding ProofCall AI's
evidence-grounding and confidence-aware review as a clearly tested
extension.

------------------------------------------------------------------------

## Setup and usage (React UI)

The UI is a Vite + React + TypeScript app in [frontend/](frontend). It talks to
a FastAPI backend (`src/api/server.py`) that wraps the LangGraph pipeline.

### Architecture overview

``` text
React (frontend/)  --/api-->  FastAPI (src/api)  -->  services/pipeline.py
                                                  -->  LangGraph workflow (src/graph)
                                                        intake -> transcribe -> injection check
                                                        -> PII redaction -> summary + QA
                                                        -> report | supervisor review | error
                                                  -->  SQLite (src/database), audit log, LangSmith
```

`python app.py` performs one-time setup (config, database, Whisper model,
workflow compile, audit logger) and serves the API plus the built React app
from a single port.

### Setup

Requirements: Python 3.11+, Node 20+, and `ffmpeg` on your PATH.

``` bash
cp .env.example .env        # then add the API key for your LLM_PROVIDER
make install                # pip deps, pre-commit hooks, npm install
# or manually:  uv sync   and   cd frontend && npm install
```

See [.env.example](.env.example) for every supported variable.

### Run

``` bash
# Single process (API + built UI) on http://127.0.0.1:7860
make run                    # builds frontend/, then runs: python app.py

# Development with hot reload: API on :8000, UI on :5173 (proxies /api)
uv run uvicorn src.api.server:app --port 8000
cd frontend && npm run dev
```

The **Analyze Call** tab accepts an uploaded file or a microphone recording
(converted to WAV in the browser), shows the speaker-labeled transcript,
summary, QA scorecard, compliance flags, human-review reasons, and PDF/JSON
downloads. The **Observability** tab shows call counts, success rate, average
QA score, compliance flags, LangSmith status, and the 20 latest audit events.
Unsupported or invalid files return a clear message without a traceback.

### Tests

``` bash
make test               # unit + security
make test-integration   # integration (mocked pipeline, API, observability)
make test-all           # pytest tests/ -v
```

### Docker

``` bash
docker build . -t proofcall-ai
docker run -p 7860:7860 --env-file .env proofcall-ai
```

The image builds the React app in a Node stage and runs `python app.py` on
port 7860. Mount a volume at `/app/data` to persist the SQLite database
(`-v proofcall-data:/app/data`).

`--env-file` does not strip inline `#` comments, so keep comments on their
own lines in `.env`. The image does not bake in the Whisper model; it is
downloaded on first start.

### CPU / GPU notes and Whisper model selection

-   Transcription uses faster-whisper. It selects CUDA (float16) when
    PyTorch is installed and reports CUDA available, and otherwise falls
    back to CPU (int8). `torch` is not in `requirements.txt`, so the
    default install is CPU-only.
-   The default `python:3.11-slim` image is CPU-only. For GPU deployment use
    an NVIDIA CUDA runtime base image, install the CUDA/cuDNN libraries
    required by CTranslate2, and run with `docker run --gpus all ...`.
-   Choose `WHISPER_MODEL_SIZE=tiny` or `base` for constrained CPU hosts;
    `small` is the default; use `medium` or `large-v3` only with a GPU.
-   The model downloads on first start, so the first launch is slower.
