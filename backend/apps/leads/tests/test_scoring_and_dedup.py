from datetime import date

import pytest
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.advertisements.models import Advertisement, AdvertisementVersion
from apps.contacts.services import upsert_contact_for_advertisement
from apps.hotels.models import HotelSearchConfiguration
from apps.hotels.tests.factories import HotelProfileFactory
from apps.lead_scoring.models import ScoreComponentKey
from apps.leads.models import DuplicateGroup, LeadMatch, PriorityTier
from apps.leads.services import generate_lead_for_hotel_and_package
from apps.organizations.models import OrganizationMembership, RoleCode
from apps.organizations.services import create_organization, ensure_default_roles
from apps.sources.models import Source
from apps.travel_intelligence.models import (
    AccommodationStatus,
    ExtractionRun,
    ExtractionStatus,
    ItineraryNight,
    TripPackage,
)


@pytest.mark.django_db
def test_full_pipeline_generates_explainable_ranked_leads_for_hotel_nexus(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="owner@nexus.test")
    sales = UserFactory(email="sales@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    roles = ensure_default_roles()
    OrganizationMembership.objects.create(
        organization=org,
        user=sales,
        role=roles[RoleCode.HOTEL_SALES_EXEC],
    )

    hotel = HotelProfileFactory(
        organization=org,
        name="Hotel Nexus",
        city="Lucknow",
        state="Uttar Pradesh",
        max_group_capacity=40,
    )
    HotelSearchConfiguration.objects.create(
        organization=org,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
        nearby_cities=["Ayodhya", "Varanasi"],
    )

    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        search_resp = api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 2},
            format="json",
        )
    assert search_resp.status_code == status.HTTP_201_CREATED

    # Sales executive fetches ranked leads via API
    api_client.force_authenticate(user=sales)
    leads_resp = api_client.get(reverse("leads:lead-list"), {"hotel": str(hotel.id)})
    assert leads_resp.status_code == status.HTTP_200_OK
    assert leads_resp.data["count"] == 2

    # Lead #1: Awadh Holidays (CONFIRMED_OVERNIGHT + phone + email + exact dates) -> HIGH_PRIORITY
    top_lead = leads_resp.data["results"][0]
    assert top_lead["priority_tier"] == PriorityTier.HIGH_PRIORITY
    assert top_lead["total_score"] >= 90
    assert top_lead["overnight_classification"] == AccommodationStatus.CONFIRMED_OVERNIGHT

    # Lead #2: Section 28 transit ad -> decisively lower score because overnight is UNKNOWN
    transit_lead = leads_resp.data["results"][1]
    assert transit_lead["overnight_classification"] == AccommodationStatus.UNKNOWN
    assert transit_lead["total_score"] < top_lead["total_score"]

    # Detail view provides full explainability, original ad URL, raw content, and score reasons
    detail = api_client.get(reverse("leads:lead-detail", kwargs={"lead_id": transit_lead["id"]}))
    assert detail.status_code == status.HTTP_200_OK
    reasons = {r["component_key"]: r for r in detail.data["score_reasons"]}
    assert reasons[ScoreComponentKey.CITY_INCLUSION]["points_awarded"] == 15
    assert reasons[ScoreComponentKey.OVERNIGHT_STAY]["points_awarded"] == 4
    assert reasons[ScoreComponentKey.GROUP_SIZE]["points_awarded"] == 15
    assert "Lucknow" in detail.data["raw_content"]

    # Filters: has_phone=true returns only Awadh Holidays
    phone_filtered = api_client.get(reverse("leads:lead-list"), {"has_phone": "true"})
    assert phone_filtered.data["count"] == 1
    assert phone_filtered.data["results"][0]["id"] == top_lead["id"]


@pytest.mark.django_db
def test_configurable_scoring_weights_and_rescore(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="cfg@nexus.test")
    sales = UserFactory(email="sales_cfg@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Config")
    roles = ensure_default_roles()
    OrganizationMembership.objects.create(
        organization=org,
        user=sales,
        role=roles[RoleCode.HOTEL_SALES_EXEC],
    )
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus")
    HotelSearchConfiguration.objects.create(
        organization=org,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
    )

    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 1},
            format="json",
        )

    # Sales exec cannot edit scoring weights
    api_client.force_authenticate(user=sales)
    assert (
        api_client.put(
            reverse("lead_scoring:hotel-scoring-config", kwargs={"hotel_id": hotel.id}),
            {"weight_overnight_stay": 60},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Owner updates weights heavily toward overnight stay and invalidates bad thresholds
    api_client.force_authenticate(user=owner)
    bad_thresh = api_client.put(
        reverse("lead_scoring:hotel-scoring-config", kwargs={"hotel_id": hotel.id}),
        {"high_priority_min": 50, "qualified_min": 70},
        format="json",
    )
    assert bad_thresh.status_code == status.HTTP_400_BAD_REQUEST

    upd = api_client.put(
        reverse("lead_scoring:hotel-scoring-config", kwargs={"hotel_id": hotel.id}),
        {
            "weight_city_inclusion": 10,
            "weight_date_overlap": 10,
            "weight_overnight_stay": 60,
            "weight_group_size": 5,
            "weight_contact_info": 5,
            "weight_freshness": 5,
            "weight_confidence": 5,
        },
        format="json",
    )
    assert upd.status_code == status.HTTP_200_OK

    rescore = api_client.post(
        reverse("leads:lead-rescore"),
        {"hotel_id": str(hotel.id)},
        format="json",
    )
    assert rescore.status_code == status.HTTP_200_OK
    assert rescore.data["rescored_count"] == 2

    # Transit ad (UNKNOWN overnight) drops significantly when overnight carries 60% weight
    transit = LeadMatch.objects.get(
        hotel=hotel,
        advertisement__canonical_url="https://example-travels.test/tours/delhi-varanasi-ayodhya-dec-2026",
    )
    assert transit.total_score < 50


@pytest.mark.django_db
def test_cross_source_duplicate_clustering_and_hide_duplicates_filter(api_client):
    owner = UserFactory(email="dup@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Dedup")
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus", city="Lucknow")
    HotelSearchConfiguration.objects.create(
        organization=org,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
    )
    source = Source.objects.get(code="mock_search")

    def _make_ad_pkg(suffix: str, include_phone: bool):
        ad = Advertisement.objects.create(
            source=source,
            canonical_url=f"https://portal-{suffix}.test/lucknow-ayodhya-dec-2026",
            url_hash=suffix.ljust(64, "9")[:64],
            source_domain=f"portal-{suffix}.test",
        )
        ver = AdvertisementVersion.objects.create(
            advertisement=ad,
            version_number=1,
            title="Lucknow Ayodhya Winter Tour",
            raw_content="Group tour with 2 nights hotel stay in Lucknow starting 23 December 2026.",
            content_hash=suffix.ljust(64, "8")[:64],
        )
        run = ExtractionRun.objects.create(
            advertisement_version=ver,
            provider_name="mock",
            model_name="mock-v1",
            status=ExtractionStatus.SUCCEEDED,
        )
        pkg = TripPackage.objects.create(
            advertisement_version=ver,
            extraction_run=run,
            package_name="Lucknow Ayodhya Winter Group Tour",
            origin_city="Lucknow",
            destination_city="Ayodhya",
            advertised_route=["Lucknow", "Ayodhya"],
            departure_date=date(2026, 12, 23),
            duration_days=5,
            duration_nights=4,
            group_size=20,
        )
        ItineraryNight.objects.create(
            trip_package=pkg,
            night_number=1,
            city_name="Lucknow",
            accommodation_status=AccommodationStatus.CONFIRMED_OVERNIGHT,
            evidence_text="2 nights hotel stay in Lucknow",
        )
        upsert_contact_for_advertisement(
            advertisement=ad,
            extraction_run=run,
            company_name="Awadh Holidays",
            phone="+919839001122" if include_phone else None,
        )
        return pkg

    pkg_low = _make_ad_pkg("a", include_phone=False)
    pkg_high = _make_ad_pkg("b", include_phone=True)

    lead_low = generate_lead_for_hotel_and_package(hotel=hotel, trip_package=pkg_low)
    lead_high = generate_lead_for_hotel_and_package(hotel=hotel, trip_package=pkg_high)
    assert lead_low is not None and lead_high is not None

    lead_low.refresh_from_db()
    lead_high.refresh_from_db()
    assert DuplicateGroup.objects.filter(hotel=hotel).count() == 1
    assert lead_low.duplicate_group_id == lead_high.duplicate_group_id
    # Higher-scoring ad becomes primary; lower-scoring becomes secondary
    assert lead_high.is_duplicate_secondary is False
    assert lead_low.is_duplicate_secondary is True

    api_client.force_authenticate(user=owner)
    all_resp = api_client.get(reverse("leads:lead-list"))
    assert all_resp.data["count"] == 2

    dedup_resp = api_client.get(reverse("leads:lead-list"), {"hide_duplicates": "true"})
    assert dedup_resp.data["count"] == 1
    assert dedup_resp.data["results"][0]["id"] == str(lead_high.id)


@pytest.mark.django_db
def test_leads_cross_tenant_isolation(api_client, django_capture_on_commit_callbacks):
    owner_a = UserFactory(email="a@nexus.test")
    owner_b = UserFactory(email="b@rival.test")
    org_a, _ = create_organization(creator=owner_a, name="Org A")
    create_organization(creator=owner_b, name="Org B")
    hotel_a = HotelProfileFactory(organization=org_a, name="Hotel A", city="Lucknow")

    api_client.force_authenticate(user=owner_a)
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel_a.id), "max_queries": 1},
            format="json",
        )
    lead_a = LeadMatch.objects.filter(organization=org_a).first()
    assert lead_a is not None

    api_client.force_authenticate(user=owner_b)
    assert api_client.get(reverse("leads:lead-list")).data["count"] == 0
    assert (
        api_client.get(reverse("leads:lead-detail", kwargs={"lead_id": lead_a.id})).status_code
        == status.HTTP_404_NOT_FOUND
    )
