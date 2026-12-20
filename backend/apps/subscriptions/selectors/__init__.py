from typing import Any

from django.db.models import QuerySet, Sum

from apps.hotels.models import HotelProfile
from apps.organizations.models import (
    Invitation,
    InvitationStatus,
    Organization,
    OrganizationMembership,
)
from apps.subscriptions.models import (
    BillingTransaction,
    SubscriptionPlan,
    UsageMetricType,
    UsageRecord,
)
from apps.subscriptions.services import get_or_create_active_subscription


def list_active_plans() -> QuerySet[SubscriptionPlan]:
    return SubscriptionPlan.objects.filter(is_active=True).order_by("monthly_price_inr")


def list_billing_transactions(*, organization: Organization) -> QuerySet[BillingTransaction]:
    return (
        BillingTransaction.objects.for_organization(organization.id)
        .select_related("target_plan", "initiated_by", "subscription")
        .order_by("-created_at")
    )


def get_current_subscription_details(*, organization: Organization) -> dict[str, Any]:
    """Return active/trial subscription details with real-time metered usage."""
    sub = get_or_create_active_subscription(organization)
    period_start = sub.current_period_start.date()

    search_used = (
        UsageRecord.objects.for_organization(organization.id)
        .filter(metric_type=UsageMetricType.SEARCH_JOB, billing_period_start=period_start)
        .aggregate(total=Sum("quantity"))
        .get("total")
        or 0
    )
    ai_used = (
        UsageRecord.objects.for_organization(organization.id)
        .filter(metric_type=UsageMetricType.AI_EXTRACTION, billing_period_start=period_start)
        .aggregate(total=Sum("quantity"))
        .get("total")
        or 0
    )
    active_hotels = HotelProfile.objects.for_organization(organization.id).filter(is_active=True).count()
    active_members = OrganizationMembership.objects.for_organization(organization.id).filter(
        is_active=True
    ).count()
    pending_invites = Invitation.objects.for_organization(organization.id).filter(
        status=InvitationStatus.PENDING
    ).count()

    return {
        "subscription": sub,
        "usage": {
            "search_jobs_used": search_used,
            "monthly_search_limit": sub.plan.monthly_search_limit,
            "ai_extractions_used": ai_used,
            "monthly_ai_extraction_limit": sub.plan.monthly_ai_extraction_limit,
            "active_hotels": active_hotels,
            "max_hotels": sub.plan.max_hotels,
            "team_members_and_pending_invites": active_members + pending_invites,
            "max_team_members": sub.plan.max_team_members,
        },
    }
