import pytest
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.crm.models import ContactChannel, LeadActivityType, LeadAssignment
from apps.hotels.tests.factories import HotelProfileFactory
from apps.leads.models import LeadCRMStatus, LeadMatch, PriorityTier
from apps.organizations.models import OrganizationMembership, RoleCode
from apps.organizations.services import create_organization, ensure_default_roles


@pytest.mark.django_db
def test_crm_lead_assignment_outreach_conversion_and_sales_performance(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="owner@nexus.test", full_name="Vikram Mehta")
    manager = UserFactory(email="manager@nexus.test", full_name="Ananya Verma")
    sales = UserFactory(email="sales@nexus.test", full_name="Rohit Gupta")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    roles = ensure_default_roles()
    OrganizationMembership.objects.create(
        organization=org, user=manager, role=roles[RoleCode.HOTEL_MANAGER]
    )
    OrganizationMembership.objects.create(
        organization=org, user=sales, role=roles[RoleCode.HOTEL_SALES_EXEC]
    )
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus", city="Lucknow")

    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 2},
            format="json",
        )

    lead = LeadMatch.objects.filter(hotel=hotel, priority_tier=PriorityTier.HIGH_PRIORITY).first()
    assert lead is not None

    # Sales exec cannot assign leads (requires leads.assign)
    api_client.force_authenticate(user=sales)
    assert (
        api_client.post(
            reverse("leads:lead-assign", kwargs={"lead_id": lead.id}),
            {"assigned_to": str(sales.id)},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Manager assigns lead first to owner, then reassigns to sales exec (only 1 current assignment)
    api_client.force_authenticate(user=manager)
    assert (
        api_client.post(
            reverse("leads:lead-assign", kwargs={"lead_id": lead.id}),
            {"assigned_to": str(owner.id)},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )
    assign_resp = api_client.post(
        reverse("leads:lead-assign", kwargs={"lead_id": lead.id}),
        {"assigned_to": str(sales.id)},
        format="json",
    )
    assert assign_resp.status_code == status.HTTP_200_OK
    assert assign_resp.data["assigned_to_email"] == sales.email
    assert LeadAssignment.objects.filter(lead_match=lead, is_current=True).count() == 1

    # Sales exec logs contact attempt + internal note
    api_client.force_authenticate(user=sales)
    outreach = api_client.post(
        reverse("leads:lead-activities", kwargs={"lead_id": lead.id}),
        {
            "activity_type": LeadActivityType.CONTACT_ATTEMPT,
            "contact_channel": ContactChannel.PHONE,
            "notes": "Spoke with Rajesh Verma (+919839001122); sent 12-room Deluxe quote.",
        },
        format="json",
    )
    assert outreach.status_code == status.HTTP_201_CREATED

    note = api_client.post(
        reverse("leads:lead-activities", kwargs={"lead_id": lead.id}),
        {
            "activity_type": LeadActivityType.NOTE,
            "notes": "Group prefers early check-in near Charbagh station.",
        },
        format="json",
    )
    assert note.status_code == status.HTTP_201_CREATED

    # Progress status -> NEGOTIATION -> BOOKING_CONFIRMED with INR booking value
    neg = api_client.patch(
        reverse("leads:lead-status-update", kwargs={"lead_id": lead.id}),
        {"crm_status": LeadCRMStatus.NEGOTIATION, "notes": "Negotiating group discount."},
        format="json",
    )
    assert neg.status_code == status.HTTP_200_OK
    assert neg.data["crm_status"] == LeadCRMStatus.NEGOTIATION

    won = api_client.patch(
        reverse("leads:lead-status-update", kwargs={"lead_id": lead.id}),
        {
            "crm_status": LeadCRMStatus.BOOKING_CONFIRMED,
            "booking_value": "145000.00",
            "notes": "Advance deposit received for 25 pax.",
        },
        format="json",
    )
    assert won.status_code == status.HTTP_200_OK
    assert won.data["crm_status"] == LeadCRMStatus.BOOKING_CONFIRMED
    assert won.data["booking_value"] == "145000.00"

    # Activity history captures complete audit trail
    timeline = api_client.get(reverse("leads:lead-activities", kwargs={"lead_id": lead.id}))
    assert timeline.status_code == status.HTTP_200_OK
    act_types = [a["activity_type"] for a in timeline.data]
    assert LeadActivityType.BOOKING_CONVERSION in act_types
    assert LeadActivityType.STATUS_CHANGE in act_types
    assert LeadActivityType.CONTACT_ATTEMPT in act_types
    assert LeadActivityType.NOTE in act_types
    assert LeadActivityType.ASSIGNMENT in act_types

    # Sales performance metrics accurately summarize sales exec KPIs
    perf = api_client.get(reverse("crm:sales-performance"))
    assert perf.status_code == status.HTTP_200_OK
    by_email = {row["email"]: row for row in perf.data}
    sales_row = by_email[sales.email]
    assert sales_row["assigned_leads"] == 1
    assert sales_row["contact_attempts"] == 1
    assert sales_row["notes_logged"] == 1
    assert sales_row["confirmed_bookings"] == 1
    assert sales_row["confirmed_booking_value"] == "145000.00"
    assert sales_row["conversion_rate"] == 100.0


@pytest.mark.django_db
def test_crm_cross_tenant_isolation_and_assignee_org_boundary(
    api_client, django_capture_on_commit_callbacks
):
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

    # Cannot assign Org A lead to a user outside Org A
    bad_assign = api_client.post(
        reverse("leads:lead-assign", kwargs={"lead_id": lead_a.id}),
        {"assigned_to": str(owner_b.id)},
        format="json",
    )
    assert bad_assign.status_code == status.HTTP_400_BAD_REQUEST

    # Org B cannot mutate Org A's lead status or log activities
    api_client.force_authenticate(user=owner_b)
    assert (
        api_client.patch(
            reverse("leads:lead-status-update", kwargs={"lead_id": lead_a.id}),
            {"crm_status": LeadCRMStatus.INVALID},
            format="json",
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert (
        api_client.post(
            reverse("leads:lead-activities", kwargs={"lead_id": lead_a.id}),
            {"activity_type": LeadActivityType.NOTE, "notes": "Cross-tenant probe"},
            format="json",
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )
