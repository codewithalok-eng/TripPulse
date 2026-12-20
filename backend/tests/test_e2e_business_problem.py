from datetime import date
from io import BytesIO

import openpyxl
import pytest
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.contacts.models import ContactMethodType
from apps.hotels.models import HotelKeyword, HotelSearchConfiguration, KeywordCategory
from apps.hotels.tests.factories import HotelProfileFactory
from apps.leads.models import LeadCRMStatus, PriorityTier
from apps.organizations.models import OrganizationMembership, RoleCode
from apps.organizations.services import create_organization, ensure_default_roles
from apps.reports.models import ExportJobStatus
from apps.route_intelligence.models import TargetCityStopType
from apps.travel_intelligence.models import AccommodationStatus


@pytest.mark.django_db
def test_full_saas_business_workflow_across_websites_and_social_sites(
    api_client, django_capture_on_commit_callbacks
):
    """
    Validate the complete business value chain for Hotel Nexus (Lucknow):
    1. Multi-source discovery (websites via mock_search + YouTube/Facebook via mock_social)
    2. Collection + Prompt-Safe AI Extraction + Verified Evidence + Contact Extraction
    3. Route, Date & Overnight Intelligence (CONFIRMED_OVERNIGHT vs EXPLICITLY_TRAVEL_THROUGH)
    4. Configurable Lead Scoring, Notifications & Cross-Tenant Isolation
    5. Sales CRM Assignment & Booking Conversion -> Reports & Excel (.xlsx) Export
    6. Super Admin telemetry across the run
    """
    super_admin = UserFactory(email="super@platform.test", is_super_admin=True, is_staff=True)
    owner = UserFactory(email="owner@nexus.test", full_name="Nexus Owner")
    sales = UserFactory(email="sales@nexus.test", full_name="Neha Sales")
    rival_owner = UserFactory(email="rival@other.test")

    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    roles = ensure_default_roles()
    OrganizationMembership.objects.create(
        organization=org,
        user=sales,
        role=roles[RoleCode.HOTEL_SALES_EXEC],
    )
    rival_org, _ = create_organization(creator=rival_owner, name="Rival Resorts")
    HotelProfileFactory(organization=rival_org, name="Taj Mumbai", city="Mumbai", state="Maharashtra")

    hotel = HotelProfileFactory(
        organization=org,
        name="Hotel Nexus",
        city="Lucknow",
        state="Uttar Pradesh",
        nearby_landmark="Charbagh",
        total_rooms=45,
        max_group_capacity=60,
    )
    HotelSearchConfiguration.objects.create(
        organization=org,
        hotel=hotel,
        target_start_date=date(2026, 12, 20),
        target_end_date=date(2026, 12, 30),
        min_group_size=5,
        max_group_size=40,
        nearby_cities=["Ayodhya", "Varanasi"],
        travel_categories=["group tour"],
        preferred_sources=["mock_search", "mock_social"],
    )
    HotelKeyword.objects.create(
        organization=org,
        hotel=hotel,
        keyword="Lucknow tour",
        category=KeywordCategory.CITY,
    )

    # 1. Trigger unified search across BOTH websites (mock_search) and social sites (mock_social)
    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        search_resp = api_client.post(
            reverse("search:search-job-list-create"),
            {
                "hotel_id": str(hotel.id),
                "source_codes": ["mock_search", "mock_social"],
                "max_queries": 3,
            },
            format="json",
        )
    assert search_resp.status_code == status.HTTP_201_CREATED

    # 2. Verify qualified leads discovered from both websites & social sites
    leads_resp = api_client.get(reverse("leads:lead-list"), {"page_size": 25})
    assert leads_resp.status_code == status.HTTP_200_OK
    leads = leads_resp.data["results"]
    assert len(leads) >= 4

    by_pkg = {row["package_name"]: row for row in leads}

    # Transit-only website lead must NEVER falsely claim confirmed overnight stay
    transit_lead = by_pkg["Delhi to Varanasi and Ayodhya Group Tour - December 2026"]
    assert transit_lead["target_city_stop_type"] == TargetCityStopType.EXPLICITLY_TRAVEL_THROUGH
    assert transit_lead["overnight_classification"] == AccommodationStatus.UNKNOWN
    assert transit_lead["priority_tier"] != PriorityTier.HIGH_PRIORITY

    # Confirmed-overnight website lead & YouTube/Facebook social leads qualify cleanly with contacts
    yt_lead = by_pkg["Ayodhya Kashi Lucknow 30 Pax Group Yatra"]
    fb_lead = by_pkg["North India Heritage Coach Tour (22 Guests)"]
    web_lead = by_pkg["Lucknow & Ayodhya Spiritual Group Package (25 Pax)"]

    assert yt_lead["overnight_classification"] == AccommodationStatus.CONFIRMED_OVERNIGHT
    assert yt_lead["priority_tier"] == PriorityTier.HIGH_PRIORITY
    assert yt_lead["total_score"] > transit_lead["total_score"]
    assert fb_lead["overnight_classification"] == AccommodationStatus.CONFIRMED_OVERNIGHT
    assert web_lead["overnight_classification"] == AccommodationStatus.CONFIRMED_OVERNIGHT

    # Inspect YouTube lead detail to confirm phone, WhatsApp, social profile URL, itinerary & evidence
    yt_detail = api_client.get(
        reverse("leads:lead-detail", kwargs={"lead_id": yt_lead["id"]})
    ).data
    assert "youtube.com/watch?v=nexusLkoDec26" in yt_detail["source_url"]
    method_types = {
        m["method_type"]
        for c in yt_detail["contacts"]
        for m in c["methods"]
        if m["is_valid"]
    }
    assert {
        ContactMethodType.PHONE,
        ContactMethodType.WHATSAPP,
        ContactMethodType.EMAIL,
        ContactMethodType.SOCIAL,
    }.issubset(method_types)
    assert len(yt_detail["score_reasons"]) >= 5

    # Verify high-priority notification exists for owner
    notif_resp = api_client.get(reverse("notifications:notification-list"), {"unread_only": "true"})
    assert notif_resp.status_code == status.HTTP_200_OK
    assert len(notif_resp.data) >= 1

    # 3. Assign YouTube lead to Sales Exec, convert to booking, check KPIs & Excel export
    assign_resp = api_client.post(
        reverse("leads:lead-assign", kwargs={"lead_id": yt_lead["id"]}),
        {"assigned_to": str(sales.id)},
        format="json",
    )
    assert assign_resp.status_code == status.HTTP_200_OK

    api_client.force_authenticate(user=sales)
    convert_resp = api_client.patch(
        reverse("leads:lead-status-update", kwargs={"lead_id": yt_lead["id"]}),
        {
            "crm_status": LeadCRMStatus.BOOKING_CONFIRMED,
            "booking_value": "145000.00",
            "notes": "Booked 15 twin rooms for 30 pilgrims on 24 Dec 2026 via YouTube coordinator.",
        },
        format="json",
    )
    assert convert_resp.status_code == status.HTTP_200_OK
    assert convert_resp.data["crm_status"] == LeadCRMStatus.BOOKING_CONFIRMED

    # Verify tenant isolation: rival organization gets 404 on Hotel Nexus's lead
    api_client.force_authenticate(user=rival_owner)
    assert (
        api_client.get(
            reverse("leads:lead-detail", kwargs={"lead_id": yt_lead["id"]})
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )

    # 4. Reports summary & Excel workbook validation
    api_client.force_authenticate(user=owner)
    summary = api_client.get(reverse("reports:reports-summary")).data
    assert summary["confirmed_bookings"] == 1
    assert summary["total_booking_value"] == "145000.00"
    assert summary["confirmed_overnight_stays"] >= 3
    assert summary["leads_with_phone"] >= 3

    with django_capture_on_commit_callbacks(execute=True):
        export_resp = api_client.post(
            reverse("reports:reports-export"),
            {"hotel": str(hotel.id)},
            format="json",
        )
    assert export_resp.status_code == status.HTTP_201_CREATED
    export_id = export_resp.data["id"]
    export_meta = api_client.get(
        reverse("reports:reports-export-detail", kwargs={"export_id": export_id})
    ).data
    assert export_meta["status"] == ExportJobStatus.COMPLETED
    assert export_meta["row_count"] >= 4

    xlsx_resp = api_client.get(
        reverse("reports:reports-export-download", kwargs={"export_id": export_id})
    )
    assert xlsx_resp.status_code == status.HTTP_200_OK
    wb = openpyxl.load_workbook(BytesIO(b"".join(xlsx_resp.streaming_content)))
    sheet = wb.active
    assert sheet.max_row >= 5  # Header + >=4 leads

    # 5. Super Admin visibility across platform
    api_client.force_authenticate(user=super_admin)
    sa_overview = api_client.get(reverse("super_admin:overview")).data
    assert sa_overview["organizations"]["total"] == 2
    assert sa_overview["leads_and_conversions"]["confirmed_bookings"] == 1
    assert sa_overview["ai_consumption"]["total_runs"] >= 4
