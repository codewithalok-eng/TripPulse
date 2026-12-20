from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.advertisements.models import Advertisement, AdvertisementVersion
from apps.hotels.models import HotelSearchConfiguration
from apps.hotels.tests.factories import HotelProfileFactory
from apps.organizations.services import create_organization
from apps.route_intelligence.models import DateMatchStatus, TargetCityStopType
from apps.route_intelligence.services import evaluate_trip_package_for_hotel
from apps.route_intelligence.services.city_matcher import resolve_city_alias
from apps.sources.models import Source
from apps.travel_intelligence.models import (
    AccommodationStatus,
    ExtractionRun,
    ExtractionStatus,
    ItineraryDay,
    ItineraryNight,
    TripPackage,
)


def _create_package_with_ad(
    *,
    url_suffix: str,
    raw_content: str,
    origin: str = "",
    destination: str = "",
    route: list[str] | None = None,
    departure_date: date | None = None,
    return_date: date | None = None,
    duration_days: int | None = None,
    duration_nights: int | None = None,
    group_size: int | None = None,
) -> TripPackage:
    source = Source.objects.get(code="mock_search")
    ad = Advertisement.objects.create(
        source=source,
        canonical_url=f"https://route-test.test/{url_suffix}",
        url_hash=url_suffix.ljust(64, "0")[:64],
        source_domain="route-test.test",
    )
    ver = AdvertisementVersion.objects.create(
        advertisement=ad,
        version_number=1,
        title=f"Tour {url_suffix}",
        raw_content=raw_content,
        content_hash=url_suffix.ljust(64, "1")[:64],
    )
    run = ExtractionRun.objects.create(
        advertisement_version=ver,
        provider_name="mock",
        model_name="mock-v1",
        status=ExtractionStatus.SUCCEEDED,
    )
    return TripPackage.objects.create(
        advertisement_version=ver,
        extraction_run=run,
        package_name=f"Package {url_suffix}",
        origin_city=origin,
        destination_city=destination,
        advertised_route=route or [],
        departure_date=departure_date,
        return_date=return_date,
        duration_days=duration_days,
        duration_nights=duration_nights,
        group_size=group_size,
    )


@pytest.mark.django_db
def test_section_28_travel_through_lucknow_keeps_overnight_and_arrival_unknown():
    hotel = HotelProfileFactory(
        name="Hotel Nexus",
        city="Lucknow",
        state="Uttar Pradesh",
        latitude=Decimal("26.831700"),
        longitude=Decimal("80.921900"),
    )
    HotelSearchConfiguration.objects.create(
        organization=hotel.organization,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
    )

    pkg = _create_package_with_ad(
        url_suffix="sec28-transit",
        raw_content=(
            "Group tour from Delhi to Varanasi and Ayodhya starting on 22 December 2026. "
            "The group will travel through Lucknow. We are expecting approximately 20 travellers."
        ),
        origin="Delhi",
        destination="Ayodhya",
        route=["Delhi", "Lucknow", "Varanasi", "Ayodhya"],
        departure_date=date(2026, 12, 22),
        group_size=20,
    )

    ev = evaluate_trip_package_for_hotel(trip_package=pkg, hotel=hotel)
    assert ev.target_city == "Lucknow"
    assert ev.target_city_in_route is True
    assert ev.target_city_stop_type == TargetCityStopType.EXPLICITLY_TRAVEL_THROUGH
    assert ev.date_match_status == DateMatchStatus.PARTIAL_DATE
    assert ev.estimated_arrival_date is None  # Never fabricated without itinerary evidence
    assert ev.overnight_classification == AccommodationStatus.UNKNOWN


@pytest.mark.django_db
def test_confirmed_overnight_stay_and_exact_date_match():
    hotel = HotelProfileFactory(name="Hotel Nexus", city="Lucknow", state="Uttar Pradesh")
    HotelSearchConfiguration.objects.create(
        organization=hotel.organization,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
    )

    pkg = _create_package_with_ad(
        url_suffix="awadh-stay",
        raw_content="5N/6D North India tour with 2 nights hotel stay in Lucknow near Charbagh.",
        origin="Lucknow",
        destination="Ayodhya",
        route=["Lucknow", "Ayodhya"],
        departure_date=date(2026, 12, 23),
        duration_days=6,
        duration_nights=5,
        group_size=25,
    )
    ItineraryNight.objects.create(
        trip_package=pkg,
        night_number=1,
        city_name="Lakhnau",  # Historical/variant alias should still match Lucknow
        accommodation_status=AccommodationStatus.CONFIRMED_OVERNIGHT,
        evidence_text="2 nights hotel stay in Lucknow near Charbagh",
    )

    ev = evaluate_trip_package_for_hotel(trip_package=pkg, hotel=hotel)
    assert ev.target_city_stop_type == TargetCityStopType.EXPLICIT_STOP
    assert ev.date_match_status == DateMatchStatus.EXACT_MATCH
    assert ev.estimated_arrival_date == date(2026, 12, 23)
    assert ev.overnight_classification == AccommodationStatus.CONFIRMED_OVERNIGHT


@pytest.mark.django_db
def test_hindi_and_fuzzy_city_aliases_resolve_accurately():
    assert resolve_city_alias("लखनऊ").canonical_city == "Lucknow"
    assert resolve_city_alias("Luckhnow").canonical_city == "Lucknow"
    assert resolve_city_alias("Faizabad").canonical_city == "Ayodhya"
    assert resolve_city_alias("काशी").canonical_city == "Varanasi"
    assert resolve_city_alias("Allahabad").canonical_city == "Prayagraj"


@pytest.mark.django_db
def test_geographically_possible_never_treated_as_confirmed_stop_or_overnight():
    hotel = HotelProfileFactory(
        name="Hotel Nexus",
        city="Lucknow",
        state="Uttar Pradesh",
        latitude=Decimal("26.831700"),
        longitude=Decimal("80.921900"),
    )
    HotelSearchConfiguration.objects.create(
        organization=hotel.organization,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
    )

    # Delhi -> Ayodhya corridor passes near Lucknow (~47 km), but ad doesn't mention Lucknow
    corridor_pkg = _create_package_with_ad(
        url_suffix="delhi-ayodhya-corridor",
        raw_content="Direct pilgrimage tour from Delhi to Ayodhya starting 24 Dec 2026 for 4 days.",
        origin="Delhi",
        destination="Ayodhya",
        route=["Delhi", "Ayodhya"],
        departure_date=date(2026, 12, 24),
        duration_days=4,
    )
    ev_corr = evaluate_trip_package_for_hotel(trip_package=corridor_pkg, hotel=hotel)
    assert ev_corr.target_city_in_route is False
    assert ev_corr.target_city_stop_type == TargetCityStopType.GEOGRAPHICALLY_POSSIBLE
    assert ev_corr.overnight_classification == AccommodationStatus.UNKNOWN

    # Jaipur -> Agra does not pass near Lucknow
    far_pkg = _create_package_with_ad(
        url_suffix="jaipur-agra",
        raw_content="Weekend heritage tour from Jaipur to Agra.",
        origin="Jaipur",
        destination="Agra",
        route=["Jaipur", "Agra"],
        departure_date=date(2026, 12, 24),
        duration_days=2,
    )
    ev_far = evaluate_trip_package_for_hotel(trip_package=far_pkg, hotel=hotel)
    assert ev_far.target_city_stop_type == TargetCityStopType.NOT_INCLUDED
    assert ev_far.overnight_classification == AccommodationStatus.NO_OVERNIGHT


@pytest.mark.django_db
def test_day_wise_itinerary_estimates_arrival_and_explicit_same_day_marks_no_overnight():
    hotel = HotelProfileFactory(name="Hotel Nexus", city="Lucknow", state="Uttar Pradesh")
    HotelSearchConfiguration.objects.create(
        organization=hotel.organization,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
    )

    pkg = _create_package_with_ad(
        url_suffix="no-halt-day2",
        raw_content="Day 2: Delhi to Lucknow sightseeing, no night halt in Lucknow, proceed to Ayodhya.",
        origin="Delhi",
        destination="Ayodhya",
        route=["Delhi", "Lucknow", "Ayodhya"],
        departure_date=date(2026, 12, 22),
        duration_days=4,
        duration_nights=3,
    )
    ItineraryDay.objects.create(
        trip_package=pkg,
        day_number=2,
        from_city="Delhi",
        to_city="Lucknow",
        summary="Arrive Lucknow morning, depart evening.",
    )

    ev = evaluate_trip_package_for_hotel(trip_package=pkg, hotel=hotel)
    assert ev.estimated_arrival_date == date(2026, 12, 23)
    assert ev.date_match_status == DateMatchStatus.EXACT_MATCH
    assert ev.overnight_classification == AccommodationStatus.NO_OVERNIGHT


@pytest.mark.django_db
def test_route_intelligence_evaluate_api_and_tenant_isolation(
    api_client, django_capture_on_commit_callbacks
):
    owner_a = UserFactory(email="a@nexus.test")
    owner_b = UserFactory(email="b@other.test")
    org_a, _ = create_organization(creator=owner_a, name="Org A")
    create_organization(creator=owner_b, name="Org B")

    hotel_a = HotelProfileFactory(organization=org_a, name="Hotel Nexus", city="Lucknow")
    HotelSearchConfiguration.objects.create(
        organization=org_a,
        hotel=hotel_a,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
    )

    api_client.force_authenticate(user=owner_a)
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel_a.id), "max_queries": 1},
            format="json",
        )

    pkg = TripPackage.objects.get(
        advertisement_version__advertisement__canonical_url=(
            "https://example-travels.test/tours/delhi-varanasi-ayodhya-dec-2026"
        )
    )

    eval_resp = api_client.post(
        reverse("route_intelligence:evaluate"),
        {"hotel_id": str(hotel_a.id), "trip_package_id": str(pkg.id)},
        format="json",
    )
    assert eval_resp.status_code == status.HTTP_200_OK
    assert eval_resp.data["target_city"] == "Lucknow"
    assert eval_resp.data["target_city_stop_type"] == TargetCityStopType.EXPLICITLY_TRAVEL_THROUGH
    assert eval_resp.data["overnight_classification"] == AccommodationStatus.UNKNOWN

    # Tenant B cannot evaluate Tenant A's hotel/package
    api_client.force_authenticate(user=owner_b)
    forbidden = api_client.post(
        reverse("route_intelligence:evaluate"),
        {"hotel_id": str(hotel_a.id), "trip_package_id": str(pkg.id)},
        format="json",
    )
    assert forbidden.status_code == status.HTTP_404_NOT_FOUND
