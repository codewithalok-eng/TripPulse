from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import Count, Q, QuerySet, Sum

from apps.crm.models import LeadActivity, LeadActivityType, LeadAssignment
from apps.leads.models import LeadCRMStatus
from apps.leads.selectors import get_lead_for_organization
from apps.organizations.models import Organization, OrganizationMembership


def list_lead_activities(
    *,
    organization: Organization,
    lead_id: UUID,
) -> QuerySet[LeadActivity]:
    lead = get_lead_for_organization(organization=organization, lead_id=lead_id)
    return (
        LeadActivity.objects.for_organization(organization.id)
        .filter(lead_match=lead)
        .select_related("actor")
        .order_by("-occurred_at")
    )


def get_sales_performance_report(
    *,
    organization: Organization,
    hotel_id: UUID | None = None,
) -> list[dict[str, Any]]:
    """Aggregate CRM lead ownership, outreach volume, and booking conversion per staff member."""
    memberships = (
        OrganizationMembership.objects.for_organization(organization.id)
        .filter(is_active=True)
        .select_related("user", "role")
        .order_by("user__full_name", "user__email")
    )

    assign_qs = LeadAssignment.objects.for_organization(organization.id).filter(is_current=True)
    act_qs = LeadActivity.objects.for_organization(organization.id)
    if hotel_id is not None:
        assign_qs = assign_qs.filter(lead_match__hotel_id=hotel_id)
        act_qs = act_qs.filter(lead_match__hotel_id=hotel_id)

    assign_stats = {
        row["assigned_to_id"]: row
        for row in assign_qs.values("assigned_to_id").annotate(
            assigned_leads=Count("lead_match_id", distinct=True),
            confirmed_bookings=Count(
                "lead_match_id",
                filter=Q(lead_match__crm_status=LeadCRMStatus.BOOKING_CONFIRMED),
                distinct=True,
            ),
            confirmed_booking_value=Sum(
                "lead_match__booking_value",
                filter=Q(lead_match__crm_status=LeadCRMStatus.BOOKING_CONFIRMED),
            ),
        )
    }

    act_stats = {
        row["actor_id"]: row
        for row in act_qs.values("actor_id").annotate(
            contact_attempts=Count(
                "id", filter=Q(activity_type=LeadActivityType.CONTACT_ATTEMPT)
            ),
            notes_logged=Count("id", filter=Q(activity_type=LeadActivityType.NOTE)),
        )
    }

    report: list[dict[str, Any]] = []
    for m in memberships:
        a = assign_stats.get(m.user_id, {})
        c = act_stats.get(m.user_id, {})
        assigned = a.get("assigned_leads", 0) or 0
        confirmed = a.get("confirmed_bookings", 0) or 0
        value = (a.get("confirmed_booking_value") or Decimal("0.00")).quantize(Decimal("0.01"))
        conv_rate = round((confirmed / assigned) * 100, 2) if assigned > 0 else 0.0

        report.append(
            {
                "user_id": str(m.user_id),
                "email": m.user.email,
                "full_name": m.user.full_name,
                "role_code": m.role.code,
                "assigned_leads": assigned,
                "contact_attempts": c.get("contact_attempts", 0) or 0,
                "notes_logged": c.get("notes_logged", 0) or 0,
                "confirmed_bookings": confirmed,
                "confirmed_booking_value": str(value),
                "conversion_rate": conv_rate,
            }
        )
    return report
