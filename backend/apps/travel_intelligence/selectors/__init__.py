from uuid import UUID

from django.db.models import QuerySet

from apps.advertisements.selectors import get_advertisement_for_organization
from apps.organizations.models import Organization
from apps.travel_intelligence.models import ExtractionRun


def list_extractions_for_advertisement(
    *,
    organization: Organization,
    advertisement_id: UUID,
) -> QuerySet[ExtractionRun]:
    """Return traceable extraction runs for an advertisement visible to the organization."""
    ad = get_advertisement_for_organization(
        organization=organization,
        advertisement_id=advertisement_id,
    )
    return (
        ExtractionRun.objects.filter(advertisement_version__advertisement=ad)
        .select_related("advertisement_version", "trip_package")
        .prefetch_related(
            "field_evidences",
            "trip_package__itinerary_days",
            "trip_package__itinerary_nights",
            "extracted_contacts__contact__methods",
        )
        .order_by("-executed_at")
    )
