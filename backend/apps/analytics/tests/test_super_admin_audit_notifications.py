import pytest
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.advertisements.models import CollectionRun, CollectionStatus
from apps.audit.models import AuditLog
from apps.hotels.tests.factories import HotelProfileFactory
from apps.organizations.models import OrganizationStatus
from apps.organizations.services import create_organization
from apps.sources.models import Source
from apps.subscriptions.models import PlanCode, SubscriptionPlan


@pytest.mark.django_db
def test_high_priority_lead_notification_and_mark_read(
    api_client, django_capture_on_commit_callbacks
):
    owner = UserFactory(email="owner@nexus.test")
    other_user = UserFactory(email="other@other.test")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    create_organization(creator=other_user, name="Other Org")
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus", city="Lucknow")

    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 2},
            format="json",
        )

    unread = api_client.get(reverse("notifications:notification-list"), {"unread_only": "true"})
    assert unread.status_code == status.HTTP_200_OK
    assert len(unread.data) == 1
    assert "High-Priority Lead" in unread.data[0]["title"]
    notif_id = unread.data[0]["id"]

    # Another org user cannot read or mark this notification
    api_client.force_authenticate(user=other_user)
    assert (
        api_client.post(
            reverse("notifications:notification-read", kwargs={"notification_id": notif_id})
        ).status_code
        == status.HTTP_404_NOT_FOUND
    )
    assert (
        api_client.post(
            reverse("notifications:notification-read", kwargs={"notification_id": notif_id}),
            HTTP_X_ORGANIZATION_ID=str(org.id),
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    api_client.force_authenticate(user=owner)
    marked = api_client.post(
        reverse("notifications:notification-read", kwargs={"notification_id": notif_id})
    )
    assert marked.status_code == status.HTTP_200_OK
    assert marked.data["is_read"] is True
    assert (
        len(
            api_client.get(
                reverse("notifications:notification-list"), {"unread_only": "true"}
            ).data
        )
        == 0
    )


@pytest.mark.django_db
def test_super_admin_dashboard_controls_audit_logs_and_org_suspension(
    api_client, django_capture_on_commit_callbacks
):
    super_admin = UserFactory(email="admin@platform.test", is_super_admin=True, is_staff=True)
    owner = UserFactory(email="owner@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    hotel = HotelProfileFactory(organization=org, name="Hotel Nexus", city="Lucknow")

    api_client.force_authenticate(user=owner)
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("search:search-job-list-create"),
            {"hotel_id": str(hotel.id), "max_queries": 2},
            format="json",
        )

    # Regular org owner is blocked from all Super Admin endpoints
    assert api_client.get(reverse("super_admin:overview")).status_code == status.HTTP_403_FORBIDDEN
    assert (
        api_client.get(reverse("super_admin:organizations")).status_code
        == status.HTTP_403_FORBIDDEN
    )

    source = Source.objects.get(code="serper_web")
    CollectionRun.objects.create(
        source=source,
        target_url="https://broken.test/tour",
        url_hash="e" * 64,
        http_status=500,
        status=CollectionStatus.FAILED,
        error_message="Upstream 500",
    )

    api_client.force_authenticate(user=super_admin)
    overview = api_client.get(reverse("super_admin:overview"))
    assert overview.status_code == status.HTTP_200_OK
    assert overview.data["organizations"]["total"] == 1
    assert overview.data["active_hotels"] == 1
    assert overview.data["search_consumption"]["total_jobs"] == 1
    assert overview.data["ai_consumption"]["input_tokens"] > 0
    assert overview.data["leads_and_conversions"]["high_priority_leads"] == 1

    orgs_resp = api_client.get(reverse("super_admin:organizations"))
    assert orgs_resp.status_code == status.HTTP_200_OK
    assert orgs_resp.data[0]["name"] == "Nexus Hospitality"

    hotels_resp = api_client.get(reverse("super_admin:hotels"))
    assert hotels_resp.status_code == status.HTTP_200_OK
    assert len(hotels_resp.data) == 1

    failed_resp = api_client.get(reverse("super_admin:failed-jobs"))
    assert failed_resp.status_code == status.HTTP_200_OK
    assert len(failed_resp.data["collection_runs"]) == 1

    # Suspend Nexus Hospitality -> immediate tenant access block + AuditLog recorded
    suspend_resp = api_client.patch(
        reverse("super_admin:organization-status", kwargs={"organization_id": org.id}),
        {"status": OrganizationStatus.SUSPENDED},
        format="json",
    )
    assert suspend_resp.status_code == status.HTTP_200_OK
    assert suspend_resp.data["status"] == OrganizationStatus.SUSPENDED

    # Update Starter plan search limit & toggle Serper source & set SystemConfiguration
    starter = SubscriptionPlan.objects.get(code=PlanCode.STARTER)
    plan_upd = api_client.patch(
        reverse("super_admin:plan-detail", kwargs={"plan_id": starter.id}),
        {"monthly_search_limit": 75},
        format="json",
    )
    assert plan_upd.status_code == status.HTTP_200_OK
    assert plan_upd.data["monthly_search_limit"] == 75

    src_upd = api_client.patch(
        reverse("super_admin:source-detail", kwargs={"source_id": source.id}),
        {"is_active": True},
        format="json",
    )
    assert src_upd.status_code == status.HTTP_200_OK
    assert src_upd.data["is_active"] is True

    sys_cfg = api_client.put(
        reverse("super_admin:system-configs"),
        {"key": "retention_days", "value": {"ads": 365}, "description": "Data retention policy"},
        format="json",
    )
    assert sys_cfg.status_code == status.HTTP_200_OK

    # Audit log captures all 4 Super Admin operations
    audit_resp = api_client.get(reverse("audit:audit-list"))
    assert audit_resp.status_code == status.HTTP_200_OK
    actions = {row["action"] for row in audit_resp.data["results"]}
    assert {
        "ORG_STATUS_UPDATED",
        "SUBSCRIPTION_PLAN_UPDATED",
        "SOURCE_UPDATED",
        "SYSTEM_CONFIG_UPDATED",
    }.issubset(actions)
    assert AuditLog.objects.count() >= 4

    # Suspended organization is locked out of tenant endpoints
    api_client.force_authenticate(user=owner)
    assert (
        api_client.get(
            reverse("hotels:hotel-list-create"),
            HTTP_X_ORGANIZATION_ID=str(org.id),
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )
