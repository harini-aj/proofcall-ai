"""Audit logging backed by the ``audit_log`` table."""

from __future__ import annotations

import logging

from sqlalchemy.engine import Engine

from src.database.connection import session_scope
from src.database.models import AuditLogEntry

logger = logging.getLogger(__name__)


class AuditLogger:
    def __init__(self, engine: Engine | None = None) -> None:
        self._engine = engine

    def log(
        self,
        call_id: str,
        action: str,
        details: str | None = None,
        user: str = "system",
    ) -> None:
        """Record an audit event; failures are logged, never raised."""
        try:
            with session_scope(self._engine) as session:
                session.add(
                    AuditLogEntry(
                        call_id=call_id, action=action, user=user, details=details
                    )
                )
        except Exception:
            logger.exception("Failed to write audit event %s", action)
