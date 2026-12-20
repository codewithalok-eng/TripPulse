from uuid import UUID

from django.db.models import QuerySet
from rest_framework.exceptions import NotFound

from apps.leads.models import LeadMatch
from apps.organizations.models import Organization


def list_leads_for_organization(
    *,
    organization: Organization,
) -> QuerySet[LeadMatch]:
    return (
        LeadMatch.objects.for_organization(organization.id)
        .select_related(
            "hotel",
            "advertisement",
            "advertisement__source",
            "trip_package",
            "trip_package__advertisement_version",
            "duplicate_group",
        )
        .prefetch_related(
            "score_reasons",
            "advertisement__ad_contacts__contact__methods",
            "trip_package__itinerary_days",
            "trip_package__itinerary_nights",
            "assignments__assigned_to",
            "activities__actor",
        )
        .order_by("-total_score", "-created_at")
    )


def get_lead_for_organization(
    *,
    organization: Organization,
    lead_id: UUID,
) -> LeadMatch:
    lead = list_leads_for_organization(organization=organization).filter(id=lead_id).first()
    if lead is None:
        raise NotFound("Lead not found in this organization.")
    return lead
