"""Structured audit, API request, and error logging helpers."""
from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.security import redact_secrets
from app.db.models import AuditLog


def record_audit_log(
    db: Session,
    org_id: str,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user_id: Optional[str] = None,
    status: str = "success",
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    sanitized_details: Dict[str, Any] = {}
    if details:
        for k, v in details.items():
            if any(sec in k.lower() for sec in ("password", "secret", "api_key", "token")):
                sanitized_details[k] = "[REDACTED]"
            elif isinstance(v, str):
                sanitized_details[k] = redact_secrets(v)[:500]
            else:
                sanitized_details[k] = v

    entry = AuditLog(
        org_id=org_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        details=sanitized_details,
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    return entry
