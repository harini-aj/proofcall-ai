"""Dashboard metrics, recent audit events and LangSmith tracing status."""

from __future__ import annotations

import json
import os

from sqlalchemy import func, select

from src.database.connection import session_scope
from src.database.models import AuditLogEntry, CallRecord

AUDIT_COLUMNS = ["Timestamp", "Call ID", "Action", "Details"]
LANGSMITH_URL = "https://smith.langchain.com"


def tracing_enabled() -> bool:
    return any(
        os.getenv(name, "").strip().lower() in {"true", "1"}
        for name in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2")
    )


def _langsmith_md() -> str:
    if not tracing_enabled():
        return "### LangSmith\n\n**Tracing:** disabled. Set `LANGSMITH_TRACING=true` to enable."
    project = os.getenv("LANGSMITH_PROJECT") or os.getenv("LANGCHAIN_PROJECT")
    lines = ["### LangSmith", "", "**Tracing:** enabled"]
    if project:
        lines.append(f"\n**Project:** {project}")
    lines.append(f"\n[Open LangSmith dashboard]({LANGSMITH_URL})")
    return "\n".join(lines)


def get_observability_dashboard() -> tuple[str, str, list[list[str]]]:
    """Return ``(metrics_md, langsmith_md, audit_rows)`` using one session."""
    with session_scope() as session:
        counts = dict(
            session.execute(
                select(CallRecord.status, func.count()).group_by(CallRecord.status)
            ).all()
        )
        qa_rows = session.execute(
            select(CallRecord.status, CallRecord.qa_scores_json).where(
                CallRecord.qa_scores_json.is_not(None)
            )
        ).all()
        audit_total = session.scalar(select(func.count()).select_from(AuditLogEntry)) or 0
        events = session.scalars(
            select(AuditLogEntry).order_by(AuditLogEntry.timestamp.desc()).limit(20)
        ).all()
        audit_rows = [
            [e.timestamp.strftime("%Y-%m-%d %H:%M:%S"), e.call_id, e.action, e.details or ""]
            for e in events
        ]

    total = sum(counts.values())
    completed = counts.get("completed", 0)
    failed = counts.get("failed", 0)
    flagged = counts.get("flagged_for_review", 0)
    scores: list[float] = []
    flag_total = 0
    for status, raw in qa_rows:
        qa = json.loads(raw)
        flag_total += len(qa.get("compliance_flags", []))
        if status == "completed":
            scores.append(float(qa["overall_score"]))

    success_rate = f"{completed / total:.0%}" if total else "N/A"
    avg_score = f"{sum(scores) / len(scores):.2f} / 5" if scores else "N/A"
    metrics_md = "\n".join(
        [
            "### Pipeline metrics",
            "",
            f"- **Total calls:** {total}",
            f"- **Completed / Failed / Flagged:** {completed} / {failed} / {flagged}",
            f"- **Success rate:** {success_rate}",
            f"- **Average QA score:** {avg_score}",
            f"- **Total compliance flags:** {flag_total}",
            f"- **Total audit events:** {audit_total}",
        ]
    )
    return metrics_md, _langsmith_md(), audit_rows
