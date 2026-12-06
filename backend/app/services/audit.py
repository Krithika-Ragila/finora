from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(
    db: Session,
    event_type: str,
    actor: str,
    message: str = "",
    *,
    business_id: str | None = None,
    user_id: str | None = None,
    workflow_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an audit record to the current session (committed with the caller's transaction)."""
    entry = AuditLog(
        business_id=business_id,
        user_id=user_id,
        workflow_id=workflow_id,
        event_type=event_type,
        actor=actor,
        entity_type=entity_type,
        entity_id=entity_id,
        message=message,
        details=details or {},
    )
    db.add(entry)
    return entry
