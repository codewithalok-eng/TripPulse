from typing import Any
from uuid import UUID

from django.db import transaction
from rest_framework.exceptions import NotFound

from apps.accounts.models import User
from apps.audit.services import record_audit_log
from apps.core.models import SystemConfiguration
from apps.organizations.models import Organization
from apps.sources.models import Source
from apps.subscriptions.models import SubscriptionPlan


@transaction.atomic
def update_organization_status(
    *,
    actor: User,
    organization_id: UUID,
    new_status: str,
) -> Organization:
    org = Organization.objects.filter(id=organization_id).first()
    if org is None:
        raise NotFound("Organization not found.")
    old_status = org.status
    org.status = new_status
    org.save(update_fields=["status", "updated_at"])

    record_audit_log(
        actor=actor,
        organization=org,
        action="ORG_STATUS_UPDATED",
        entity_type="Organization",
        entity_id=org.id,
        changes={"from": old_status, "to": new_status},
    )
    return org


@transaction.atomic
def update_subscription_plan(
    *,
    actor: User,
    plan_id: UUID,
    **fields: Any,
) -> SubscriptionPlan:
    plan = SubscriptionPlan.objects.filter(id=plan_id).first()
    if plan is None:
        raise NotFound("Subscription plan not found.")

    changes: dict[str, Any] = {}
    updatable = (
        "name",
        "max_hotels",
        "monthly_search_limit",
        "monthly_ai_extraction_limit",
        "max_team_members",
        "monthly_price_inr",
        "feature_flags",
        "is_active",
    )
    for key in updatable:
        if key in fields and fields[key] is not None:
            old_val = getattr(plan, key)
            new_val = fields[key]
            if old_val != new_val:
                changes[key] = {"from": str(old_val), "to": str(new_val)}
                setattr(plan, key, new_val)

    if changes:
        plan.save()
        record_audit_log(
            actor=actor,
            action="SUBSCRIPTION_PLAN_UPDATED",
            entity_type="SubscriptionPlan",
            entity_id=plan.id,
            changes=changes,
        )
    return plan


@transaction.atomic
def update_source_configuration(
    *,
    actor: User,
    source_id: UUID,
    **fields: Any,
) -> Source:
    source = Source.objects.filter(id=source_id).first()
    if source is None:
        raise NotFound("Source not found.")

    changes: dict[str, Any] = {}
    for key in ("is_active", "respects_robots_txt", "rate_limit_config"):
        if key in fields and fields[key] is not None:
            old_val = getattr(source, key)
            new_val = fields[key]
            if old_val != new_val:
                changes[key] = {"from": old_val, "to": new_val}
                setattr(source, key, new_val)

    if changes:
        source.save()
        record_audit_log(
            actor=actor,
            action="SOURCE_UPDATED",
            entity_type="Source",
            entity_id=source.id,
            changes=changes,
        )
    return source


@transaction.atomic
def upsert_system_configuration(
    *,
    actor: User,
    key: str,
    value: Any,
    description: str = "",
) -> SystemConfiguration:
    cfg, _ = SystemConfiguration.objects.update_or_create(
        key=key.strip(),
        defaults={"value": value, "description": description},
    )
    record_audit_log(
        actor=actor,
        action="SYSTEM_CONFIG_UPDATED",
        entity_type="SystemConfiguration",
        entity_id=cfg.key,
        changes={"value": value},
    )
    return cfg
