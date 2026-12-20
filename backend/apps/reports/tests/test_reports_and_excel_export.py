from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from openpyxl import load_workbook
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.hotels.tests.factories import HotelProfileFactory
from apps.leads.models import LeadCRMStatus, LeadMatch, PriorityTier
from apps.organizations.models import OrganizationMembership, RoleCode
from apps.organizations.services import create_organization, ensure_default_roles
from apps.reports.models import ExportJobStatus
from apps.reports.services.excel_exporter import sanitize_excel_cell
from apps.subscriptions.models import PlanCode, SubscriptionPlan, SubscriptionStatus
from apps.subscriptions.services import get_or_create_active_subscription


@pytest.mark.django_db
def test_reports_summary_hotel_wise_and_daily_metrics(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="owner@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    sub = get_or_create_active_subscription(org)
    sub.plan = SubscriptionPlan.objects.get(code=PlanCode.PROFESSIONAL)
    sub.status = SubscriptionStatus.ACTIVE
    sub.save(update_fields=["plan", "status", "updated_at"])
    hotel_lko = HotelProfileFactory(organization=org, name="Hotel Nexus", city="Lucknow")
    HotelProfileFactory(organization=org, name="Hotel Nexus Varanasi", city="Varanasi")

    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel_lko.id), "max_queries": 2},
            format="json",
        )

    top_lead = LeadMatch.objects.filter(hotel=hotel_lko, priority_tier=PriorityTier.HIGH_PRIORITY).first()
    assert top_lead is not None
    top_lead.crm_status = LeadCRMStatus.BOOKING_CONFIRMED
    top_lead.booking_value = Decimal("125000.00")
    top_lead.save(update_fields=["crm_status", "booking_value", "updated_at"])

    summary_resp = api_client.get(reverse("reports:reports-summary"), {"hotel": str(hotel_lko.id)})
    assert summary_resp.status_code == status.HTTP_200_OK
    assert summary_resp.data["total_advertisements_discovered"] == 2
    assert summary_resp.data["relevant_advertisements"] == 2
    assert summary_resp.data["total_leads"] == 2
    assert summary_resp.data["qualified_leads"] == 1
    assert summary_resp.data["high_priority_leads"] == 1
    assert summary_resp.data["leads_with_phone"] == 1
    assert summary_resp.data["leads_with_email"] == 1
    assert summary_resp.data["confirmed_overnight_stays"] == 1
    assert summary_resp.data["confirmed_bookings"] == 1
    assert summary_resp.data["lead_conversion_rate"] == 50.0
    assert summary_resp.data["total_booking_value"] == "125000.00"

    hotel_wise = api_client.get(reverse("reports:reports-hotels"))
    assert hotel_wise.status_code == status.HTTP_200_OK
    assert len(hotel_wise.data) == 2
    by_city = {row["city"]: row for row in hotel_wise.data}
    assert by_city["Lucknow"]["total_leads"] == 2
    assert by_city["Varanasi"]["total_leads"] == 0

    daily = api_client.get(reverse("reports:reports-daily"), {"days": 7})
    assert daily.status_code == status.HTTP_200_OK
    assert len(daily.data) >= 1
    assert daily.data[0]["ads_discovered"] == 2
    assert daily.data[0]["confirmed_bookings"] == 1


@pytest.mark.django_db
def test_filtered_excel_export_download_rbac_and_tenant_isolation(
    api_client, django_capture_on_commit_callbacks, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path

    owner = UserFactory(email="owner@nexus.test")
    sales = UserFactory(email="sales@nexus.test")
    rival = UserFactory(email="rival@other.test")
    org, _ = create_organization(creator=owner, name="Nexus Export Org")
    create_organization(creator=rival, name="Rival Org")
    roles = ensure_default_roles()
    OrganizationMembership.objects.create(
        organization=org,
        user=sales,
        role=roles[RoleCode.HOTEL_SALES_EXEC],
    )
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus", city="Lucknow")

    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 2},
            format="json",
        )

    # Inject formula payload into a lead's package_name to verify Excel formula escaping
    top_lead = LeadMatch.objects.filter(hotel=hotel, priority_tier=PriorityTier.HIGH_PRIORITY).first()
    assert top_lead is not None
    top_lead.trip_package.package_name = "=CMD|' /C calc'!A0"
    top_lead.trip_package.save(update_fields=["package_name", "updated_at"])

    # Sales Exec can read summary but cannot trigger Excel export
    api_client.force_authenticate(user=sales)
    assert api_client.get(reverse("reports:reports-summary")).status_code == status.HTTP_200_OK
    assert (
        api_client.post(reverse("reports:reports-export"), {}, format="json").status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Owner exports filtered leads (min_score=80 -> 1 row)
    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        export_resp = api_client.post(
            reverse("reports:reports-export"),
            {"hotel": str(hotel.id), "min_score": 80, "hide_duplicates": True},
            format="json",
        )
    assert export_resp.status_code == status.HTTP_201_CREATED
    export_id = export_resp.data["id"]

    detail_resp = api_client.get(
        reverse("reports:reports-export-detail", kwargs={"export_id": export_id})
    )
    assert detail_resp.status_code == status.HTTP_200_OK
    assert detail_resp.data["status"] == ExportJobStatus.COMPLETED
    assert detail_resp.data["row_count"] == 1

    dl_resp = api_client.get(
        reverse("reports:reports-export-download", kwargs={"export_id": export_id})
    )
    assert dl_resp.status_code == status.HTTP_200_OK
    content = b"".join(dl_resp.streaming_content)
    wb = load_workbook(BytesIO(content))
    assert "Qualified Leads" in wb.sheetnames
    assert "Summary" in wb.sheetnames

    leads_sheet = wb["Qualified Leads"]
    assert leads_sheet.max_row == 2  # Header + 1 filtered row
    assert leads_sheet.cell(row=2, column=2).value == "'=CMD|' /C calc'!A0"
    assert leads_sheet.cell(row=2, column=14).value == "'+919839001122"

    # Cross-tenant isolation: Rival Org cannot view or download Org A's export
    api_client.force_authenticate(user=rival)
    assert (
        api_client.get(
            reverse("reports:reports-export-detail", kwargs={"export_id": export_id})
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert (
        api_client.get(
            reverse("reports:reports-export-download", kwargs={"export_id": export_id})
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )


def test_sanitize_excel_cell_escapes_dangerous_prefixes():
    assert sanitize_excel_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert sanitize_excel_cell("+919839001122") == "'+919839001122"
    assert sanitize_excel_cell("-100") == "'-100"
    assert sanitize_excel_cell("@cmd") == "'@cmd"
    assert sanitize_excel_cell("Normal Tour") == "Normal Tour"
    assert sanitize_excel_cell(97) == 97
