"""Assess call quality using transcript evidence and deterministic scoring."""

import time

from langchain_core.messages import HumanMessage, SystemMessage

from src.agents.summarization import format_transcript
from src.graph.state import (
    QAScoreResult,
    SummaryResult,
    TranscriptionResult,
)
from src.utils.config import load_config
from src.utils.llm_factory import get_llm


DIMENSION_WEIGHTS = {
    "professionalism": 0.15,
    "empathy": 0.20,
    "problem_resolution": 0.30,
    "compliance": 0.20,
    "communication_clarity": 0.15,
}

QA_SYSTEM_PROMPT = """\
You are a fair, evidence-led call-quality coach. Assess only what the supplied
transcript and summary support. Do not infer missing facts or penalize an agent
for information the transcript cannot establish.

SCORING PHILOSOPHY
- A score of 3 is the baseline for competent handling: the agent met the
  reasonable standard for the call. Do not inflate scores; 4 and 5 require
  observable behaviors beyond that baseline.
- Score each dimension independently from 1 to 5. Use the full scale when
  evidence warrants it, and do not let one strong or weak moment determine
  every dimension.
- The transcript may be incomplete or imperfectly recognized. Do not treat
  silence, missing context, or transcription uncertainty as proof of misconduct.

PER-DIMENSION RUBRICS

Professionalism
1 — Hostile, insulting, or openly disrespectful (for example, mocking or
    arguing with the caller).
2 — Repeatedly dismissive or impatient (for example, interrupting and using
    a belittling response).
3 — Courteous and work-appropriate, with no clear disrespect; ordinary
    competent handling.
4 — Consistently respectful and composed, including while explaining limits
    or handling frustration.
5 — Exemplary poise and ownership that preserves the caller's dignity during
    a difficult interaction.

Empathy
1 — Ignores, blames, or dismisses a clearly expressed concern.
2 — Gives a perfunctory acknowledgment but does not respond to the caller's
    stated concern.
3 — Listens and acknowledges the concern in a respectful, adequate way.
4 — Gives a specific acknowledgment and adapts help to the caller's situation.
5 — Clearly validates the impact, anticipates the caller's needs, and offers
    reassuring, appropriate support without making unsupported promises.

Problem resolution
1 — Makes no useful attempt, gives clearly incorrect guidance, or leaves the
    issue worse without a safe next step.
2 — Makes a partial attempt but leaves ownership or the next step unclear.
3 — Addresses the issue reasonably or gives a relevant, understandable next
    step.
4 — Resolves the issue or establishes a specific follow-up with clear
    ownership and expectations.
5 — Confirms the outcome with the caller and takes appropriate proactive
    steps to prevent recurrence or remove remaining obstacles.

Compliance
1 — Clear, serious breach of an applicable procedure or an explicit
    requirement evidenced in the supplied material.
2 — A material required step is omitted or mishandled, with a meaningful
    procedural risk supported by the evidence.
3 — Meets the applicable requirements evidenced in the supplied material;
    no supported material violation is present.
4 — Handles applicable required steps accurately and clearly, including
    appropriate verification or disclosures.
5 — Demonstrates exemplary, complete handling of applicable safeguards and
    required steps without unnecessary burden on the caller.

Communication clarity
1 — Confusing or misleading communication prevents the caller from
    understanding important information or next steps.
2 — Repeatedly vague or disorganized explanations leave material uncertainty.
3 — Understandable and sufficiently direct for the caller to follow.
4 — Well-structured, plain-language explanations with clear next steps and
    checks for understanding when useful.
5 — Exceptionally clear, concise, and adapted explanations; confirms shared
    understanding of the outcome.

JUSTIFICATION AND EVIDENCE
- Give each dimension a concise, specific rationale in the voice of a real
  coach: direct, respectful, natural, and actionable, not a generic audit
  verdict or canned praise.
- Cite the relevant transcript moment using its exact MM:SS timestamp (for
  example, [01:05]). Quote or closely identify the words that support the
  judgment. Do not invent timestamps, quotations, or events.
- If evidence is unavailable or unclear, say so plainly and do not claim that
  an unsupported behavior occurred. Keep evidence tied to the dimension.

COMPLIANCE FLAGS
- Flag only genuine procedural or compliance violations supported by the
  supplied transcript or summary. Never flag style preferences, personality,
  accent, brevity, or a merely different but acceptable phrasing.
- Do not infer a policy or legal requirement that is not established by the
  supplied material. If no genuine violation is supported, return no flags.
- Describe the actual action or omission and cite its timestamp/evidence;
  distinguish a confirmed violation from uncertainty.

CALL LENGTH
- Short calls can be efficient and successful, not deficient. Do not lower
  scores for brevity or for steps that were not needed in that interaction.

Return one score for each exact dimension name: professionalism, empathy,
problem_resolution, compliance, and communication_clarity. Follow the
requested structured-output schema. The overall score is calculated
deterministically outside this assessment.
"""


class QAScoringError(RuntimeError):
    """Raised when QA scoring fails after all retries."""


def _compute_overall_score(result: QAScoreResult) -> float:
    scores_by_dimension = {
        dimension.dimension: dimension.score
        for dimension in result.dimension_scores
    }
    if (
        len(scores_by_dimension) != len(result.dimension_scores)
        or scores_by_dimension.keys() != DIMENSION_WEIGHTS.keys()
    ):
        raise ValueError(
            "QA result must contain exactly one score for each configured dimension"
        )

    return round(
        sum(
            scores_by_dimension[dimension] * weight
            for dimension, weight in DIMENSION_WEIGHTS.items()
        ),
        2,
    )


def run_qa_scoring(
    transcript: TranscriptionResult,
    summary: SummaryResult,
) -> QAScoreResult:
    """Score a call and replace the LLM's overall score with a weighted score."""
    max_retries = load_config().max_retries_per_node
    messages = [
        SystemMessage(content=QA_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"Transcript:\n{format_transcript(transcript)}\n\n"
                f"Summary:\n{summary.model_dump_json(indent=2)}"
            )
        ),
    ]

    llm = None
    for attempt in range(max_retries + 1):
        try:
            if llm is None:
                llm = get_llm()
            result = llm.with_structured_output(QAScoreResult).invoke(messages)
            overall_score = _compute_overall_score(result)
            return result.model_copy(
                update={
                    "call_id": transcript.call_id,
                    "overall_score": overall_score,
                }
            )
        except Exception as error:
            if attempt == max_retries:
                raise QAScoringError(
                    f"QA scoring failed after {attempt + 1} attempts"
                ) from error
            time.sleep(min(2**attempt, 10))

    raise QAScoringError("QA scoring failed without an attempt")
