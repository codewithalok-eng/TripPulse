from typing import Any

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.organizations.models import Organization


def record_audit_log(
    *,
    action: str,
    entity_type: str,
    entity_id: Any = "",
    actor: User | None = None,
    organization: Organization | None = None,
    changes: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Persist an immutable audit log entry."""
    return AuditLog.objects.create(
        organization=organization,
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id else "",
        changes=changes or {},
        ip_address=ip_address,
    )
