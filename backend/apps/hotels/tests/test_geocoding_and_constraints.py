from datetime import date
from decimal import Decimal

import httpx
import pytest
import respx
from django.db import IntegrityError
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.hotels.models import HotelSearchConfiguration
from apps.hotels.tests.factories import HotelProfileFactory
from apps.organizations.services import create_organization
from integrations.base import TransientProviderError
from integrations.geocoding.nominatim import NominatimGeocodingProvider


@pytest.mark.django_db
def test_hotel_validation_rejects_bad_dates_group_sizes_phones_and_coords(api_client):
    owner = UserFactory(email="validator@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Validation")
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus")
    api_client.force_authenticate(user=owner)

    # Invalid coordinates pair (only latitude provided)
    bad_geo = api_client.post(
        reverse("hotels:hotel-list-create"),
        {
            "name": "Half Geo Hotel",
            "address_line": "MG Road",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "latitude": "26.850000",
            "total_rooms": 10,
            "max_group_capacity": 10,
        },
        format="json",
    )
    assert bad_geo.status_code == status.HTTP_400_BAD_REQUEST

    # Invalid phone number
    bad_phone = api_client.post(
        reverse("hotels:hotel-list-create"),
        {
            "name": "Bad Phone Hotel",
            "address_line": "MG Road",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "business_phone": "123",
            "total_rooms": 10,
            "max_group_capacity": 10,
        },
        format="json",
    )
    assert bad_phone.status_code == status.HTTP_400_BAD_REQUEST

    # Search config: end date before start date
    bad_dates = api_client.put(
        reverse("hotels:hotel-search-config", kwargs={"hotel_id": hotel.id}),
        {
            "target_start_date": "2026-12-30",
            "target_end_date": "2026-12-20",
            "min_group_size": 5,
            "max_group_size": 40,
        },
        format="json",
    )
    assert bad_dates.status_code == status.HTTP_400_BAD_REQUEST

    # Search config: max group < min group
    bad_groups = api_client.put(
        reverse("hotels:hotel-search-config", kwargs={"hotel_id": hotel.id}),
        {
            "target_start_date": "2026-12-20",
            "target_end_date": "2026-12-30",
            "min_group_size": 30,
            "max_group_size": 10,
        },
        format="json",
    )
    assert bad_groups.status_code == status.HTTP_400_BAD_REQUEST

    # Search config: invalid cron
    bad_cron = api_client.put(
        reverse("hotels:hotel-search-config", kwargs={"hotel_id": hotel.id}),
        {
            "target_start_date": "2026-12-20",
            "target_end_date": "2026-12-30",
            "min_group_size": 5,
            "max_group_size": 40,
            "schedule_cron": "invalid-cron",
        },
        format="json",
    )
    assert bad_cron.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_database_check_constraint_enforces_valid_search_dates():
    hotel = HotelProfileFactory()
    with pytest.raises(IntegrityError):
        HotelSearchConfiguration.objects.create(
            organization=hotel.organization,
            hotel=hotel,
            target_start_date=date(2026, 12, 30),
            target_end_date=date(2026, 12, 20),
            min_group_size=5,
            max_group_size=40,
        )


@respx.mock
def test_nominatim_geocoding_provider_parses_verified_coords_and_handles_empty():
    provider = NominatimGeocodingProvider()
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "display_name": "Charbagh, Lucknow, Uttar Pradesh, 226004, India",
                    "lat": "26.831700",
                    "lon": "80.921900",
                    "address": {
                        "city": "Lucknow",
                        "state": "Uttar Pradesh",
                        "country": "India",
                        "postcode": "226004",
                    },
                }
            ],
        )
    )
    result = provider.geocode_address("Charbagh, Lucknow")
    assert result is not None
    assert result.city == "Lucknow"
    assert result.latitude == Decimal("26.8317")
    assert result.longitude == Decimal("80.9219")

    # Empty array returns None (never fabricates coordinates)
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(200, json=[])
    )
    assert provider.geocode_address("Unknown Place") is None

    # HTTP errors wrap in TransientProviderError
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(503)
    )
    with pytest.raises(TransientProviderError):
        provider.geocode_address("Charbagh, Lucknow")
