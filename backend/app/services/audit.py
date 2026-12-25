from typing import Any

from sqlalchemy.orm import Session
from starlette.requests import Request

from app.core.context import get_request_id
from app.core.request import client_ip, user_agent
from app.models.operations import AuditLog


def write_audit(
    db: Session,
    request: Request | None,
    *,
    action: str,
    entity_type: str = "user",
    entity_id: str | int | None = None,
    actor_user_id: int | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        request_id=get_request_id(),
        ip_address=client_ip(request) if request is not None else None,
        user_agent=user_agent(request) if request is not None else None,
        details=details,
    )
    db.add(entry)
    return entry
