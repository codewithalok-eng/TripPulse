from uuid import UUID

from django.db.models import QuerySet
from rest_framework.exceptions import NotFound

from apps.advertisements.models import Advertisement
from apps.organizations.models import Organization


def list_advertisements_for_organization(
    *,
    organization: Organization,
) -> QuerySet[Advertisement]:
    """
    Return reusable advertisements that were discovered for this organization's searches,
    preventing cross-tenant visibility of another tenant's search discoveries.
    """
    return (
        Advertisement.objects.filter(search_results__organization=organization)
        .select_related("source")
        .prefetch_related("versions", "collection_runs")
        .distinct()
        .order_by("-last_collected_at", "-created_at")
    )


def get_advertisement_for_organization(
    *,
    organization: Organization,
    advertisement_id: UUID,
) -> Advertisement:
    ad = (
        list_advertisements_for_organization(organization=organization)
        .filter(id=advertisement_id)
        .first()
    )
    if ad is None:
        raise NotFound("Advertisement not found for this organization.")
    return ad
