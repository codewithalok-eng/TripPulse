from uuid import UUID

from django.db.models import QuerySet
from rest_framework.exceptions import NotFound

from apps.hotels.models import (
    HotelKeyword,
    HotelProfile,
    HotelRoomCategory,
    HotelSearchConfiguration,
)
from apps.organizations.models import Organization


def list_hotels_for_organization(*, organization: Organization) -> QuerySet[HotelProfile]:
    """Return all hotels strictly scoped to the given organization."""
    return (
        HotelProfile.objects.for_organization(organization.id)
        .select_related("search_configuration")
        .prefetch_related("room_categories", "keywords")
        .order_by("name")
    )


def get_hotel_for_organization(
    *,
    organization: Organization,
    hotel_id: UUID,
) -> HotelProfile:
    """Return a single hotel belonging to the organization or raise NotFound."""
    hotel = (
        HotelProfile.objects.for_organization(organization.id)
        .select_related("search_configuration")
        .prefetch_related("room_categories", "keywords")
        .filter(id=hotel_id)
        .first()
    )
    if hotel is None:
        raise NotFound("Hotel not found in this organization.")
    return hotel


def get_hotel_search_config(
    *,
    organization: Organization,
    hotel_id: UUID,
) -> HotelSearchConfiguration:
    """Return a hotel's search configuration scoped to the organization."""
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    config = (
        HotelSearchConfiguration.objects.for_organization(organization.id)
        .filter(hotel=hotel)
        .first()
    )
    if config is None:
        raise NotFound("Search configuration has not been set for this hotel.")
    return config


def list_hotel_keywords(
    *,
    organization: Organization,
    hotel_id: UUID,
) -> QuerySet[HotelKeyword]:
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    return HotelKeyword.objects.for_organization(organization.id).filter(hotel=hotel)


def list_hotel_room_categories(
    *,
    organization: Organization,
    hotel_id: UUID,
) -> QuerySet[HotelRoomCategory]:
    hotel = get_hotel_for_organization(organization=organization, hotel_id=hotel_id)
    return HotelRoomCategory.objects.for_organization(organization.id).filter(hotel=hotel)
