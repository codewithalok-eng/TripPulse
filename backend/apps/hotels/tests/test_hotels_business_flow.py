import re

import pytest
from django.core import mail
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.hotels.models import HotelCategory, HotelKeyword, HotelProfile, KeywordCategory
from apps.hotels.tests.factories import HotelProfileFactory
from apps.organizations.models import RoleCode
from apps.organizations.services import create_organization
from apps.subscriptions.models import PlanCode, Subscription, SubscriptionPlan, SubscriptionStatus


def _extract_token(body: str) -> str:
    match = re.search(r"Token:\s*(\S+)", body)
    assert match is not None
    return match.group(1)


@pytest.mark.django_db
def test_end_to_end_hotel_nexus_onboarding_business_flow(
    api_client, django_capture_on_commit_callbacks
):
    """
    Simulate the full SaaS onboarding business workflow for Nexus Hospitality
    and Hotel Nexus, Lucknow (Section 28), across Auth -> Org -> Invitations ->
    Geocoding -> Hotel Registration -> Room Categories -> Search Config -> Keywords.
    """
    # 1. Owner registers, verifies email, and logs in via JWT
    with django_capture_on_commit_callbacks(execute=True):
        reg = api_client.post(
            reverse("accounts:register"),
            {
                "email": "owner@nexushospitality.in",
                "password": "NexusOwner!2026",
                "full_name": "Vikram Mehta",
            },
            format="json",
        )
    assert reg.status_code == status.HTTP_201_CREATED
    verify_token = _extract_token(mail.outbox[-1].body)
    api_client.post(reverse("accounts:verify-email"), {"token": verify_token}, format="json")

    login = api_client.post(
        reverse("accounts:login"),
        {"email": "owner@nexushospitality.in", "password": "NexusOwner!2026"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    owner_jwt = login.data["access"]

    # 2. Owner creates Nexus Hospitality organization
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_jwt}")
    org_resp = api_client.post(
        reverse("organizations:organization-list-create"),
        {"name": "Nexus Hospitality", "country": "India"},
        format="json",
    )
    assert org_resp.status_code == status.HTTP_201_CREATED
    org_id = org_resp.data["id"]

    # 3. Owner invites Hotel Manager & Sales Executive; both accept invitations
    manager = UserFactory(email="manager.lucknow@nexushospitality.in", password="ManagerPass!2026")
    sales_exec = UserFactory(email="sales.lucknow@nexushospitality.in", password="SalesPass!2026")

    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("organizations:organization-invitations", kwargs={"organization_id": org_id}),
            {"email": manager.email, "role_code": RoleCode.HOTEL_MANAGER},
            format="json",
        )
    manager_invite_token = _extract_token(mail.outbox[-1].body)

    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("organizations:organization-invitations", kwargs={"organization_id": org_id}),
            {"email": sales_exec.email, "role_code": RoleCode.HOTEL_SALES_EXEC},
            format="json",
        )
    sales_invite_token = _extract_token(mail.outbox[-1].body)

    api_client.force_authenticate(user=manager)
    assert (
        api_client.post(
            reverse("organizations:accept-invitation"),
            {"token": manager_invite_token},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )

    api_client.force_authenticate(user=sales_exec)
    assert (
        api_client.post(
            reverse("organizations:accept-invitation"),
            {"token": sales_invite_token},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )

    # 4. Hotel Manager geocodes Hotel Nexus address and registers Hotel Nexus, Lucknow
    api_client.force_authenticate(user=manager)
    geo_resp = api_client.post(
        reverse("hotels:geocode-address"),
        {"address_query": "Near Charbagh Railway Station, Lucknow, Uttar Pradesh"},
        format="json",
        HTTP_X_ORGANIZATION_ID=org_id,
    )
    assert geo_resp.status_code == status.HTTP_200_OK
    assert geo_resp.data["found"] is True
    assert geo_resp.data["city"] == "Lucknow"

    # Unknown address must never fabricate coordinates
    geo_missing = api_client.post(
        reverse("hotels:geocode-address"),
        {"address_query": "Nonexistent Remote Place XYZ"},
        format="json",
        HTTP_X_ORGANIZATION_ID=org_id,
    )
    assert geo_missing.status_code == status.HTTP_200_OK
    assert geo_missing.data["found"] is False
    assert geo_missing.data["latitude"] is None

    create_hotel_resp = api_client.post(
        reverse("hotels:hotel-list-create"),
        {
            "name": "Hotel Nexus",
            "category": HotelCategory.BUSINESS,
            "address_line": "Station Road, Near Charbagh Railway Station",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "country": "India",
            "pin_code": "226004",
            "latitude": geo_resp.data["latitude"],
            "longitude": geo_resp.data["longitude"],
            "nearby_landmark": "Near Charbagh Railway Station",
            "business_phone": "0522 400 1234",
            "contact_email": "bookings.lko@nexushospitality.in",
            "total_rooms": 45,
            "max_group_capacity": 40,
            "description": "Group-friendly business hotel near Charbagh.",
        },
        format="json",
        HTTP_X_ORGANIZATION_ID=org_id,
    )
    assert create_hotel_resp.status_code == status.HTTP_201_CREATED
    assert create_hotel_resp.data["location_verified"] is True
    assert create_hotel_resp.data["business_phone"] == "+915224001234"
    hotel_id = create_hotel_resp.data["id"]

    # 5. Add room categories
    room_resp = api_client.post(
        reverse("hotels:hotel-room-categories", kwargs={"hotel_id": hotel_id}),
        {
            "name": "Deluxe Twin",
            "room_count": 30,
            "max_occupancy_per_room": 3,
            "base_tariff_inr": "3800.00",
        },
        format="json",
    )
    assert room_resp.status_code == status.HTTP_201_CREATED

    # 6. Configure target travel dates (20-30 Dec 2026) and group size (5-40)
    cfg_resp = api_client.put(
        reverse("hotels:hotel-search-config", kwargs={"hotel_id": hotel_id}),
        {
            "target_start_date": "2026-12-20",
            "target_end_date": "2026-12-30",
            "min_group_size": 5,
            "max_group_size": 40,
            "nearby_cities": ["Ayodhya", "Varanasi", "Kanpur", "Prayagraj"],
            "travel_categories": ["group tour", "pilgrimage", "north india"],
            "schedule_cron": "0 6 * * *",
            "is_auto_search_enabled": True,
        },
        format="json",
    )
    assert cfg_resp.status_code == status.HTTP_200_OK
    assert cfg_resp.data["min_group_size"] == 5
    assert cfg_resp.data["max_group_size"] == 40

    # 7. Configure all 7 Section 28 keywords
    keywords = [
        ("Lucknow tour", KeywordCategory.CITY),
        ("Ayodhya tour", KeywordCategory.CORRIDOR),
        ("Varanasi tour", KeywordCategory.CORRIDOR),
        ("Nepal tour", KeywordCategory.CORRIDOR),
        ("North India tour", KeywordCategory.TOUR_PACKAGE),
        ("Charbagh", KeywordCategory.LANDMARK),
        ("Uttar Pradesh group tour", KeywordCategory.GROUP_TYPE),
    ]
    for kw, cat in keywords:
        kw_resp = api_client.post(
            reverse("hotels:hotel-keywords", kwargs={"hotel_id": hotel_id}),
            {"keyword": kw, "category": cat},
            format="json",
        )
        assert kw_resp.status_code == status.HTTP_201_CREATED

    # Duplicate keyword (case-insensitive) is rejected cleanly
    dup_kw = api_client.post(
        reverse("hotels:hotel-keywords", kwargs={"hotel_id": hotel_id}),
        {"keyword": "  lucknow   tour  ", "category": KeywordCategory.CITY},
        format="json",
    )
    assert dup_kw.status_code == status.HTTP_400_BAD_REQUEST
    assert HotelKeyword.objects.filter(hotel_id=hotel_id).count() == 7

    # 8. Upgrade organization to PROFESSIONAL (max_hotels=5) to register a second hotel
    pro_plan = SubscriptionPlan.objects.get(code=PlanCode.PROFESSIONAL)
    Subscription.objects.filter(organization_id=org_id).update(
        plan=pro_plan, status=SubscriptionStatus.ACTIVE
    )
    api_client.post(
        reverse("hotels:hotel-list-create"),
        {
            "name": "Hotel Nexus Varanasi",
            "category": HotelCategory.BOUTIQUE,
            "address_line": "Dashashwamedh Road",
            "city": "Varanasi",
            "state": "Uttar Pradesh",
            "total_rooms": 35,
            "max_group_capacity": 30,
        },
        format="json",
    )

    api_client.force_authenticate(user=sales_exec)
    # Sales exec can view and filter hotels
    filtered_lko = api_client.get(
        reverse("hotels:hotel-list-create"),
        {"city": "lucknow", "min_capacity": 20},
    )
    assert filtered_lko.status_code == status.HTTP_200_OK
    assert filtered_lko.data["count"] == 1
    assert filtered_lko.data["results"][0]["name"] == "Hotel Nexus"
    assert len(filtered_lko.data["results"][0]["keywords"]) == 7

    # Sales exec CANNOT mutate hotel configuration or delete hotels
    sales_blocked_cfg = api_client.put(
        reverse("hotels:hotel-search-config", kwargs={"hotel_id": hotel_id}),
        {
            "target_start_date": "2026-12-20",
            "target_end_date": "2026-12-30",
            "min_group_size": 10,
            "max_group_size": 40,
        },
        format="json",
    )
    assert sales_blocked_cfg.status_code == status.HTTP_403_FORBIDDEN

    sales_blocked_delete = api_client.delete(
        reverse("hotels:hotel-detail", kwargs={"hotel_id": hotel_id})
    )
    assert sales_blocked_delete.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_hotel_cross_tenant_isolation_and_soft_deactivation(api_client):
    owner_a = UserFactory(email="nexus@tenant-a.test")
    owner_b = UserFactory(email="rival@tenant-b.test")
    org_a, _ = create_organization(creator=owner_a, name="Nexus Hospitality")
    create_organization(creator=owner_b, name="Rival Resorts")

    hotel_a = HotelProfileFactory(organization=org_a, name="Hotel Nexus")

    # Tenant B cannot retrieve, update, configure, or delete Tenant A's hotel
    api_client.force_authenticate(user=owner_b)
    assert (
        api_client.get(
            reverse("hotels:hotel-detail", kwargs={"hotel_id": hotel_a.id})
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert (
        api_client.patch(
            reverse("hotels:hotel-detail", kwargs={"hotel_id": hotel_a.id}),
            {"name": "Hijacked Hotel"},
            format="json",
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert (
        api_client.post(
            reverse("hotels:hotel-keywords", kwargs={"hotel_id": hotel_a.id}),
            {"keyword": "Injected"},
            format="json",
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )

    # Also cannot spoof X-Organization-ID header for Tenant A
    assert (
        api_client.get(
            reverse("hotels:hotel-detail", kwargs={"hotel_id": hotel_a.id}),
            HTTP_X_ORGANIZATION_ID=str(org_a.id),
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Tenant A can soft-deactivate hotel via DELETE
    api_client.force_authenticate(user=owner_a)
    del_resp = api_client.delete(reverse("hotels:hotel-detail", kwargs={"hotel_id": hotel_a.id}))
    assert del_resp.status_code == status.HTTP_200_OK
    assert del_resp.data["is_active"] is False
    assert HotelProfile.objects.get(id=hotel_a.id).is_active is False
